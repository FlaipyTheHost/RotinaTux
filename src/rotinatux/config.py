"""Caminhos e opções salvas."""
import json
import os
import re
from pathlib import Path

from . import ID_ANTIGO, NOME

CASA = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or CASA / ".config") / "rotinatux.json"
ESTADO = Path(os.environ.get("XDG_STATE_HOME") or CASA / ".local/state") / "rotinatux"
DADOS = Path(os.environ.get("XDG_DATA_HOME") or CASA / ".local/share")

BARRA = CONFIG.with_name("rotinatux-barra.json")
ICONES = CONFIG.with_name("rotinatux-icones")
SENHA_ANTIGA = CONFIG.with_name(f"{ID_ANTIGO}.conf")  # versões 1.x guardavam a senha aqui
TELA_ATUAL = ESTADO / "tela.json"
REGISTRO = ESTADO / "registro.log"

PADRAO = {
    "host": "",
    "usuario": "",
    "app": "WinThor",
    "lembrar_senha": False,
    "acao": "winthor",
    "modo": "auto",
    "video": "cpu",
    "resolucao": "1600x900",
    "maximizada": True,
    "cheia": False,
    "barra": True,
    "alt_tab": True,
    "um_monitor": True,
    "fechar_apos": False,
    "nome": "",
    "icone_goglobal": False,
}

ACOES = [("winthor", "WinThor"),
         ("lista", "Lista de aplicativos")]
MODOS = [("auto", "Automática"),
         ("xephyr", "Xephyr"),
         ("xwayland", "Xwayland"),
         ("integrado", "Janelas soltas")]
VIDEOS = [("cpu", "Processador"),
          ("gpu", "Placa de vídeo")]
OPCOES = {"acao": ACOES, "modo": MODOS, "video": VIDEOS}


def ler_json(caminho):
    """Conteúdo do arquivo, ou um dicionário vazio se ele faltar ou estiver corrompido."""
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def gravar_json(caminho, dados):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    novo = caminho.with_name(caminho.name + ".novo")
    novo.write_text(json.dumps(dados, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(novo, caminho)


def ler_config():
    salvo = ler_json(CONFIG)
    if salvo.get("acao") in ("ambos", "retomar"):  # opções das versões 1.x
        salvo["acao"] = "lista"
    if "lembrar_senha" not in salvo and SENHA_ANTIGA.exists():
        salvo["lembrar_senha"] = True
    cfg = dict(PADRAO)
    for chave, padrao in PADRAO.items():
        valor = salvo.get(chave)
        if type(valor) is not type(padrao):
            continue
        if chave in OPCOES and valor not in dict(OPCOES[chave]):
            continue
        cfg[chave] = valor
    return cfg


def salvar_config(cfg):
    """Grava só as opções conhecidas. A senha nunca passa por aqui."""
    gravar_json(CONFIG, {k: cfg[k] for k in PADRAO})


def nome_exibido(cfg):
    """Nome escolhido pela pessoa para o menu e as janelas, ou o do programa."""
    return " ".join(cfg["nome"].split())[:40] or NOME


def limpar_host(texto):
    """Aceita o endereço colado do navegador e devolve só o nome do servidor."""
    texto = re.sub(r"^[a-z]+://", "", texto.strip(), flags=re.I)
    return re.split(r"[/:?#\s]", texto, maxsplit=1)[0].lower()


def validar_conexao(host, usuario):
    """Mensagem do que está errado, ou texto vazio."""
    if not host or not usuario:
        return "Informe o servidor e o usuário."
    if not re.fullmatch(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?", host):
        return "Servidor inválido."
    if usuario.startswith("-"):  # seria lido como opção pelo AppController
        return "Usuário inválido."
    return ""


def validar_resolucao(texto):
    m = re.fullmatch(r"(\d{3,5})x(\d{3,5})", texto)
    if not m or int(m[1]) < 640 or int(m[2]) < 480:
        return "Tamanho inválido (mínimo 640x480)."
    return ""
