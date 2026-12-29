"""Ajustes na janela da tela virtual, feitos por fora: ícone e tamanho inicial."""
import time

from PyQt6.QtGui import QImage

from . import ID, ID_TELA, Erro
from .kwin import descarregar_roteiro, executar_roteiro
from .x11 import X11

# No Wayland, só o próprio ambiente gráfico pode maximizar a janela de outro programa.
# O roteiro atende ao KWin 5 e ao 6, e a janela pode aparecer antes ou depois dele.
ROTEIRO_KWIN = """
function ajustar(w) {
    if (w && w.pid === %d && w.normalWindow) w.setMaximize(true, true);
}
(workspace.windowList ? workspace.windowList() : workspace.clientList()).forEach(ajustar);
(workspace.windowAdded || workspace.clientAdded).connect(ajustar);
"""


def ajustar(cfg, tela, figura):
    """Prepara a janela recém-aberta. É só aparência: se algo falhar, a conexão segue."""
    maximizar = cfg["maximizada"] and not cfg["cheia"]
    if cfg["modo"] == "xephyr":
        _ajustar_xephyr(figura, maximizar)
    elif maximizar:
        _maximizar_no_kwin(tela["pid"])


def _ajustar_xephyr(figura, maximizar):
    try:
        x11 = X11()
    except (Erro, OSError):
        return
    dados = []
    for lado in (16, 22, 32, 48, 64, 128):
        img = figura.pixmap(lado, lado).toImage().convertToFormat(QImage.Format.Format_ARGB32)
        if not img.isNull():
            dados += [img.width(), img.height()]
            dados += [img.pixel(x, y) for y in range(img.height()) for x in range(img.width())]
    limite = time.monotonic() + 3
    while time.monotonic() < limite:
        achadas = [j for j in x11.ler(x11.raiz, "_NET_CLIENT_LIST") or []
                   if ID_TELA.encode() in (x11.ler(j, "WM_CLASS") or b"").split(b"\0")]
        for j in achadas:
            if dados:
                x11.gravar(j, "_NET_WM_ICON", "CARDINAL", dados)
            x11.gravar(j, "_KDE_NET_WM_DESKTOP_FILE", "UTF8_STRING", ID_TELA.encode())
            if maximizar:
                x11.maximizar(j)
        if achadas:
            if maximizar:
                time.sleep(0.5)  # o AppController precisa nascer já no tamanho final
            return
        time.sleep(0.1)


def _maximizar_no_kwin(pid):
    nome = f"{ID}-maximizar"
    if executar_roteiro(ROTEIRO_KWIN % pid, nome):
        time.sleep(1)  # tempo para a janela aparecer e crescer
        descarregar_roteiro(nome)
