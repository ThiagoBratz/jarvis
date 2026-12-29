"""Mini-Pilot: comandos prontos para o PC, sem IA nenhuma.

    "aumenta o volume", "volume em 40", "tira o som"
    "bloqueia a tela"
    "abre a calculadora", "abre o VS Code"
    "modo estudo" (VS Code, site da Alura e volume em 30)
    "modo foco" (VS Code e som mudo)

Segurança: "abre X" só abre o que JÁ está no Menu Iniciar do Windows (ou na
lista curta abaixo). Nunca vira linha de comando, e desinstaladores ficam de
fora. Só o microfone e a tela do próprio PC chegam aqui: iPhone, Alexa e Siri
não passam por este arquivo. O Pilot completo (mouse e teclado) é da Etapa 6.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from hub.comandos import _normalizar
from hub.lembrete_texto import eh_lembrete

NUMEROS = {"zero": 0, "dez": 10, "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60,
           "setenta": 70, "oitenta": 80, "noventa": 90, "cem": 100, "metade": 50, "maximo": 100, "minimo": 5}
DO_WINDOWS = {
    "calculadora": "calc.exe", "bloco de notas": "notepad.exe", "paint": "mspaint.exe",
    "explorador": "explorer.exe", "explorador de arquivos": "explorer.exe", "meus arquivos": "explorer.exe",
    "gerenciador de tarefas": "taskmgr.exe", "configuracoes": "ms-settings:", "configuracoes do windows": "ms-settings:",
}
APELIDOS = {"vscode": "visual studio code", "vs code": "visual studio code", "code": "visual studio code",
            "chrome": "google chrome", "navegador": "brave", "zap": "whatsapp"}
SITE_DE_ESTUDO = "https://cursos.alura.com.br"   # endereço fixo: nunca vem do que foi falado
# Nomes que já são cenas do JARVIS: "abre a agenda" mostra a agenda, não um programa
CENAS = re.compile(r"\b(agenda|clima|tempo|noticias?|e[\s-]?mails?|tarefas?|briefing|notion|jarvis|spotify|musica)\b")
PROIBIDOS = re.compile(r"\b(uninstall|desinstalar?|remover|uninst)\b")


SOBE = r"\b(?:aument\w+|sobe|subir|suba|mais alto)\b"
DESCE = r"\b(?:abaix\w+|baix\w+|diminu\w+|reduz\w*|mais baixo)\b"


def _volume(t: str) -> dict | None:
    """"aumenta o volume pra 70", "volume 70", "deixa o som em metade", "abaixa um pouco o volume"..."""
    if len(t.split()) > 12 or not re.search(r"\b(?:volume|som)\b", t):
        return {"acao": "volume", "passo": 10 if t == "mais alto" else -10} if t in ("mais alto", "mais baixo") else None
    if not re.match(r"(?:aument|sob|sub|abaix|baix|diminu|reduz|deix|coloc|bot|poe|muda|volume|som|mais|um pouco|quero|da pra)", t) \
            or re.search(r"\bvolume (?:de|da|do) \D", t):
        return None                               # "o volume de vendas subiu" não é para o PC
    m = re.search(r"\b(\d{1,3})\b", t) or re.search(r"\b(" + "|".join(NUMEROS) + r")\b", t)
    if m and (re.search(r"\bvolume\b", t) or re.search(SOBE + "|" + DESCE, t) or re.match(r"(?:deixa|coloca|bota|poe)", t)):
        n = int(m[1]) if m[1].isdigit() else NUMEROS[m[1]]
        # "aumenta 10" / "em 10 por cento a mais" soma; "aumenta PRA 10" define
        if re.search(SOBE + "|" + DESCE, t) and not re.search(r"\b(?:pra|para|em|no|na|ate|a) (?:o |os |a )?" + m[1], t):
            return {"acao": "volume", "passo": n if re.search(SOBE, t) else -n}
        return {"acao": "volume", "nivel": min(100, n)}
    if re.search(SOBE, t):
        return {"acao": "volume", "passo": 10}
    if re.search(DESCE, t):
        return {"acao": "volume", "passo": -10}
    return None


def validar(c: dict) -> dict | None:
    """Pedido vindo da nuvem (a IA entendeu uma frase fora do comum): só passa o que está nesta lista."""
    acao = str(c.get("acao", ""))
    if acao in ("bloquear", "mudo"):
        return {"acao": acao}
    if acao == "abrir":
        nome = _normalizar(str(c.get("nome", "")))[:40]
        return {"acao": "abrir", "nome": nome} if nome else None
    if acao == "volume":
        for campo, menor in (("nivel", 0), ("passo", -100)):
            try:
                return {"acao": "volume", campo: max(menor, min(100, int(float(c[campo]))))}
            except (KeyError, TypeError, ValueError):
                continue
    return None


def classificar(texto: str) -> dict | None:
    if eh_lembrete(texto):      # "bota um lembrete às 9 de testar o som" não mexe no volume
        return None
    t = _normalizar(texto)
    t = re.sub(r"^(por favor|pode)\s+", "", t)
    if re.fullmatch(r"(?:(?:ativar|ativa|ative) (?:o )?)?modo (?:de )?estudo", t):
        return {"acao": "modo_estudo"}
    if re.fullmatch(r"(?:(?:ativar|ativa|ative) (?:o )?)?modo (?:de )?foco", t):
        return {"acao": "modo_foco"}
    if re.fullmatch(r"(?:bloqueia|bloquear|bloqueie|trava|tranca)(?: (?:a|o|meu))?(?: (?:tela|pc|computador|windows))?", t):
        return {"acao": "bloquear"}
    if re.fullmatch(r"(?:muta|mutar|tira o som|corta o som|sem som|deixa mudo|desmuta|volta o som|liga o som)", t):
        return {"acao": "mudo"}
    volume = _volume(t)
    if volume:
        return volume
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


# --------------------------------------------- volume do Windows (Core Audio)
# A API oficial, chamada direto pelo ctypes (sem instalar nada). Diferente das
# teclas de volume, ela diz em quanto o volume FICOU: o JARVIS só fala o que
# conferiu. Os números são a posição de cada função na tabela do objeto COM.
def _mixer(usar):
    import ctypes
    from ctypes import POINTER, byref, c_float, c_int, c_ubyte, c_uint, c_ulong, c_ushort, c_void_p

    class Guid(ctypes.Structure):
        _fields_ = [("a", c_ulong), ("b", c_ushort), ("c", c_ushort), ("d", c_ubyte * 8)]

    ole = ctypes.OleDLL("ole32")      # erro do Windows vira OSError sozinho

    def guid(texto: str) -> Guid:
        g = Guid()
        ole.CLSIDFromString(ctypes.c_wchar_p(texto), byref(g))
        return g

    def metodo(objeto, posicao: int, *tipos):
        tabela = ctypes.cast(objeto, POINTER(POINTER(c_void_p))).contents
        funcao = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *tipos)(tabela[posicao])
        return lambda *valores: funcao(objeto, *valores)

    def soltar(objeto) -> None:
        if objeto:
            tabela = ctypes.cast(objeto, POINTER(POINTER(c_void_p))).contents
            ctypes.WINFUNCTYPE(c_ulong, c_void_p)(tabela[2])(objeto)

    iniciou = ctypes.windll.ole32.CoInitializeEx(None, 0) >= 0
    lista, saida, volume = c_void_p(), c_void_p(), c_void_p()
    try:
        ole.CoCreateInstance(byref(guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")), None, 23,
                             byref(guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")), byref(lista))
        metodo(lista, 4, c_int, c_int, POINTER(c_void_p))(0, 1, byref(saida))          # saída de som padrão
        metodo(saida, 3, POINTER(Guid), c_ulong, c_void_p, POINTER(c_void_p))(
            byref(guid("{5CDF2C82-841E-4546-9722-0CF74078229A}")), 23, None, byref(volume))

        def ler() -> int:
            v = c_float()
            metodo(volume, 9, POINTER(c_float))(byref(v))
            return round(v.value * 100)

        def mudar(nivel: int) -> int:
            metodo(volume, 7, c_float, c_void_p)(max(0, min(100, nivel)) / 100, None)
            if nivel > 0:
                metodo(volume, 14, c_int, c_void_p)(0, None)      # estava mudo: volta o som
            return ler()

        def mudo() -> bool:
            m = c_int()
            metodo(volume, 15, POINTER(c_int))(byref(m))
            metodo(volume, 14, c_int, c_void_p)(0 if m.value else 1, None)
            return not m.value

        return usar(ler, mudar, mudo)
    finally:
        for objeto in (volume, saida, lista):
            soltar(objeto)
        if iniciou:
            ctypes.windll.ole32.CoUninitialize()


def _modo_estudo() -> str:
    """VS Code + site de estudo + volume em 30. Um passo que falha não impede os outros."""
    falhas = []
    if not executar({"acao": "abrir", "nome": "vs code"}).startswith("Abrindo"):
        falhas.append("abrir o VS Code")
    try:
        os.startfile(SITE_DE_ESTUDO)                 # noqa: S606 - abre no navegador padrão
    except OSError:
        falhas.append("abrir o site da Alura")
    if executar({"acao": "volume", "nivel": 30}) != "Volume em 30.":
        falhas.append("colocar o volume em 30")
    if falhas:
        return f"Modo estudo ativado, mas não consegui {' nem '.join(falhas)}."
    return "Modo estudo ativado."


def _vs_code_para_frente() -> bool | None:
    """Traz para a frente a janela do VS Code que já está aberta (sem criar outra).

    None: não há janela aberta. True/False: conseguiu ou não trazer para a frente.
    """
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    janelas: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def olhar(janela, _):
        titulo = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(janela, titulo, 512)
        if user32.IsWindowVisible(janela) and titulo.value.endswith("Visual Studio Code"):
            janelas.append(janela)
        return True

    user32.EnumWindows(olhar, 0)
    if not janelas:
        return None
    janela = janelas[0]                              # a primeira é a usada por último
    if user32.IsIconic(janela):
        user32.ShowWindow(janela, 9)                 # 9 = restaurar a janela minimizada
    # O Windows só deixa trocar a janela da frente logo depois de uma tecla: aperta e solta o Alt
    user32.keybd_event(0x12, 0, 0, 0)
    try:
        return bool(user32.SetForegroundWindow(janela))
    finally:
        user32.keybd_event(0x12, 0, 2, 0)


def _modo_foco() -> str:
    """VS Code na frente + som mudo. Não fecha nada. Um passo que falha não impede o outro."""
    falhas = []
    na_frente = _vs_code_para_frente()
    if na_frente is None:
        if not executar({"acao": "abrir", "nome": "vs code"}).startswith("Abrindo"):
            falhas.append("abrir o VS Code")
    elif not na_frente:
        falhas.append("trazer o VS Code para a frente")
    try:
        # mudo() inverte o som: se já estava mudo, a primeira chamada liga, e a segunda muta de novo
        _mixer(lambda ler, mudar, mudo: mudo() or mudo())
    except Exception:  # noqa: BLE001 - sem saída de som, por exemplo
        falhas.append("tirar o som")
    if falhas:
        return f"Modo foco ativado, mas não consegui {' nem '.join(falhas)}."
    return "Modo foco ativado."


def executar(c: dict) -> str:
    """Faz o pedido e devolve a frase para falar."""
    if os.name != "nt":
        return "Isso só funciona no Windows."
    acao = c["acao"]
    if acao == "modo_estudo":
        return _modo_estudo()
    if acao == "modo_foco":
        return _modo_foco()
    if acao == "bloquear":
        import ctypes
        return "Bloqueando a tela." if ctypes.windll.user32.LockWorkStation() else "Não consegui bloquear a tela."
    if acao in ("mudo", "volume"):
        try:
            if acao == "mudo":
                return "Sem som." if _mixer(lambda ler, mudar, mudo: mudo()) else "Som ligado."
            ficou = _mixer(lambda ler, mudar, mudo: mudar(c["nivel"] if "nivel" in c else ler() + c["passo"]))
            return f"Volume em {ficou}."
        except Exception:  # noqa: BLE001 - sem saída de som, por exemplo
            return "Não consegui mexer no volume."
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
