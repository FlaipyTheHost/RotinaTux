"""Abre a tela virtual e o AppController dentro dela."""
import glob
import json
import os
import re
import select
import shlex
import shutil
import struct
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from . import ID, ID_TELA, Erro
from .config import (
    ESTADO, REGISTRO, TELA_ATUAL, ler_json, nome_exibido, validar_conexao, validar_resolucao)
from .sistema import APPCTL, tem_appcontroller

VIRTUAIS = ("xephyr", "xwayland")
OPCOES_TELA = ("modo", "video", "resolucao", "cheia", "barra")

_ajuda = {}


def suporta(programa, opcao):
    """A versão instalada do programa conhece essa opção?"""
    if programa not in _ajuda:
        try:
            r = subprocess.run([programa, "-help"], capture_output=True, text=True, timeout=5)
            _ajuda[programa] = r.stdout + r.stderr
        except (OSError, subprocess.TimeoutExpired):
            _ajuda[programa] = ""
    return re.search(rf"^\s*{re.escape(opcao)}(\s|$)", _ajuda[programa], re.M) is not None


def xwayland_serve():
    return (bool(os.environ.get("WAYLAND_DISPLAY")) and shutil.which("Xwayland") is not None
            and suporta("Xwayland", "-geometry"))


def resolver_modo(modo, escalado):
    """Escolhe a tela virtual no modo automático.

    O Xephyr é mais rápido, mas é um programa X11: em sessões Wayland com escala diferente
    de 100%, o ambiente gráfico muda o tamanho dele. O Xwayland não tem esse problema.
    """
    if modo != "auto":
        return modo
    if xwayland_serve() and (escalado or not shutil.which("Xephyr")):
        return "xwayland"
    return "xephyr"


# comandos

def comando_tela(cfg):
    if cfg["modo"] == "xwayland":
        cmd = ["Xwayland"]
        if cfg["cheia"]:
            cmd.append("-fullscreen")
        else:
            cmd += ["-geometry", cfg["resolucao"]]
            if suporta("Xwayland", "-decorate"):
                cmd.append("-decorate")
        return cmd + (["-shm"] if cfg["video"] == "cpu" else [])
    cmd = ["Xephyr", "-name", ID_TELA, "-title", nome_exibido(cfg), "-no-host-grab"]
    cmd += ["-fullscreen"] if cfg["cheia"] else ["-screen", cfg["resolucao"], "-resizeable"]
    return cmd + (["-glamor"] if cfg["video"] == "gpu" else [])


def link_do_servidor(link, host):
    """O link aponta só para o servidor configurado?

    Qualquer página pode abrir um link appcontroller://. Usuário e senha só acompanham
    os que apontam para o servidor da própria pessoa.
    """
    try:
        partes = urlsplit(link)
        if (partes.hostname or "") != host:
            return False
        outros = [v for k, v in parse_qsl(partes.query, keep_blank_values=True)
                  if k.lower().lstrip("-") in ("h", "host", "hostname", "server", "address")]
    except ValueError:
        return False
    return all(limpo.split(":")[0].lower() == host for limpo in outros)


def comando_app(cfg, link=None):
    if link and not link_do_servidor(link, cfg["host"]):
        return [APPCTL, link]
    cmd = [APPCTL] + ([link] if link else [])
    cmd += ["-h", cfg["host"], "-mm", "0" if cfg["um_monitor"] else "1", "-u", cfg["usuario"]]
    if cfg.get("senha"):
        cmd += ["-p", cfg["senha"]]
    if link or cfg["acao"] == "winthor":
        cmd += ["-a", cfg["app"]]
    return cmd + ["-e"]


def variaveis_app(cfg):
    # O AppController tem erros de memória que glibc antigas tratam como fatais.
    var = {"MALLOC_CHECK_": "0", "MALLOC_PERTURB_": "0"}
    if cfg["video"] == "cpu":
        var["LIBGL_ALWAYS_SOFTWARE"] = "1"
    if cfg["modo"] in VIRTUAIS:  # sem isto, o programa poderia sair da tela virtual
        var.update(QT_QPA_PLATFORM="xcb", GDK_BACKEND="x11")
    return var


def previa(cfg, link=None):
    """Os comandos em texto, com a senha oculta."""
    if cfg.get("senha"):
        cfg = {**cfg, "senha": "********"}
    linhas = []
    if cfg["modo"] in VIRTUAIS:
        linhas += [shlex.join(comando_tela(cfg)), "openbox"]
        if cfg["barra"]:
            linhas.append(f"{ID} --barra")
    var = " ".join(f"{k}={shlex.quote(v)}" for k, v in variaveis_app(cfg).items())
    linhas.append(f"{var} {shlex.join(comando_app(cfg, link))}")
    return "\n".join(linhas)


