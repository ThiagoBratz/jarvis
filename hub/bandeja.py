"""Ícone do JARVIS na bandeja do Windows (a "setinha" perto do relógio).

- Clique no ícone: abre a tela do JARVIS (e liga o Hub, se estiver desligado)
- Botão direito: Abrir · Briefing agora · Reiniciar · Desligar · Sair

Roda escondido (pythonw) e inicia junto com o Windows: o atalho na pasta
Inicializar é criado por scripts\\instalar-atalho.bat.

    pythonw -m hub.bandeja            # ícone + liga o Hub em segundo plano
    pythonw -m hub.bandeja --sem-hub  # só o ícone
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from hub.tela import HOST, PORTA, URL, abrir_tela

PASTA_REPO = Path(__file__).resolve().parent.parent
PASTA_DADOS = Path(os.path.expanduser("~")) / ".openjarvis"
ICONE = Path(__file__).parent / "static" / "favicon.png"
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def hub_no_ar(espera: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(f"{URL}/api/status", timeout=espera) as r:
            return r.status == 200
    except OSError:
        return False


def python_do_venv() -> str:
    """python.exe do mesmo venv (o ícone roda no pythonw.exe; o Hub precisa do console escondido)."""
    exe = Path(sys.executable)
    candidato = exe.with_name("python.exe")
    return str(candidato if candidato.exists() else exe)


def ligar_hub() -> None:
    if hub_no_ar():
        return
    log = open(PASTA_DADOS / "hub.log", "w", encoding="utf-8")
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    subprocess.Popen([python_do_venv(), "-m", "hub", "--sem-navegador"], cwd=PASTA_REPO,
                     stdout=log, stderr=subprocess.STDOUT, env=env, creationflags=SEM_JANELA)


def esperar_hub(segundos: float = 40) -> bool:
    fim = time.time() + segundos
    while time.time() < fim:
        if hub_no_ar():
            return True
        time.sleep(0.7)
    return False


def tela_aberta() -> bool:
    """A tela em modo quiosque usa o perfil JarvisTela: procura esse Edge."""
    saida = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
                            "Where-Object { $_.CommandLine -like '*JarvisTela*' } | Measure-Object).Count"],
                           capture_output=True, text=True, creationflags=SEM_JANELA).stdout.strip()
    return saida not in ("", "0")


def abrir(icone=None, _item=None) -> None:
    threading.Thread(target=abrir_agora, args=(icone,), daemon=True).start()


def abrir_agora(icone=None) -> None:
    if not hub_no_ar():
        avisar(icone, "Ligando o JARVIS…")
        ligar_hub()
        if not esperar_hub():
            avisar(icone, f"O Hub não respondeu. Veja {PASTA_DADOS / 'hub.log'}")
            return
    if not tela_aberta():
        abrir_tela()
    else:   # já aberta: só traz a janela para a frente (abrir de novo duplicaria a tela)
        subprocess.Popen(["powershell", "-NoProfile", "-Command",
                          "(New-Object -ComObject WScript.Shell).AppActivate('J.A.R.V.I.S.') | Out-Null"],
                         creationflags=SEM_JANELA)


def briefing(icone=None, _item=None) -> None:
    def tarefa():
        abrir_agora(icone)
        if esperar_hub():
            try:
                urllib.request.urlopen(urllib.request.Request(f"{URL}/api/tela/briefing", method="POST", data=b""), timeout=5)
            except OSError:
                pass
    threading.Thread(target=tarefa, daemon=True).start()


def reiniciar(icone=None, _item=None) -> None:
    script = PASTA_REPO / "scripts" / "reiniciar-jarvis.ps1"
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Escondido"],
                     cwd=PASTA_REPO, creationflags=SEM_JANELA)
    avisar(icone, "Reiniciando o JARVIS…")


def desligar(icone=None, _item=None) -> None:
    comando = ("Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'python.exe' -or $_.Name -eq 'pythonw.exe') "
               "-and $_.CommandLine -match '-m hub(\\s|$)' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; "
               "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -like '*JarvisTela*' } | "
               "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; "
               "Get-Process -Name ngrok -ErrorAction SilentlyContinue | Stop-Process -Force")
    subprocess.Popen(["powershell", "-NoProfile", "-Command", comando], creationflags=SEM_JANELA)
    avisar(icone, "JARVIS desligado. Clique no ícone para ligar de novo.")


def ouvindo_chamado(_item=None) -> bool:
    from hub import despertar
    return despertar.config()["ligado"]


def alternar_chamado(icone=None, _item=None) -> None:
    from hub import despertar
    cfg = despertar.ligar(not despertar.config()["ligado"])
    avisar(icone, 'Pode chamar: "Hey Jarvis"' if cfg["ligado"] else "Parei de ouvir o microfone.")


def conectar_celular(icone=None, _item=None) -> None:
    subprocess.Popen(["cmd", "/c", str(PASTA_REPO / "scripts" / "conectar-celular.bat")], cwd=PASTA_REPO,
                     creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))


def sair(icone, _item=None) -> None:
    icone.stop()


def avisar(icone, texto: str) -> None:
    try:
        if icone is not None and getattr(icone, "HAS_NOTIFICATION", False):
            icone.notify(texto, "J.A.R.V.I.S.")
    except Exception:  # noqa: BLE001
        pass


def _unico() -> object | None:
    """Trava de "só um ícone": uma porta local que só um processo consegue ocupar."""
    import socket
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 8079))
        return s
    except OSError:
        s.close()
        return None


def main() -> None:
    trava = _unico()
    if trava is None:            # o ícone já está rodando: só abre a tela (atalho do Menu Iniciar)
        if "--abrir" in sys.argv:
            abrir_agora()
        return
    try:
        import pystray
        from PIL import Image
    except ImportError:
        print("Falta instalar pystray e pillow (rode scripts\\instalar-extras.bat)")
        sys.exit(1)
    if "--abrir" in sys.argv:
        abrir()
    elif "--sem-hub" not in sys.argv:
        threading.Thread(target=ligar_hub, daemon=True).start()
    imagem = Image.open(ICONE).convert("RGBA")
    menu = pystray.Menu(
        pystray.MenuItem("Abrir JARVIS", abrir, default=True),   # default = clique esquerdo no ícone
        pystray.MenuItem("Briefing agora", briefing),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem('Ouvir "Hey Jarvis"', alternar_chamado, checked=ouvindo_chamado),
        pystray.MenuItem("Conectar celular…", conectar_celular),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Reiniciar JARVIS", reiniciar),
        pystray.MenuItem("Desligar JARVIS", desligar),
        pystray.MenuItem("Abrir pasta do projeto", lambda i, it: os.startfile(PASTA_REPO)),  # noqa: S606
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Sair (só o ícone)", sair),
    )
    icone = pystray.Icon("jarvis", imagem, f"J.A.R.V.I.S. · {HOST}:{PORTA}", menu)
    icone.run()


if __name__ == "__main__":
    main()
