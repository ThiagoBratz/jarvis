"""Memória compartilhada do JARVIS, num PostgreSQL grátis (Neon).

Tabelas:
    conversas   tudo o que foi dito, com o aparelho (iphone, alexa, pc, siri)
    fatos       o que você pediu para ele lembrar ("corro 3x por semana")
    lembretes   o que avisar e quando (pendente, enviado ou cancelado)
    pendencias  ações esperando o seu "sim" (uma por aparelho, vale 5 min)
    registro    diário do que o JARVIS FEZ (criou evento, apagou tarefa...)
    aparelhos   quem pode falar com ele (só o hash da chave, nunca a chave)
    codigos     códigos de uso único para conectar um celular (valem 10 min)
    tentativas  códigos errados, para travar quem fica chutando
    avisos_do_dia  os dias em que o aviso das 9h já saiu (para não repetir)
    inscricoes  celulares que recebem notificação (somem junto com o aparelho)

O banco "dorme" depois de 5 min parado e acorda na primeira consulta. Se ele
estiver fora do ar, quem chama trata o erro e o JARVIS responde sem memória.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
from datetime import date, datetime
from typing import Any

import psycopg
from psycopg.rows import dict_row

ESQUEMA = """
CREATE TABLE IF NOT EXISTS conversas (
    id BIGSERIAL PRIMARY KEY, quando TIMESTAMPTZ NOT NULL DEFAULT now(),
    aparelho TEXT NOT NULL, papel TEXT NOT NULL CHECK (papel IN ('thiago', 'jarvis')),
    texto TEXT NOT NULL, especialista TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS conversas_quando ON conversas (quando DESC);
CREATE TABLE IF NOT EXISTS fatos (
    id BIGSERIAL PRIMARY KEY, quando TIMESTAMPTZ NOT NULL DEFAULT now(),
    aparelho TEXT NOT NULL, texto TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS fatos_texto ON fatos (lower(texto));
CREATE TABLE IF NOT EXISTS lembretes (
    id BIGSERIAL PRIMARY KEY, criado TIMESTAMPTZ NOT NULL DEFAULT now(),
    aparelho TEXT NOT NULL, titulo TEXT NOT NULL, quando TIMESTAMPTZ NOT NULL,
    situacao TEXT NOT NULL DEFAULT 'pendente' CHECK (situacao IN ('pendente', 'enviado', 'cancelado')));
CREATE INDEX IF NOT EXISTS lembretes_pendentes ON lembretes (quando) WHERE situacao = 'pendente';
ALTER TABLE lembretes ADD COLUMN IF NOT EXISTS programado TIMESTAMPTZ;
ALTER TABLE lembretes ADD COLUMN IF NOT EXISTS no_chat BOOLEAN NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS pendencias (
    aparelho TEXT PRIMARY KEY, quando TIMESTAMPTZ NOT NULL DEFAULT now(),
    acao TEXT NOT NULL, dados JSONB NOT NULL);
CREATE TABLE IF NOT EXISTS registro (
    id BIGSERIAL PRIMARY KEY, quando TIMESTAMPTZ NOT NULL DEFAULT now(),
    aparelho TEXT NOT NULL, acao TEXT NOT NULL, detalhe TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS aparelhos (
    id BIGSERIAL PRIMARY KEY, criado TIMESTAMPTZ NOT NULL DEFAULT now(), visto TIMESTAMPTZ,
    nome TEXT NOT NULL, tipo TEXT NOT NULL, chave_hash TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS codigos (
    codigo_hash TEXT PRIMARY KEY, expira TIMESTAMPTZ NOT NULL);
CREATE TABLE IF NOT EXISTS tentativas (quando TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS inscricoes (
    endpoint TEXT PRIMARY KEY, criado TIMESTAMPTZ NOT NULL DEFAULT now(),
    aparelho_id BIGINT NOT NULL REFERENCES aparelhos(id) ON DELETE CASCADE,
    p256dh TEXT NOT NULL, auth TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS avisos_do_dia (
    dia DATE PRIMARY KEY, situacao TEXT NOT NULL DEFAULT 'enviado' CHECK (situacao IN ('enviado', 'falhou')));
"""

# Sem letras e números parecidos (0/O, 1/I/L), para ler na tela e digitar no celular
ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


class SemMemoria(Exception):
    """Banco não configurado ou fora do ar."""


def resumo_hash(chave: str) -> str:
    return hashlib.sha256(chave.encode()).hexdigest()


class Memoria:
    def __init__(self, url: str):
        self._url = (url or "").strip()
        self._con: psycopg.Connection | None = None
        self._pronta = False
        self._trava = threading.Lock()

    @property
    def configurada(self) -> bool:
        return self._url.startswith(("postgres://", "postgresql://"))

    def _conectar(self) -> psycopg.Connection:
        if self._con is None or self._con.closed:
            # prepare_threshold=None: o endereço "pooler" do Neon não guarda comandos preparados
            self._con = psycopg.connect(self._url, autocommit=True, connect_timeout=6,
                                        row_factory=dict_row, prepare_threshold=None)
        if not self._pronta:
            self._con.execute(ESQUEMA)
            self._pronta = True
        return self._con

    def _sql(self, comando: str, valores: tuple = ()) -> list[dict]:
        if not self.configurada:
            raise SemMemoria("memória não configurada")
        with self._trava:
            for tentativa in (1, 2):
                try:
                    cur = self._conectar().execute(comando, valores)
                    return cur.fetchall() if cur.description else []
                except psycopg.OperationalError as erro:   # conexão velha (o banco dormiu): reconecta uma vez
                    self._con = None
                    if tentativa == 2:
                        raise SemMemoria(type(erro).__name__) from None
        return []

    # ------------------------------------------------------ conversas
    def anotar(self, aparelho: str, pergunta: str, resposta: str, especialista: str = "") -> None:
        """Guarda os dois lados numa instrução só: ou entram os dois, ou nenhum."""
        self._sql("INSERT INTO conversas (aparelho, papel, texto, especialista) VALUES "
                  "(%s, 'thiago', %s, ''), (%s, 'jarvis', %s, %s)",
                  (aparelho, pergunta[:4000], aparelho, resposta[:4000], especialista))

    def ultimas(self, quantas: int = 16, dias: int = 3) -> list[dict]:
        linhas = self._sql("SELECT id, quando, aparelho, papel, texto, especialista FROM conversas "
                           "WHERE quando > now() - make_interval(days => %s) ORDER BY id DESC LIMIT %s", (dias, quantas))
        return linhas[::-1]

    def historico(self, antes_de: int | None = None, quantas: int = 40) -> list[dict]:
        linhas = self._sql("SELECT id, quando, aparelho, papel, texto, especialista FROM conversas "
                           "WHERE %s::bigint IS NULL OR id < %s ORDER BY id DESC LIMIT %s", (antes_de, antes_de, quantas))
        return linhas[::-1]

    def procurar(self, termos: str, quantas: int = 12) -> list[dict]:
        """Conversas antigas que falam do assunto (as com mais palavras em comum primeiro)."""
        palavras = [p for p in re.findall(r"\w+", termos.lower()) if len(p) > 2][:6]
        if not palavras:
            return []
        nota = " + ".join(["(texto ILIKE %s)::int"] * len(palavras))
        curingas = tuple(f"%{p}%" for p in palavras)
        return self._sql(f"SELECT * FROM (SELECT quando, aparelho, papel, texto, {nota} AS nota FROM conversas) c "
                         "WHERE nota > 0 ORDER BY nota DESC, quando DESC LIMIT %s", (*curingas, quantas))

    def resposta_recente(self, aparelho: str, pergunta: str, segundos: int = 180) -> str | None:
        """A resposta que ficou pronta depois de um "ainda tô pensando" da Alexa."""
        linhas = self._sql(
            "SELECT r.texto FROM conversas p JOIN conversas r ON r.id > p.id AND r.papel = 'jarvis' AND r.aparelho = p.aparelho "
            "WHERE p.papel = 'thiago' AND p.aparelho = %s AND p.texto = %s "
            "AND p.quando > now() - make_interval(secs => %s) ORDER BY p.id DESC, r.id LIMIT 1", (aparelho, pergunta, segundos))
        return linhas[0]["texto"] if linhas else None

    # ---------------------------------------------------------- fatos
    def fatos(self, quantos: int = 80) -> list[dict]:
        return self._sql("SELECT id, quando, aparelho, texto FROM fatos ORDER BY id DESC LIMIT %s", (quantos,))

    def lembrar(self, aparelho: str, texto: str) -> None:
        self._sql("INSERT INTO fatos (aparelho, texto) VALUES (%s, %s) ON CONFLICT DO NOTHING", (aparelho, texto[:500]))

    def esquecer(self, id_fato: int) -> bool:
        return bool(self._sql("DELETE FROM fatos WHERE id = %s RETURNING id", (id_fato,)))

    def apagar_conversas(self) -> None:
        self._sql("DELETE FROM conversas")

    # ------------------------------------------------------ lembretes
    def criar_lembrete(self, aparelho: str, titulo: str, quando: datetime) -> int:
        """quando precisa ter fuso: a coluna é TIMESTAMPTZ."""
        return self._sql("INSERT INTO lembretes (aparelho, titulo, quando) VALUES (%s, %s, %s) RETURNING id",
                         (aparelho, titulo[:200], quando))[0]["id"]

    def lembretes_pendentes(self) -> list[dict]:
        return self._sql("SELECT id, titulo, quando, programado FROM lembretes WHERE situacao = 'pendente' "
                         "AND quando > now() - interval '1 day' ORDER BY quando LIMIT 200")

    def adiar_lembrete(self, id_lembrete: int, quando: datetime) -> bool:
        return bool(self._sql("UPDATE lembretes SET quando = %s, no_chat = false WHERE id = %s AND situacao = 'pendente' RETURNING id",
                              (quando, id_lembrete)))

    def cancelar_lembrete(self, id_lembrete: int) -> bool:
        return bool(self._sql("UPDATE lembretes SET situacao = 'cancelado' WHERE id = %s AND situacao = 'pendente' "
                              "RETURNING id", (id_lembrete,)))

    # ---------------------------------------------------- notificação
    def lembretes_a_programar(self, ate: datetime) -> list[dict]:
        return self._sql("SELECT id, quando FROM lembretes WHERE situacao = 'pendente' AND quando > now() "
                         "AND quando <= %s AND programado IS DISTINCT FROM quando ORDER BY quando LIMIT 100", (ate,))

    def marcar_programado(self, id_lembrete: int, quando: datetime) -> None:
        self._sql("UPDATE lembretes SET programado = %s WHERE id = %s AND quando = %s", (quando, id_lembrete, quando))

    def disparar_lembrete(self, id_lembrete: int, quando: datetime) -> dict | None:
        """Numa instrução só: marca como enviado e põe "Lembrete: ..." no chat.

        Disparo repetido, cancelado ou adiado (horário diferente) não acha nada."""
        linhas = self._sql(
            "WITH v AS (SELECT id, no_chat FROM lembretes WHERE id = %s AND situacao = 'pendente' "
            "AND quando = %s AND quando <= now() + interval '2 minutes' FOR UPDATE), "
            "d AS (UPDATE lembretes l SET situacao = 'enviado', no_chat = true FROM v WHERE l.id = v.id "
            "RETURNING l.id, l.titulo, v.no_chat AS repetido), "
            "c AS (INSERT INTO conversas (aparelho, papel, texto, especialista) "
            "SELECT 'iphone', 'jarvis', 'Lembrete: ' || titulo, 'lembretes' FROM d WHERE NOT repetido) "
            "SELECT id, titulo FROM d", (id_lembrete, quando))
        return linhas[0] if linhas else None

    def reabrir_lembrete(self, id_lembrete: int, quando: datetime) -> bool:
        """A notificação não saiu: volta a pendente, para a nova tentativa do QStash."""
        return bool(self._sql("UPDATE lembretes SET situacao = 'pendente' WHERE id = %s AND quando = %s "
                              "AND situacao = 'enviado' RETURNING id", (id_lembrete, quando)))

    def registrar_aviso_do_dia(self, dia: date, texto: str) -> bool:
        """Marca o dia e põe a mensagem no chat. False se já saiu hoje. Nova tentativa não repete a mensagem."""
        return bool(self._sql(
            "WITH a AS (INSERT INTO avisos_do_dia (dia) VALUES (%s) ON CONFLICT (dia) DO UPDATE SET situacao = 'enviado' "
            "WHERE avisos_do_dia.situacao = 'falhou' RETURNING dia, xmax = 0 AS novo), "
            "c AS (INSERT INTO conversas (aparelho, papel, texto, especialista) "
            "SELECT 'iphone', 'jarvis', %s, 'agenda' FROM a WHERE novo) SELECT dia FROM a", (dia, texto[:4000])))

    def reabrir_aviso_do_dia(self, dia: date) -> None:
        self._sql("UPDATE avisos_do_dia SET situacao = 'falhou' WHERE dia = %s", (dia,))

    def inscrever(self, id_aparelho: int, endpoint: str, p256dh: str, auth: str) -> None:
        self._sql("INSERT INTO inscricoes (endpoint, aparelho_id, p256dh, auth) VALUES (%s, %s, %s, %s) "
                  "ON CONFLICT (endpoint) DO UPDATE SET aparelho_id = EXCLUDED.aparelho_id, "
                  "p256dh = EXCLUDED.p256dh, auth = EXCLUDED.auth", (endpoint, id_aparelho, p256dh, auth))

    def inscricoes(self) -> list[dict]:
        return self._sql("SELECT endpoint, p256dh, auth FROM inscricoes ORDER BY criado DESC LIMIT 10")

    def remover_inscricao(self, endpoint: str) -> None:
        self._sql("DELETE FROM inscricoes WHERE endpoint = %s", (endpoint,))

    # -------------------------------------------------- confirmações
    def pedir_confirmacao(self, aparelho: str, acao: str, dados: dict) -> None:
        self._sql("INSERT INTO pendencias (aparelho, acao, dados) VALUES (%s, %s, %s) ON CONFLICT (aparelho) "
                  "DO UPDATE SET acao = EXCLUDED.acao, dados = EXCLUDED.dados, quando = now()",
                  (aparelho, acao, json.dumps(dados, ensure_ascii=False)))

    def retirar_pendencia(self, aparelho: str) -> dict | None:
        """Lê e apaga na mesma instrução: um "sim" repetido nunca executa duas vezes."""
        linhas = self._sql("DELETE FROM pendencias WHERE aparelho = %s "
                           "RETURNING acao, dados, quando > now() - interval '5 minutes' AS valida", (aparelho,))
        return linhas[0] if linhas and linhas[0]["valida"] else None

    # -------------------------------------------------------- registro
    def registrar(self, aparelho: str, acao: str, detalhe: str) -> None:
        self._sql("INSERT INTO registro (aparelho, acao, detalhe) VALUES (%s, %s, %s)", (aparelho, acao, detalhe[:500]))

    def registros(self, quantos: int = 50) -> list[dict]:
        return self._sql("SELECT quando, aparelho, acao, detalhe FROM registro ORDER BY id DESC LIMIT %s", (quantos,))

    # ------------------------------------------------------ aparelhos
    def criar_codigo(self) -> str:
        codigo = "".join(secrets.choice(ALFABETO) for _ in range(8))
        self._sql("DELETE FROM codigos")     # só um código valendo por vez
        self._sql("INSERT INTO codigos VALUES (%s, now() + interval '10 minutes')", (resumo_hash(codigo),))
        return codigo

    def usar_codigo(self, codigo: str) -> bool:
        limpo = re.sub(r"[^A-Z0-9]", "", codigo.upper())
        return bool(self._sql("DELETE FROM codigos WHERE codigo_hash = %s AND expira > now() RETURNING codigo_hash",
                              (resumo_hash(limpo),)))

    def tentativas_erradas(self) -> int:
        self._sql("DELETE FROM tentativas WHERE quando < now() - interval '10 minutes'")
        return self._sql("SELECT count(*) AS n FROM tentativas")[0]["n"]

    def errou_codigo(self) -> None:
        self._sql("INSERT INTO tentativas DEFAULT VALUES")

    def criar_aparelho(self, nome: str, tipo: str) -> str:
        """Devolve a chave uma única vez. No banco fica só o hash."""
        chave = secrets.token_urlsafe(32)
        self._sql("INSERT INTO aparelhos (nome, tipo, chave_hash) VALUES (%s, %s, %s)", (nome[:40], tipo, resumo_hash(chave)))
        return chave

    def reconhecer(self, chave: str) -> dict | None:
        linhas = self._sql("UPDATE aparelhos SET visto = now() WHERE chave_hash = %s RETURNING id, nome, tipo", (resumo_hash(chave),))
        return linhas[0] if linhas else None

    def aparelhos(self) -> list[dict]:
        return self._sql("SELECT id, nome, tipo, criado, visto FROM aparelhos ORDER BY id")

    def remover_aparelho(self, id_aparelho: int) -> bool:
        return bool(self._sql("DELETE FROM aparelhos WHERE id = %s RETURNING id", (id_aparelho,)))
