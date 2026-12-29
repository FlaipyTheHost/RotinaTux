"""Conversa com o KWin e com o serviço de atalhos do KDE, pelo busctl."""
import json
import re
import shutil
import subprocess
import tempfile


def chamar(servico, objeto, interface, metodo, *args):
    """Resultado da chamada D-Bus, ou None se ela falhar ou não estivermos no KDE."""
    if not shutil.which("busctl"):
        return None
    cmd = ["busctl", "--user", "--json=short", "call", servico, objeto, interface, metodo, *args]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        if r.returncode:
            return None
        return json.loads(r.stdout)["data"] if r.stdout.strip() else []
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None


def executar_roteiro(codigo, nome):
    """Carrega um roteiro JavaScript no KWin. Ele fica ativo até ser descarregado."""
    descarregar_roteiro(nome)
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as arquivo:
        arquivo.write(codigo)
        arquivo.flush()
        numero = chamar("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript",
                        "ss", arquivo.name, nome)
        if not numero or not re.fullmatch(r"\d+", str(numero[0])):
            return False
        for objeto in (f"/Scripting/Script{numero[0]}", f"/{numero[0]}"):  # KWin 6 e 5
            if chamar("org.kde.KWin", objeto, "org.kde.kwin.Script", "run") is not None:
                return True
    return False


def descarregar_roteiro(nome):
    chamar("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript", "s", nome)
