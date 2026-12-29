"""RotinaTux: cliente não oficial para acessar o WinThor em nuvem no Linux."""

NOME = "RotinaTux"
VERSAO = "2.4.3"
PROJETO = "https://github.com/FlaipyTheHost/RotinaTux"

ID = "rotinatux"
ID_TELA = "rotinatux-tela"  # identifica a janela do Xephyr no ambiente gráfico
ID_XWAYLAND = "org.freedesktop.Xwayland"  # nome fixo da janela do Xwayland
ICONE_GOGLOBAL = "graphon-goglobal"  # instalado no sistema pelo AppController
ID_ANTIGO = "winthor-launcher"  # nome usado até a versão 2.0


class Erro(Exception):
    """Falha com uma mensagem pronta para mostrar a quem usa."""
