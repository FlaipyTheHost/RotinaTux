"""Senha guardada no cofre do sistema (KWallet, GNOME Keyring e outros).

Usa o secret-tool, da libsecret. Sem ele, a senha não é salva: é pedida a cada conexão.
"""
import shutil
import subprocess

from . import ID, ID_ANTIGO
from .config import SENHA_ANTIGA

ESPERA = 120  # segundos: a pessoa pode precisar destravar o cofre


def disponivel():
    return shutil.which("secret-tool") is not None


def _executar(acao, host, usuario, *extras, entrada=None, programa=ID):
    cmd = ["secret-tool", acao, *extras,
           "aplicativo", programa, "servidor", host, "usuario", usuario]
    try:
        return subprocess.run(cmd, input=entrada, capture_output=True, text=True,
                              timeout=ESPERA)
    except (OSError, subprocess.TimeoutExpired):
        return None


def guardar(host, usuario, senha):
    r = _executar("store", host, usuario, f"--label=WinThor ({usuario})", entrada=senha)
    return r is not None and r.returncode == 0


def apagar(host, usuario):
    for programa in (ID, ID_ANTIGO):
        _executar("clear", host, usuario, programa=programa)
    SENHA_ANTIGA.unlink(missing_ok=True)


def _consultar(host, usuario, programa=ID):
    r = _executar("lookup", host, usuario, programa=programa)
    return r.stdout.removesuffix("\n") if r is not None and r.returncode == 0 else ""


def ler(host, usuario):
    senha = _consultar(host, usuario)
    if senha:
        return senha
    senha = _consultar(host, usuario, ID_ANTIGO)
    if senha:
        if guardar(host, usuario, senha):
            _executar("clear", host, usuario, programa=ID_ANTIGO)
        return senha
    return _ler_antiga(host, usuario)


def _ler_antiga(host, usuario):
    """Lê a senha das versões 1.x e a passa para o cofre, apagando o arquivo de texto."""
    try:
        linhas = SENHA_ANTIGA.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return ""
    senha = next((x[6:] for x in linhas if x.startswith("SENHA=")), "")
    if senha and guardar(host, usuario, senha):
        SENHA_ANTIGA.unlink(missing_ok=True)
    return senha
