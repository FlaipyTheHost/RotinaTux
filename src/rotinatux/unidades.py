"""Pastas do Linux que o WinThor enxerga como unidades de disco."""
import os
import re
import shutil

from .config import CASA

UNIDADES = CASA / ".gg-client" / "fileclient"  # lido pelo AppController ao conectar
TIPOS_UNIDADE = [("hd", "Disco"), ("network", "Rede"), ("cdrom", "CD-ROM"),
                 ("floppy", "Disquete")]
ROTULO_MAX = 11  # limite do GO-Global
CABECALHO_UNIDADES = """; GO-Global XP Linux Client Drive Configuration
;
; Each section has the following format:
; [Drive X]    (X can be any DOS type drive letter)
; Path=xxx     (Unix path for drive root)
; Type=xxx     (Supported types are 'floppy', 'hd', 'cdrom', and 'network')
; Label=xxx    (drive label, at most 11 characters)
;
"""


def ler_unidades():
    """Devolve (texto antes das unidades, unidades). Linhas desconhecidas são mantidas."""
    try:
        linhas = UNIDADES.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return CABECALHO_UNIDADES, []
    antes, unidades, atual = [], [], None
    for linha in linhas:
        m = re.fullmatch(r"\s*\[Drive ([A-Za-z])\]\s*", linha, re.I)
        if m:
            atual = {"letra": m[1].upper(), "pasta": "", "rotulo": "", "tipo": "hd", "extra": []}
            unidades.append(atual)
            continue
        if atual is None:
            antes.append(linha)
            continue
        chave, igual, valor = linha.partition("=")
        campo = {"path": "pasta", "label": "rotulo", "type": "tipo"}.get(chave.strip().lower())
        if igual and campo:
            valor = valor.strip()
            atual[campo] = valor.lower() if campo == "tipo" else valor
        elif linha.strip():
            atual["extra"].append(linha)
    return "".join(x + "\n" for x in antes), unidades


def gravar_unidades(antes, unidades):
    partes = [antes]
    for u in sorted(unidades, key=lambda u: u["letra"]):
        partes.append(f"[Drive {u['letra']}]\nPath={u['pasta']}\nLabel={u['rotulo']}\n"
                      f"Type={u['tipo']}\n" + "".join(x + "\n" for x in u["extra"]))
    alvo = UNIDADES.resolve()
    alvo.parent.mkdir(parents=True, exist_ok=True)
    novo = alvo.with_name(alvo.name + ".novo")
    novo.write_text("".join(partes), encoding="utf-8")
    if alvo.exists():
        shutil.copy2(alvo, alvo.with_name(alvo.name + ".bak"))
        shutil.copymode(alvo, novo)
    os.replace(novo, alvo)
