"""Assistente da Etapa 5: faz tudo o que dá sozinho e para só no que depende de você.

Pode rodar de novo quando quiser: o que já está pronto é pulado.
O resumo (sem nenhuma chave) fica em resultados-testes/etapa5.txt.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CON = Path.home() / ".openjarvis" / "connectors"
SAIDA = RAIZ / "resultados-testes" / "etapa5.txt"
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts")]
os.chdir(RAIZ)
SAIDA.parent.mkdir(exist_ok=True)
SAIDA.write_text("", encoding="utf-8")


def diz(texto: str = "") -> None:
    print(texto, flush=True)
    with SAIDA.open("a", encoding="utf-8") as arq:
        arq.write(texto + "\n")


def titulo(texto: str) -> None:
    diz(f"\n=== {texto} ===")


def parar(texto: str) -> None:
    diz(f"\nPAROU: {texto}")
    diz("Nada se perdeu. Avise o Claude e depois rode etapa5.bat de novo.")
    sys.exit(1)


def ler(nome: str) -> dict:
    try:
        return json.loads((CON / nome).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def gravar(nome: str, dados: dict) -> None:
    CON.mkdir(parents=True, exist_ok=True)
    (CON / nome).write_text(json.dumps(dados, indent=2), encoding="utf-8")


def rodar(*cmd: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def copiado() -> str:
    return rodar("powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw").stdout.strip()


def copiar(texto: str) -> None:
    """Entrada padrão, e não linha de comando: a chave não aparece na lista de processos."""
    subprocess.run(["powershell", "-NoProfile", "-Command", "$input | Set-Clipboard"], input=texto, text=True, encoding="utf-8")


# ------------------------------------------------------------ 1. pacotes
def instalar() -> None:
    titulo("1 de 7: instalar o que falta")
    try:
        import openwakeword  # noqa: F401
        import psycopg  # noqa: F401
        import sounddevice  # noqa: F401
        diz("Já instalado.")
    except (ImportError, OSError):
        pacotes = ["psycopg[binary]>=3.2", "sounddevice", "openwakeword==0.6.0"]
        uv = next((str(u) for u in (shutil.which("uv"), Path.home() / ".local/bin/uv.exe",
                                    Path(os.environ.get("LOCALAPPDATA", "")) / "OpenJarvis/bin/uv.exe") if u and Path(u).exists()), None)
        r = rodar(uv, "pip", "install", "--python", sys.executable, *pacotes) if uv else rodar(sys.executable, "-m", "pip", "install", *pacotes)
        if r.returncode:
            parar("a instalação falhou:\n" + (r.stderr or r.stdout)[-1200:])
        diz("Instalado: banco de dados, microfone e Hey Jarvis.")
    r = rodar(sys.executable, "-c", "from openwakeword.utils import download_models as d; d(['hey_jarvis']); "
              "from openwakeword.model import Model; Model(wakeword_models=['hey_jarvis'], inference_framework='onnx'); print('ok')")
    diz('Modelo "Hey Jarvis" pronto.' if "ok" in r.stdout else f'AVISO: o "Hey Jarvis" não carregou: {r.stderr[-400:]}')


# ------------------------------------------------------------ 2. memória
def memoria() -> None:
    titulo("2 de 7: memória (Neon)")
    from cerebro.memoria import Memoria

    def funciona(url: str) -> bool:
        try:
            Memoria(url).fatos(1)      # conecta e cria as tabelas
            return True
        except Exception as erro:  # noqa: BLE001
            diz(f"Não conectei: {type(erro).__name__}")
            return False

    if ler("memoria.json").get("url") and funciona(ler("memoria.json")["url"]):
        diz("Já configurada.")
    else:
        webbrowser.open("https://console.neon.tech")
        diz("Abri o Neon no navegador.")
        diz("  1. Entre com o GitHub (a conta é grátis e não pede cartão).")
        diz("  2. Crie um projeto chamado jarvis. Região: a mais perto de Washington (AWS US East 1).")
        diz("  3. Clique em Connect e depois em Copy snippet (o texto começa com postgresql://).")
        while True:
            input("  4. Com o texto copiado, volte aqui e aperte Enter (não precisa colar): ")
            achou = re.search(r"postgres(?:ql)?://[^\s'\"]+", copiado())
            if not achou:
                diz("O que está copiado não começa com postgresql://. Copie de novo no Neon.")
            elif funciona(achou.group(0)):
                gravar("memoria.json", {"url": achou.group(0)})
                copiar(" ")
                diz("Memória conectada e tabelas criadas.")
                break
    if not ler("nuvem.json").get("token"):
        arq = RAIZ / "dist" / "url-vercel.txt"
        url = arq.read_text(encoding="utf-8").strip() if arq.exists() else input("Endereço do projeto na Vercel (https://...vercel.app): ").strip()
        gravar("nuvem.json", {"url": url.rstrip("/"), "token": secrets.token_urlsafe(32)})
        diz("Chave do PC criada.")


# ------------------------------------------------------------- 3. agenda
def agenda() -> None:
    titulo("3 de 7: agenda sem vencer a cada 7 dias")
    from hub import google_agenda as g

    def testar() -> str:
        """Cria e apaga um evento de teste, para ter certeza de que o robô pode escrever."""
        from datetime import date, timedelta
        try:
            ev = g.criar_evento("Teste do Jarvis", (date.today() + timedelta(days=10)).isoformat(), "10:00")
            g.remover_evento(ev["id"])
            return ""
        except Exception as erro:  # noqa: BLE001
            return str(erro)[:200]

    if g.conta_servico() and not testar():
        diz("Já configurada.")
        return
    if g.id_da_agenda() == "primary":
        diz("PULEI: não achei o link da agenda no agenda.json. O Claude resolve depois.")
        return
    if not g.conta_servico():
        webbrowser.open("https://console.cloud.google.com/iam-admin/serviceaccounts")
        diz("Abri o Google Cloud. Use o mesmo projeto do Jarvis (nome no topo da página).")
        diz("  1. Criar conta de serviço > nome: jarvis > Criar e continuar > Concluir.")
        diz("  2. Clique na conta criada > aba Chaves > Adicionar chave > Criar nova chave > JSON.")
        diz("     Um arquivo vai para a pasta Downloads. Não precisa abrir.")
        while not g.conta_servico():
            if input("  3. Aperte Enter quando baixar (ou digite P para pular): ").strip().lower() == "p":
                diz("PULEI: pelo celular e pela Alexa a agenda fica só para leitura.")
                return
            for arq in sorted((Path.home() / "Downloads").glob("*.json"), key=lambda a: a.stat().st_mtime, reverse=True)[:15]:
                try:
                    dados = json.loads(arq.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if isinstance(dados, dict) and dados.get("type") == "service_account":
                    gravar("google_servico.json", dados)
                    arq.unlink()               # a chave não fica solta em Downloads
                    break
            else:
                diz("Não achei o arquivo em Downloads.")
        diz("Chave guardada no lugar certo.")
    copiar(g.conta_servico()["client_email"])
    webbrowser.open("https://calendar.google.com/calendar/u/0/r/settings")
    diz("Abri as configurações do Google Agenda. O e-mail do robô já está copiado.")
    diz("  4. À esquerda, clique na agenda que o Jarvis usa > Compartilhar com pessoas > Adicionar pessoas.")
    diz("  5. Cole o e-mail, escolha 'Fazer alterações nos eventos' e clique em Enviar.")
    while True:
        if input("  6. Aperte Enter para eu testar (ou P para pular): ").strip().lower() == "p":
            diz("PULEI o teste da agenda.")
            return
        erro = testar()
        if not erro:
            diz("Agenda funcionando: criei e apaguei um evento de teste.")
            return
        diz(f"Ainda não deu: {erro}. Pode levar um minuto para o Google liberar.")


# ------------------------------------------------------------- 4. testes
def testes() -> None:
    titulo("4 de 7: testes")
    r = rodar(sys.executable, "scripts/testar_alexa_nuvem.py")
    ultima = (r.stdout.strip().splitlines() or ["sem resultado"])[-1]
    diz(f"Alexa e cérebro: {ultima}")
    if r.returncode:
        parar("algum teste falhou:\n" + "\n".join(x for x in r.stdout.splitlines() if "FALHA" in x) + r.stderr[-600:])


# ------------------------------------------------------------- 5. Vercel
def vercel() -> None:
    titulo("5 de 7: chaves na Vercel")
    import empacotar_alexa_nuvem as emp

    s, avisos = emp.montar_segredos()
    for aviso in avisos:
        diz(f"  ! {aviso}")
    destino = emp.empacotar(s)
    marca = RAIZ / "dist" / "enviado.txt"
    import hashlib
    # o tempo de resposta do Gemini muda a cada teste: não conta como mudança
    s["gemini"].pop("segundos", None)
    agora = hashlib.sha256(json.dumps(s, sort_keys=True).encode()).hexdigest()
    if marca.exists() and marca.read_text() == agora:
        diz("Nada mudou desde a última vez.")
        return
    copiar(destino.read_text(encoding="ascii"))
    webbrowser.open("https://vercel.com/d?to=/[team]/[project]/settings/environment-variables&title=Projeto+Jarvis")
    diz("Abri a Vercel. O valor novo já está copiado.")
    diz("  1. Escolha o projeto jarvis.")
    diz("  2. Em JARVIS_SEGREDOS, clique nos três pontos > Edit.")
    diz("  3. Apague o valor antigo, cole o novo e clique em Save. Não precisa fazer Redeploy.")
    input("  4. Aperte Enter quando salvar: ")
    copiar(" ")
    marca.write_text(agora)


# -------------------------------------------------------------- 6. envio
NOMES_PROIBIDOS = re.compile(r"connectors|\.env$|segredos|_token|client_secret|google_servico|memoria\.json|nuvem\.json|^dist/|resultados-testes|\.lnk$|\.onnx$", re.I)


def valores_secretos() -> list[str]:
    achados: list[str] = []

    def juntar(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if isinstance(x, str) and re.search(r"key|token|senha|secret|url|user_id|skill_id|usuario|email|bairro", k, re.I) and len(x) >= 6:
                    achados.append(x)
                else:
                    juntar(x)
        elif isinstance(v, list):
            for x in v:
                juntar(x)

    for arq in CON.glob("*.json"):
        if arq.name != "news_rss.json":          # endereços públicos
            juntar(ler(arq.name))
    return [a for a in achados if not a.startswith(("https://oauth2.googleapis", "https://accounts.google", "https://www.googleapis"))]


MENSAGEM = ("Etapa 5: agente pessoal com memoria compartilhada",
            "Cerebro unico na nuvem (Gemini com ferramentas) para iPhone, Alexa e PC, memoria em PostgreSQL (Neon), "
            "coordenador e especialistas com confirmacao antes de apagar, app PWA com login por codigo, Atalho da Siri, "
            "Hey Jarvis no PC, comandos do computador e qwen local como reserva.")


def enviar(mensagem: tuple = MENSAGEM) -> None:
    titulo("6 de 7: GitHub e publicação")
    rodar("git", "add", "-A")
    nomes = rodar("git", "diff", "--cached", "--name-only").stdout.split("\n")
    diferenca = rodar("git", "diff", "--cached", "-U0").stdout
    novas = "\n".join(x for x in diferenca.splitlines() if x.startswith("+"))
    ruins = [n for n in nomes if n and NOMES_PROIBIDOS.search(n) and n not in ("scripts/empacotar_alexa_nuvem.py",)]
    if ruins or any(v in novas for v in valores_secretos()):
        rodar("git", "reset")
        parar(f"tinha segredo no commit e eu bloqueei o envio. Arquivos: {ruins or 'uma chave dentro do código'}")
    if any(nomes):
        r = rodar("git", "commit", *[x for texto in mensagem for x in ("-m", texto)])
        if r.returncode:
            parar("o commit falhou:\n" + (r.stdout + r.stderr)[-600:])
    r = rodar("git", "push")
    if r.returncode:
        parar("o envio ao GitHub falhou:\n" + r.stderr[-600:])
    diz("Código no GitHub: " + rodar("git", "log", "-1", "--oneline").stdout.strip())

    from hub import nuvem
    diz("Esperando a Vercel publicar (1 a 3 minutos)...")
    erro = ""
    for _ in range(40):
        time.sleep(8)
        try:
            nuvem.pedir("quem")
            break
        except nuvem.SemNuvem as e:
            erro = str(e)
    else:
        parar(f"a nuvem não aceitou a chave do PC ({erro}). Confira se o valor da Vercel foi salvo.")
    diz("Nuvem no ar e reconhecendo este PC.")
    for frase in ("que horas são", "responde só com a palavra pronto", "minhas tarefas"):
        for tentativa in (1, 2, 3):      # logo depois de publicar, a troca de versão pode falhar um pedido
            inicio = time.monotonic()
            try:
                nuvem.conversar(frase)
                diz(f'  "{frase}" -> respondeu em {time.monotonic() - inicio:.1f} s')
                break
            except nuvem.SemNuvem as e:
                diz(f'  "{frase}" -> tentativa {tentativa} falhou ({e})')
                time.sleep(5)


# ----------------------------------------------------------- 7. PC e fim
def ligar() -> None:
    titulo("7 de 7: ligar o JARVIS novo")
    # Sem capturar a saída: o Hub nasce deste PowerShell, herda o "cano" da saída e
    # este assistente ficaria esperando para sempre o Hub fechar.
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "scripts/reiniciar-jarvis.ps1", "-Escondido"],
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False)
    # o ícone da bandeja também mudou: fecha o antigo e abre o novo
    rodar("powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*.exe' -and "
          "$_.CommandLine -match '-m hub\\.bandeja' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(pythonw if pythonw.exists() else sys.executable), "-m", "hub.bandeja", "--abrir"], cwd=RAIZ,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    import httpx
    estado = {}
    for _ in range(20):
        time.sleep(4)
        try:
            estado = httpx.get("http://127.0.0.1:8080/api/despertar", timeout=4).json()
            if estado.get("instalado") is not None and (estado.get("ouvindo") or estado.get("erro")):
                break
        except (httpx.HTTPError, ValueError):
            continue
    if estado.get("ouvindo"):
        diz('Ligado e ouvindo. Diga "Hey Jarvis" e faça uma pergunta.')
    else:
        diz(f'Ligado, mas o "Hey Jarvis" não abriu o microfone: {estado.get("erro") or "o Hub não respondeu"}')

    # direto do arquivo, em UTF-8: pela entrada padrão o Windows poderia estragar os acentos
    rodar("powershell", "-NoProfile", "-Command", "Get-Content -Raw -Encoding UTF8 alexa\\modelo-interacao.json | Set-Clipboard")
    webbrowser.open("https://developer.amazon.com/alexa/console/ask")
    diz("\nALEXA: abri o console, e o modelo novo já está copiado.")
    diz("  Skill Jarvis > Build > Interaction Model > JSON Editor > apague tudo, cole, Save e Build skill.")
    diz("\nIPHONE: abra este endereço no Safari, toque em Compartilhar > Adicionar à Tela de Início e abra pelo ícone:")
    diz(f"  {ler('nuvem.json').get('url')}")
    from hub import nuvem
    try:
        c = nuvem.pedir("codigo")["codigo"]
        print(f"\n  Código para conectar: {c[:4]}-{c[4:]}  (vale 10 minutos; outro: ícone do Jarvis > Conectar celular)")
    except nuvem.SemNuvem as erro:
        diz(f"  Não consegui criar o código: {erro}")
    diz("\nFIM")


if __name__ == "__main__":
    if "--enviar" in sys.argv:       # scripts/enviar.bat: só GitHub + publicação, com a mesma trava de segredos
        enviar((sys.argv[sys.argv.index("--enviar") + 1],))
        diz("\nFIM")
        sys.exit(0)
    try:
        for passo in (instalar, memoria, agenda, testes, vercel, enviar, ligar):
            passo()
    except (KeyboardInterrupt, EOFError):
        parar("você fechou no meio.")
