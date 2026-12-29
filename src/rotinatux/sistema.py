"""O que o programa precisa encontrar no sistema, e como instalar em cada distribuição."""
import ctypes.util
import os
import shutil
import subprocess
from collections import namedtuple
from pathlib import Path

from .config import CASA

APPCTL = os.environ.get("APPCTL", "/usr/bin/appcontroller")
# A série 6.3 é a última que lista Red Hat entre os clientes; a 6.4 só cita Ubuntu. Clientes
# antigos se conectam a servidores mais novos, então distribuições com .rpm usam esta versão.
REPOSITORIO_GRAPHON = "https://releases.graphon.com/6.x/6.3/6.3.2.34154/"

Componente = namedtuple("Componente", "nome motivo obrigatorio presente pacotes")

GERENCIADORES = ("dnf", "apt-get", "pacman", "zypper")


def _tem(programa):
    return lambda: shutil.which(programa) is not None


COMPONENTES = [
    Componente("Xephyr", "abre o WinThor em uma janela própria", True, _tem("Xephyr"),
               {"dnf": "xorg-x11-server-Xephyr", "apt-get": "xserver-xephyr",
                "pacman": "xorg-server-xephyr", "zypper": "xorg-x11-server-extra"}),
    Componente("Openbox", "organiza as rotinas dentro dessa janela", True, _tem("openbox"),
               dict.fromkeys(GERENCIADORES, "openbox")),
    Componente("Xwayland", "melhora a imagem com escala diferente de 100%", False,
               _tem("Xwayland"),
               {"dnf": "xorg-x11-server-Xwayland", "apt-get": "xwayland",
                "pacman": "xorg-xwayland", "zypper": "xwayland"}),
    Componente("Cofre de senhas", "guarda a senha com segurança", False, _tem("secret-tool"),
               {"dnf": "libsecret", "apt-get": "libsecret-tools",
                "pacman": "libsecret", "zypper": "libsecret-tools"}),
    Componente("Suporte do Qt ao X11", "mostra a barra de tarefas", True,
               lambda: ctypes.util.find_library("xcb-cursor") is not None,
               {"dnf": "xcb-util-cursor", "apt-get": "libxcb-cursor0",
                "pacman": "xcb-util-cursor", "zypper": "libxcb-cursor0"}),
]


def gerenciador():
    """Gerenciador de pacotes que pode ser usado, ou None."""
    if Path("/run/ostree-booted").exists():  # Silverblue, Kinoite: não aceitam o dnf comum
        return None
    return next((g for g in GERENCIADORES if shutil.which(g)), None)


def comando_instalar(componentes, ger):
    pacotes = [c.pacotes[ger] for c in componentes]
    return {"dnf": ["dnf", "install", "-y"],
            "apt-get": ["apt-get", "install", "-y"],
            "pacman": ["pacman", "-S", "--needed", "--noconfirm"],
            "zypper": ["zypper", "--non-interactive", "install"]}[ger] + pacotes


def tem_appcontroller():
    return shutil.which(APPCTL) is not None


def versao_appcontroller():
    """Versão do pacote instalado, ou texto vazio se não der para saber."""
    caminho = shutil.which(APPCTL)
    if not caminho:
        return ""
    for cmd in (["rpm", "-qf", "--qf", "%{VERSION}", caminho], ["dpkg-query", "-S", caminho]):
        if not shutil.which(cmd[0]):
            continue
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            continue
        if cmd[0] == "rpm":
            return r.stdout.strip()
        pacote = r.stdout.split(":")[0]
        r = subprocess.run(["dpkg-query", "-W", "-f=${Version}", pacote],
                           capture_output=True, text=True)
        return r.stdout.strip()
    return ""


def formato_cliente(ger):
    """Formato do AppController para a distribuição, ou None se não houver."""
    return {"dnf": "rpm", "zypper": "rpm", "apt-get": "deb"}.get(ger)


def endereco_cliente(host, formato):
    """O próprio servidor GO-Global oferece o cliente na versão dele."""
    return f"https://{host}:491/clients/AppController.{formato}"


def procurar_cliente(formato):
    """Instalador mais recente nas pastas de download, ou None."""
    achados = []
    for pasta in (CASA / "Downloads", CASA / "Transferências", CASA):
        for prefixo in ("AppController", "gg-client"):
            achados += pasta.glob(f"{prefixo}*.{formato}")
    return max(achados, key=lambda p: p.stat().st_mtime, default=None)


def comando_instalar_cliente(arquivo, ger):
    arquivo = str(Path(arquivo).resolve())
    return {"dnf": ["dnf", "install", "-y", arquivo],
            "apt-get": ["apt-get", "install", "-y", arquivo],
            "zypper": ["zypper", "--non-interactive", "install", arquivo]}[ger]
