"""Mini-Pilot: comandos prontos para o PC, sem IA nenhuma.

    "aumenta o volume", "volume em 40", "tira o som"
    "bloqueia a tela"
    "abre a calculadora", "abre o VS Code"

Segurança: "abre X" só abre o que JÁ está no Menu Iniciar do Windows (ou na
lista curta abaixo). Nunca vira linha de comando, e desinstaladores ficam de
fora. Só o microfone e a tela do próprio PC chegam aqui: iPhone, Alexa e Siri
não passam por este arquivo. O Pilot completo (mouse e teclado) é da Etapa 6.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

from hub.comandos import _normalizar

NUMEROS = {"zero": 0, "dez": 10, "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60,
           "setenta": 70, "oitenta": 80, "noventa": 90, "cem": 100, "metade": 50, "maximo": 100, "minimo": 5}
DO_WINDOWS = {
    "calculadora": "calc.exe", "bloco de notas": "notepad.exe", "paint": "mspaint.exe",
    "explorador": "explorer.exe", "explorador de arquivos": "explorer.exe", "meus arquivos": "explorer.exe",
    "gerenciador de tarefas": "taskmgr.exe", "configuracoes": "ms-settings:", "configuracoes do windows": "ms-settings:",
}
APELIDOS = {"vscode": "visual studio code", "vs code": "visual studio code", "code": "visual studio code",
            "chrome": "google chrome", "navegador": "brave", "zap": "whatsapp"}
# Nomes que já são cenas do JARVIS: "abre a agenda" mostra a agenda, não um programa
CENAS = re.compile(r"\b(agenda|clima|tempo|noticias?|e[\s-]?mails?|tarefas?|briefing|notion|jarvis|spotify|musica)\b")
PROIBIDOS = re.compile(r"\b(uninstall|desinstalar?|remover|uninst)\b")


def classificar(texto: str) -> dict | None:
    t = _normalizar(texto)
    t = re.sub(r"^(por favor|pode)\s+", "", t)
    if re.fullmatch(r"(?:bloqueia|bloquear|bloqueie|trava|tranca)(?: (?:a|o|meu))?(?: (?:tela|pc|computador|windows))?", t):
        return {"acao": "bloquear"}
    if re.fullmatch(r"(?:muta|mutar|tira o som|corta o som|sem som|deixa mudo|desmuta|volta o som|liga o som)", t):
        return {"acao": "mudo"}
    m = re.fullmatch(r"(?:(?:bota|coloca|deixa|poe) )?(?:o )?volume (?:em|no|na|pra|para|a) (\d{1,3}|\w+)(?: (?:por cento|porcento))?", t)
    if m:
        n = int(m[1]) if m[1].isdigit() else NUMEROS.get(m[1])
        return {"acao": "volume", "nivel": min(100, n)} if n is not None else None
    if re.fullmatch(r"(?:aumenta|aumentar|sobe|subir)(?: (?:o|um pouco o|mais o))? (?:volume|som)(?: (?:um pouco|mais))?|mais alto", t):
        return {"acao": "volume", "passo": 10}
    if re.fullmatch(r"(?:abaixa|abaixar|baixa|diminui|diminuir)(?: (?:o|um pouco o|mais o))? (?:volume|som)(?: (?:um pouco|mais))?|mais baixo", t):
        return {"acao": "volume", "passo": -10}
    m = re.fullmatch(r"(?:abre|abrir|abra|inicia|iniciar|executa)(?: (?:o|a|os|as|meu|minha))?(?: (?:programa|aplicativo|app))?(?: (?:o|a|do|da))? (.{2,40})", t)
    if m and not CENAS.search(m[1]):
        return {"acao": "abrir", "nome": m[1].strip()}
    return None


def _menu_iniciar() -> dict[str, Path]:
    """{nome normalizado: atalho} de tudo o que está no Menu Iniciar."""
    achados: dict[str, Path] = {}
    for base in ("%ProgramData%", "%AppData%"):
        pasta = Path(os.path.expandvars(base)) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        if pasta.is_dir():
            for atalho in pasta.rglob("*.lnk"):
                nome = _normalizar(atalho.stem)
                if nome and not PROIBIDOS.search(nome):
                    achados.setdefault(nome, atalho)
    return achados


def procurar(nome: str, programas: dict[str, Path]) -> tuple[str, Path] | None:
    """Nome igual; depois nome que contém todas as palavras faladas (o mais curto ganha)."""
    nome = APELIDOS.get(nome, nome)
    if nome in programas:
        return nome, programas[nome]
    palavras = set(nome.split())
    candidatos = [n for n in programas if palavras <= set(n.split())]
    if not candidatos:
        return None
    melhor = min(candidatos, key=len)
    return melhor, programas[melhor]


# Teclas de volume do teclado: cada toque muda 2%
_MUDO, _MENOS, _MAIS = 0xAD, 0xAE, 0xAF


def _tecla(codigo: int, vezes: int = 1) -> None:
    import ctypes
    for _ in range(vezes):
        ctypes.windll.user32.keybd_event(codigo, 0, 0, 0)
        ctypes.windll.user32.keybd_event(codigo, 0, 2, 0)
        time.sleep(0.004)


def executar(c: dict) -> str:
    """Faz o pedido e devolve a frase para falar."""
    if os.name != "nt":
        return "Isso só funciona no Windows."
    acao = c["acao"]
    if acao == "bloquear":
        import ctypes
        return "Bloqueando a tela." if ctypes.windll.user32.LockWorkStation() else "Não consegui bloquear a tela."
    if acao == "mudo":
        _tecla(_MUDO)
        return ""
    if acao == "volume":
        if "nivel" in c:
            _tecla(_MENOS, 50)                       # zera e sobe até o ponto certo
            _tecla(_MAIS, round(c["nivel"] / 2))
            return f"Volume em {c['nivel']}."
        _tecla(_MAIS if c["passo"] > 0 else _MENOS, abs(c["passo"]) // 2)
        return ""
    nome = c["nome"]
    try:
        if nome in DO_WINDOWS:
            os.startfile(DO_WINDOWS[nome])           # noqa: S606 - lista fixa acima
            return f"Abrindo {nome}."
        achou = procurar(nome, _menu_iniciar())
        if not achou:
            return f"Não achei {nome} no Menu Iniciar."
        os.startfile(achou[1])                       # noqa: S606 - atalho que já existe no Menu Iniciar
        return f"Abrindo {achou[1].stem}."
    except OSError:
        return f"Não consegui abrir {nome}."
