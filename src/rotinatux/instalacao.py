"""Instala e remove o programa na pasta da própria pessoa, sem precisar de administrador."""
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from . import ID, ID_ANTIGO, ID_TELA, ID_XWAYLAND, Erro
from .config import (
    BARRA, CASA, CONFIG, DADOS, ESTADO, ICONES, SENHA_ANTIGA, ler_config, nome_exibido)

DESTINO = CASA / ".local/bin" / ID
MENU = DADOS / "applications"
MARCA = f"X-Criado-Por={ID}"
ESQUEMA = "x-scheme-handler/appcontroller"
DESTINO_ANTIGO = DESTINO.with_name(ID_ANTIGO)
FIGURA = DADOS / "icons/hicolor/scalable/apps" / f"{ID}.svg"
SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<path d="M27 46h10v7h7v4H20v-4h7z" fill="#2f7391"/>
<rect x="5" y="9" width="54" height="38" rx="5" fill="#2f7391"/>
<rect x="9" y="13" width="46" height="30" rx="2" fill="#e9f1f4"/>
<path d="M20 28h22M34 20l8 8-8 8" fill="none" stroke="#c8641b" stroke-width="5"
 stroke-linecap="round" stroke-linejoin="round"/></svg>
"""


def _atalho(classe, visivel, nome, icone):
    linhas = ["[Desktop Entry]", "Type=Application", "Name=" + nome.replace("\\", "\\\\"),
              "Comment=Cliente não oficial para acessar o WinThor",
              f'Exec="{DESTINO}"' + (" %u" if visivel else ""),
              f"Icon={icone}", f"StartupWMClass={classe}", "Terminal=false", MARCA]
    if visivel:
        linhas += ["Categories=Office;", "Keywords=winthor;totvs;go-global;",
                   f"MimeType={ESQUEMA};"]
    else:
        linhas.append("NoDisplay=true")  # só dá nome e ícone à janela virtual
    return "\n".join(linhas) + "\n"


def _nosso(arquivo):
    try:
        texto = arquivo.read_text(encoding="utf-8")
        return MARCA in texto or f"X-Criado-Por={ID_ANTIGO}" in texto
    except (OSError, UnicodeError):
        return False


def _atualizar_menu():
    for cmd in (["update-desktop-database", str(MENU)], ["kbuildsycoca6"]):
        if shutil.which(cmd[0]):
            subprocess.run(cmd, capture_output=True)


def instalado():
    return DESTINO.exists()


def _padrao_dos_links(definir=None):
    """Programa que abre os links appcontroller://. Com definir, troca para ele."""
    if not shutil.which("xdg-mime"):
        return ""
    cmd = ["default", definir, ESQUEMA] if definir else ["query", "default", ESQUEMA]
    return subprocess.run(["xdg-mime", *cmd], capture_output=True, text=True).stdout.strip()


def _substituir_antigo():
    """Troca a instalação de nome antigo por um elo, para atalhos feitos à mão seguirem."""
    if DESTINO_ANTIGO.is_file() and not DESTINO_ANTIGO.is_symlink():
        elo = DESTINO_ANTIGO.with_name(ID_ANTIGO + ".novo")
        elo.unlink(missing_ok=True)
        elo.symlink_to(DESTINO.name)
        os.replace(elo, DESTINO_ANTIGO)
    for nome in (ID_ANTIGO, "winthor-tela"):
        (MENU / f"{nome}.desktop").unlink(missing_ok=True)


def gravar_atalhos(cfg):
    """Cria os atalhos com o nome e o ícone escolhidos nas configurações."""
    from .icones import nome_no_tema
    MENU.mkdir(parents=True, exist_ok=True)
    titulo, icone = nome_exibido(cfg), nome_no_tema(cfg["icone_goglobal"])
    for classe, visivel in ((ID, True), (ID_TELA, False), (ID_XWAYLAND, False)):
        arquivo = MENU / f"{classe}.desktop"
        # Só o do Xwayland tem nome de outro projeto: não sobrescreve um que já exista.
        if classe == ID_XWAYLAND and arquivo.exists() and not _nosso(arquivo):
            continue
        arquivo.write_text(_atalho(classe, visivel, titulo, icone), encoding="utf-8")
    _atualizar_menu()


def instalar(abrir_links=False):
    origem = Path(os.path.abspath(sys.argv[0]))
    if not zipfile.is_zipfile(origem):
        raise Erro("Instale pelo arquivo gerado por construir.py, não pelo código-fonte.")
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    MENU.mkdir(parents=True, exist_ok=True)
    if not (DESTINO.exists() and origem.samefile(DESTINO)):
        novo = DESTINO.with_name(ID + ".novo")
        shutil.copyfile(origem, novo)
        novo.chmod(0o755)
        os.replace(novo, DESTINO)
    FIGURA.parent.mkdir(parents=True, exist_ok=True)
    FIGURA.write_text(SVG, encoding="utf-8")
    abrir_links = abrir_links or _padrao_dos_links() == f"{ID_ANTIGO}.desktop"
    _substituir_antigo()
    gravar_atalhos(ler_config())
    if abrir_links:
        _padrao_dos_links(definir=f"{ID}.desktop")


def desinstalar(apagar_dados=False):
    """Remove o programa. Devolve o que foi apagado."""
    from .atalhos import restaurar
    restaurar()
    apagados = []
    if DESTINO_ANTIGO.is_symlink():
        DESTINO_ANTIGO.unlink()
    alvos = [DESTINO, FIGURA, *(a for a in (MENU / f"{n}.desktop" for n in (ID, ID_TELA, ID_XWAYLAND))
                        if _nosso(a))]
    if apagar_dados:
        alvos += [CONFIG, BARRA, SENHA_ANTIGA]
        for pasta in (ESTADO, ICONES):
            if pasta.is_dir():
                shutil.rmtree(pasta)
                apagados.append(pasta)
    for alvo in alvos:
        if alvo.exists():
            alvo.unlink()
            apagados.append(alvo)
    _atualizar_menu()
    return apagados
