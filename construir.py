#!/usr/bin/env python3
"""Gera dist/rotinatux (programa) e dist/rotinatux-instalador.sh.

O resultado é sempre o mesmo para o mesmo código, então qualquer pessoa pode conferir
se o instalador publicado corresponde a este repositório.
"""
import base64
import hashlib
import io
import sys
import textwrap
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
sys.dont_write_bytecode = True

from rotinatux import VERSAO  # noqa: E402

INICIO = "import sys\nfrom rotinatux.__main__ import main\nsys.exit(main())\n"


def programa():
    """O pacote Python em um único arquivo executável."""
    arquivos = {"__main__.py": INICIO.encode()}
    for caminho in sorted((RAIZ / "src/rotinatux").glob("*.py")):
        arquivos[f"rotinatux/{caminho.name}"] = caminho.read_bytes()
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, dados in arquivos.items():
            # Data fixa: sem isso, cada geração teria um resultado diferente.
            z.writestr(zipfile.ZipInfo(nome, (2026, 1, 1, 0, 0, 0)), dados,
                       zipfile.ZIP_DEFLATED)
    return b"#!/usr/bin/env python3\n" + saida.getvalue()


def main():
    dist = RAIZ / "dist"
    dist.mkdir(exist_ok=True)
    dados = programa()
    cabecalho = (RAIZ / "instalador/cabecalho.sh").read_text(encoding="utf-8")
    cabecalho = cabecalho.replace("@VERSAO@", VERSAO).replace(
        "@SOMA@", hashlib.sha256(dados).hexdigest())
    corpo = "\n".join(textwrap.wrap(base64.b64encode(dados).decode(), 76))
    for nome, conteudo in (("rotinatux", dados),
                           ("rotinatux-instalador.sh",
                            f"{cabecalho}{corpo}\n".encode())):
        arquivo = dist / nome
        arquivo.write_bytes(conteudo)
        arquivo.chmod(0o755)
        print(f"{hashlib.sha256(conteudo).hexdigest()}  dist/{nome}")


if __name__ == "__main__":
    main()