def problemas(cfg):
    """O que impede a conexão, em frases prontas para mostrar."""
    lista = []
    if not tem_appcontroller():
        lista.append("AppController não instalado.")
    precisa = {"xephyr": ["Xephyr", "openbox"], "xwayland": ["Xwayland", "openbox"]}
    faltam = [p for p in precisa.get(cfg["modo"], []) if not shutil.which(p)]
    if faltam:
        lista.append(f"Falta instalar: {', '.join(faltam)}.")
    if cfg["modo"] == "xwayland" and "Xwayland" not in faltam and not xwayland_serve():
        lista.append("O Xwayland exige sessão Wayland e versão 23.1 ou superior.")
    if cfg["modo"] in VIRTUAIS and not cfg["cheia"]:
        lista.append(validar_resolucao(cfg["resolucao"]))
    lista.append(validar_conexao(cfg["host"], cfg["usuario"]))
    return [x for x in lista if x]


# processos

def nome_processo(pid):
    """Nome do programa, ou None se ele já terminou."""
    try:
        texto = Path(f"/proc/{pid}/stat").read_text(errors="replace")
    except OSError:
        return None
    nome, resto = texto[texto.index("(") + 1:].rsplit(")", 1)
    return None if resto.split()[0] in ("Z", "X") else nome


def appcontroller_aberto():
    alvo = Path(APPCTL).name[:15]  # o kernel guarda só 15 caracteres
    for pasta in glob.glob("/proc/[0-9]*"):
        try:
            if os.stat(pasta).st_uid == os.getuid() and nome_processo(pasta[6:]) == alvo:
                return True
        except OSError:
            pass
    return False


def tela_viva():
    """Dados da tela virtual aberta por este programa, ou None."""
    tela = ler_json(TELA_ATUAL)
    if tela.get("pid") and nome_processo(tela["pid"]) == tela.get("programa"):
        return tela
    return None


def iniciar(cmd):
    """Inicia um processo auxiliar, com a saída no registro."""
    with open(REGISTRO, "a", encoding="utf-8") as registro:
        return _iniciar(cmd, registro, dict(os.environ))


def _iniciar(cmd, registro, ambiente, **extra):
    return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=registro, stderr=registro,
                            env=ambiente, start_new_session=True, **extra)


def _esperar_numero(leitura, limite=10):
    """Número do DISPLAY que o servidor gráfico anuncia ao ficar pronto, ou None."""
    recebido, fim = b"", time.monotonic() + limite
    while not recebido.endswith(b"\n") and time.monotonic() < fim:
        if select.select([leitura], [], [], 0.2)[0]:
            pedaco = os.read(leitura, 32)
            if not pedaco:
                break
            recebido += pedaco
    texto = recebido.decode(errors="replace").strip()
    return texto if texto.isdigit() else None


def sem_alt_tab(origem, destino):
    """Copia a configuração do Openbox sem o Alt+Tab dele. Devolve False se não der."""
    try:
        ET.register_namespace("", "http://openbox.org/3.4/rc")
        arvore = ET.parse(origem)
        for pai in arvore.iter():
            for filho in list(pai):
                if filho.tag.endswith("}keybind") and set(
                        filho.get("key", "").split()) & {"A-Tab", "A-S-Tab", "S-A-Tab"}:
                    pai.remove(filho)
        arvore.write(destino, encoding="utf-8", xml_declaration=True)
        return True
    except (OSError, ET.ParseError):
        return False


def comando_openbox(cfg):
    """Com a barra, o Alt+Tab é dela, e o Openbox usa uma configuração sem ele."""
    pastas = [os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
              *(os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":"), "/etc/xdg"]
    origem = next((a for p in pastas if os.path.isfile(a := f"{p}/openbox/rc.xml")), None)
    destino = ESTADO / "openbox.xml"
    if cfg["barra"] and origem and sem_alt_tab(origem, destino):
        return ["openbox", "--config-file", str(destino)]
    return ["openbox"]


