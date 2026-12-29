"""Entrega o Alt+Tab à tela virtual enquanto ela está em foco, no KDE Plasma.

O KWin captura o Alt+Tab antes de qualquer janela. Enquanto a tela virtual tem o foco, este
módulo tira essa tecla do alternador do sistema e, ao perder o foco, a devolve. Os outros
atalhos não são tocados.

O KDE grava os atalhos em disco. Para ninguém ficar sem Alt+Tab depois de uma queda, os
valores originais são salvos antes da mudança e devolvidos quando a tela fecha, ao abrir o
programa ou no próximo login.
"""
import importlib.util
import os
import signal
import sys
import time

from . import ID, ID_TELA, NOME
from .config import CONFIG, ESTADO, gravar_json, ler_json
from .kwin import chamar, descarregar_roteiro, executar_roteiro
from .sessao import nome_processo

SALVOS = ESTADO / "atalhos.json"
LOGIN = CONFIG.with_name("autostart") / f"{ID}-atalhos.desktop"
ROTEIRO = f"{ID}-foco"
INTERFACE = "io.github.rotinatux.Foco"

ALT, SHIFT, META = 0x08000000, 0x02000000, 0x10000000
TAB, BACKTAB = 0x01000001, 0x01000002
ALT_TAB = {ALT | TAB, ALT | SHIFT | TAB, ALT | BACKTAB, ALT | SHIFT | BACKTAB}
# Ação do KWin -> tecla que deve continuar com o sistema
ACOES = {"Walk Through Windows": META | TAB,
         "Walk Through Windows (Reverse)": META | SHIFT | BACKTAB}

CODIGO = """
function avisar(w) {
    var nossa = !!w && (w.pid === %d || String(w.resourceName) === "%s");
    callDBus("%s", "/", "%s", "foco", nossa);
}
(workspace.windowActivated || workspace.clientActivated).connect(avisar);
avisar(workspace.activeWindow || workspace.activeClient);
"""


def _servico(metodo, *args):
    return chamar("org.kde.kglobalaccel", "/kglobalaccel", "org.kde.KGlobalAccel", metodo, *args)


def _validas(teclas):
    """Cada sequência precisa ter exatamente 4 inteiros: fora disso, o KWin pode cair."""
    return isinstance(teclas, list) and all(
        isinstance(t, list) and len(t) == 4 and all(type(n) is int for n in t) for t in teclas)


def ler(acao):
    dados = _servico("shortcutKeys", "as", "4", "kwin", acao, "KWin", acao)
    if not dados or not isinstance(dados[0], list):
        return None
    teclas = [t[0] for t in dados[0] if isinstance(t, list) and t]
    return teclas if _validas(teclas) else None


def _gravar(acao, teclas):
    if not _validas(teclas):
        return False
    args = [str(len(teclas))]
    for t in teclas:
        args += ["4", *map(str, t)]
    return _servico("setForeignShortcutKeys", "asa(ai)", "4", "kwin", acao, "KWin", acao,
                    *args) is not None


def disponivel():
    return importlib.util.find_spec("PyQt6.QtDBus") is not None and ler("Walk Through Windows") is not None


def sem_alt_tab(teclas, do_sistema, livre):
    """As teclas da ação sem o Alt+Tab. Inclui a do sistema se ninguém mais a usa."""
    restantes = [t for t in teclas if t[0] not in ALT_TAB]
    if livre and all(t[0] != do_sistema for t in restantes):
        restantes.append([do_sistema, 0, 0, 0])
    return restantes


def liberar():
    """Tira o Alt+Tab do sistema, depois de garantir como devolvê-lo."""
    if SALVOS.exists():
        return
    originais = {acao: ler(acao) for acao in ACOES}
    if None in originais.values() or not any(
            t[0] in ALT_TAB for teclas in originais.values() for t in teclas):
        return
    gravar_json(SALVOS, originais)
    LOGIN.parent.mkdir(parents=True, exist_ok=True)
    LOGIN.write_text(f"""[Desktop Entry]
Type=Application
Name={NOME}
Exec="{os.path.abspath(sys.argv[0])}" --restaurar-atalhos
OnlyShowIn=KDE;
NoDisplay=true
""", encoding="utf-8")
    for acao, tecla in ACOES.items():
        livre = _servico("globalShortcutAvailable", "(ai)s", "4", str(tecla), "0", "0", "0",
                         "kwin") == [True]
        _gravar(acao, sem_alt_tab(originais[acao], tecla, livre))


def restaurar(espera=0):
    """Devolve os atalhos originais. Só esquece deles depois de conferir."""
    originais = {a: t for a, t in ler_json(SALVOS).items() if a in ACOES and _validas(t)}
    limite = time.monotonic() + espera
    while originais:
        for acao, teclas in originais.items():
            _gravar(acao, teclas)
        if all(ler(acao) == teclas for acao, teclas in originais.items()):
            break
        if time.monotonic() >= limite:
            return False
        time.sleep(1)
    SALVOS.unlink(missing_ok=True)
    LOGIN.unlink(missing_ok=True)
    return True


def vigiar(pid):
    """Acompanha o foco da tela virtual até ela fechar."""
    from PyQt6.QtCore import QCoreApplication, QObject, QTimer, pyqtClassInfo, pyqtSlot
    from PyQt6.QtDBus import QDBusConnection

    @pyqtClassInfo("D-Bus Interface", INTERFACE)
    class Foco(QObject):
        @pyqtSlot(bool)
        def foco(self, nossa):
            (liberar if nossa else restaurar)()

    app = QCoreApplication(sys.argv[:1])
    receptor, bus = Foco(), QDBusConnection.sessionBus()
    bus.registerObject("/", receptor, QDBusConnection.RegisterOption.ExportAllSlots)
    for sinal in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sinal, lambda *_: app.quit())
    relogio = QTimer()
    relogio.timeout.connect(lambda: None if nome_processo(pid) else app.quit())
    relogio.start(500)
    try:
        if executar_roteiro(CODIGO % (pid, ID_TELA, bus.baseService(), INTERFACE), ROTEIRO):
            app.exec()
    finally:
        descarregar_roteiro(ROTEIRO)
        restaurar(espera=3)
    return 0


def argumento(pid):
    """Comando que inicia a vigilância em outro processo."""
    return [sys.executable, os.path.abspath(sys.argv[0]), "--atalhos", str(pid)]
