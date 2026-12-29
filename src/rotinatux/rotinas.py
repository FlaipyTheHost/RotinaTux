"""Reconhece as rotinas pelo título e decide a ordem do Alt+Tab."""
import re

PRINCIPAL, VM = "principal", "vm"
FIXOS = (PRINCIPAL, VM)  # ficam sempre no começo da barra, nesta ordem
NOMES_FIXOS = {PRINCIPAL: "Menu do WinThor", VM: "Menu da VM"}


def chave_item(nome):
    """Identifica o item entre uma conexão e outra: a rotina pelo número, o resto pelo nome."""
    if re.match(r"winthor\s*-\s*sistema de gest", nome, re.I):
        return PRINCIPAL
    if re.match(r"totvs cloud\s*-\s*linha winthor", nome, re.I):
        return VM
    m = re.match(r"(\d{2,5})\s*-", nome)
    return m[1] if m else nome


def candidatas(janelas, donas):
    """Rotinas da troca, na ordem recebida, e a posição da que vem depois da atual.

    janelas: (id, título, minimizada), da mais recente para a mais antiga.
    donas: id de um diálogo -> id da janela que o abriu.
    """
    titulos = {j: t for j, t, _ in janelas}

    def rotina(j):
        for _ in range(5):  # um diálogo pode abrir outro
            dona = donas.get(j)
            if (dona not in titulos or chave_item(titulos[dona]) in FIXOS
                    or re.fullmatch(r"\d+", chave_item(titulos[j]))):
                break
            j = dona
        return j

    ordem = [x for x in janelas if not x[2]] + [x for x in janelas if x[2]]
    lista = list(dict.fromkeys(
        rotina(j) for j, t, _ in ordem if chave_item(t) not in FIXOS))
    na_atual = bool(ordem) and not ordem[0][2] and lista[:1] == [rotina(ordem[0][0])]
    return lista, int(na_atual and len(lista) > 1)
