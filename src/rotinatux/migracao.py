"""Aproveita as opções de quem usava o programa com o nome antigo."""
import os

from . import ID, ID_ANTIGO
from .config import BARRA, CONFIG, ESTADO, ICONES, gravar_json, ler_json


def migrar():
    """Move os arquivos do nome antigo, sem tocar nos novos que já existirem."""
    pares = [(CONFIG.with_name(f"{ID_ANTIGO}{fim}"), CONFIG.with_name(f"{ID}{fim}"))
             for fim in (".json", "-barra.json", "-icones", "-icone.png", "-icone-vm.png")]
    pares.append((ESTADO.with_name(ID_ANTIGO), ESTADO))
    movidos = False
    for antigo, novo in pares:
        if antigo.exists() and not novo.exists():
            os.replace(antigo, novo)
            movidos = True
    if movidos:
        _corrigir_icones()


def _corrigir_icones():
    """A barra guarda o caminho completo de cada ícone escolhido."""
    itens = ler_json(BARRA)
    antiga = str(ICONES.with_name(f"{ID_ANTIGO}-icones"))
    for item in itens.values():
        if isinstance(item, dict) and str(item.get("icone", "")).startswith(antiga):
            item["icone"] = str(ICONES) + item["icone"][len(antiga):]
    if itens:
        gravar_json(BARRA, itens)