def _enderecos(elf):
    """Trechos do programa: (posição no arquivo, endereço na memória, tamanho, executável)."""
    if elf[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H", elf, 18)[0] != 62:
        return []  # só x86-64
    inicio, tamanho, total = (struct.unpack_from("<Q", elf, 32)[0],
                              *struct.unpack_from("<HH", elf, 54))
    trechos = []
    for n in range(total):
        tipo, modo, posicao, endereco, _, no_arquivo = struct.unpack_from(
            "<IIQQQQ", elf, inicio + n * tamanho)
        if tipo == 1:
            trechos.append((posicao, endereco, no_arquivo, bool(modo & 1)))
    return trechos


def com_titulo(programa, titulo):
    """O Xwayland com outro título no lugar de "Xwayland on :N", ou None se não der.

    Não há opção para mudar o título. O texto original não pode ser alterado: o compilador
    aproveita o final dele em outras partes, como a do teclado. Por isso o título novo ocupa
    uma linha da ajuda (-help), e só as instruções que usam o original passam a apontar para lá.
    """
    trechos = _enderecos(programa)
    original = programa.find(b"\0Xwayland on :%s") + 1
    ajuda = re.search(rb"\0(-geometry WxH[^\0]{40,})", programa)
    if not trechos or not original or not ajuda:
        return None

    def na_memoria(posicao):
        return next((e + posicao - p for p, e, t, _ in trechos if p <= posicao < p + t), None)

    antigo, novo = na_memoria(original), na_memoria(ajuda.start(1))
    if antigo is None or novo is None:
        return None
    saida, trocas = bytearray(programa), 0
    for posicao, endereco, tamanho, executavel in trechos:
        if not executavel:
            continue
        # lea registrador, [rip + distância]
        for m in re.finditer(rb"(?=[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d])",
                             programa[posicao:posicao + tamanho]):
            campo = posicao + m.start() + 3
            if campo + 4 > posicao + tamanho:
                continue
            seguinte = endereco + m.start() + 7
            if seguinte + struct.unpack_from("<i", programa, campo)[0] == antigo:
                struct.pack_into("<i", saida, campo, novo - seguinte)
                trocas += 1
    if not trocas:
        return None
    # O fim da linha de ajuda também pode ser aproveitado por outro texto: fica como está.
    espaco = len(ajuda[1]) - 12
    texto = titulo.encode()[:espaco - 1].decode(errors="ignore").replace("%", "").encode()
    saida[ajuda.start(1):ajuda.start(1) + len(texto) + 1] = texto + b"\0"
    return bytes(saida)


def _xwayland_com_titulo(titulo):
    """Cópia do Xwayland do sistema com o título escolhido, refeita a cada abertura."""
    destino = ESTADO / "Xwayland"
    try:
        novo = com_titulo(Path(shutil.which("Xwayland")).read_bytes(), titulo)
        if novo is None:
            return None
        parcial = destino.with_suffix(".novo")
        parcial.write_bytes(novo)
        parcial.chmod(0o700)
        parcial.replace(destino)
        # Pasta sem permissão de execução ou bloqueio da empresa: fica o do sistema.
        subprocess.run([destino, "-version"], capture_output=True, timeout=5, check=True)
        return str(destino)
    except (OSError, TypeError, subprocess.SubprocessError):
        return None


def _iniciar_tela(cmd, registro, ambiente, programa):
    """Inicia o servidor gráfico. Devolve o processo e o DISPLAY, ou None se ele não abriu."""
    leitura, escrita = os.pipe()
    try:
        proc = _iniciar(cmd + ["-displayfd", str(escrita)], registro, ambiente,
                        pass_fds=(escrita,), executable=programa)
    finally:
        os.close(escrita)
    try:
        return proc, _esperar_numero(leitura)
    finally:
        os.close(leitura)


def _abrir_tela(cfg, registro):
    cmd, ambiente = comando_tela(cfg), dict(os.environ)
    titulo = cmd[0] == "Xwayland" and _xwayland_com_titulo(nome_exibido(cfg))
    # Se a cópia com título falhar, abre a do sistema.
    for programa in ([titulo] if titulo else []) + [None]:
        proc, numero = _iniciar_tela(cmd, registro, ambiente, programa)
        if numero is not None:
            break
        proc.terminate()
    if numero is None:
        raise Erro("Não foi possível abrir a tela. Veja o registro em Configurações > Avançado.")
    ambiente["DISPLAY"] = f":{numero}"
    _iniciar(comando_openbox(cfg), registro, ambiente)
    time.sleep(0.7)
    if cfg["barra"]:
        for nome in ("WAYLAND_DISPLAY", "QT_SCALE_FACTOR", "QT_SCREEN_SCALE_FACTORS",
                     "QT_QPA_PLATFORMTHEME"):
            ambiente.pop(nome, None)
        ambiente.update(QT_QPA_PLATFORM="xcb", QT_ENABLE_HIGHDPI_SCALING="0")
        _iniciar([sys.executable, os.path.abspath(sys.argv[0]), "--barra"], registro, ambiente)
    tela = {"pid": proc.pid, "programa": cmd[0], "display": f":{numero}",
            "opcoes": {k: cfg[k] for k in OPCOES_TELA}}
    TELA_ATUAL.write_text(json.dumps(tela))
    return tela


def lancar(cfg, link=None, ao_abrir_tela=None):
    """Abre a tela virtual, se preciso, e o AppController. Devolve o processo dele."""
    faltam = problemas(cfg)
    if faltam:
        raise Erro("\n".join(faltam))
    ESTADO.mkdir(parents=True, exist_ok=True)
    virtual = cfg["modo"] in VIRTUAIS
    tela = tela_viva() if virtual else None
    if tela and not link and tela.get("opcoes") != {k: cfg[k] for k in OPCOES_TELA}:
        raise Erro("Encerre a sessão atual para aplicar as opções de tela.")
    with open(REGISTRO, "a" if tela else "w", encoding="utf-8") as registro:
        registro.write(time.strftime("== %d/%m/%Y %H:%M:%S ==\n") + previa(cfg, link) + "\n\n")
        registro.flush()
        ambiente = {**os.environ, **variaveis_app(cfg)}
        if virtual:
            if not tela:
                tela = _abrir_tela(cfg, registro)
                if ao_abrir_tela:
                    ao_abrir_tela(cfg, tela)
            ambiente["DISPLAY"] = tela["display"]
        return _iniciar(comando_app(cfg, link), registro, ambiente)
