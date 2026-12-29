"""Linha de comando."""
import argparse
import signal
import sys

from . import ID, NOME, VERSAO, Erro


def argumentos():
    p = argparse.ArgumentParser(prog=ID, description="Cliente não oficial para acessar o WinThor no Linux.")
    p.add_argument("link", nargs="?", help="link appcontroller:// para abrir direto")
    p.add_argument("--assistente", action="store_true", help="instala ou atualiza o programa")
    p.add_argument("--desinstalar", action="store_true", help="remove o programa")
    p.add_argument("--apagar-dados", action="store_true",
                   help="com --desinstalar, apaga também as configurações")
    p.add_argument("--barra", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--atalhos", type=int, metavar="PID", help=argparse.SUPPRESS)
    p.add_argument("--restaurar-atalhos", action="store_true",
                   help="devolve o Alt+Tab ao sistema")
    p.add_argument("--version", action="version", version=f"{NOME} {VERSAO}")
    a = p.parse_args()
    if a.link and not a.link.lower().startswith("appcontroller:"):
        p.error("o link precisa começar com appcontroller:")
    return a


def desinstalar(apagar_dados):
    from . import cofre
    from .config import ler_config
    from .instalacao import desinstalar as remover
    cfg = ler_config()
    if apagar_dados and cfg["lembrar_senha"]:
        cofre.apagar(cfg["host"], cfg["usuario"])
    for alvo in remover(apagar_dados):
        print(f"Removido: {alvo}")
    if not apagar_dados:
        print("As configurações foram mantidas. Use --apagar-dados para apagá-las.")


def devolver_atalhos():
    """Conserta o Alt+Tab se a última sessão caiu antes de devolvê-lo."""
    from .atalhos import SALVOS, restaurar
    from .sessao import tela_viva
    if SALVOS.exists() and not tela_viva():
        restaurar()


def criar_aplicacao():
    from PyQt6.QtCore import QLibraryInfo, QLocale, QTranslator
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv[:1])
    app.setApplicationName(ID)
    app.setDesktopFileName(ID)
    traducao = QTranslator(app)  # botões padrão (Sim, Não, Cancelar) no idioma do sistema
    if traducao.load(QLocale(), "qtbase", "_",
                     QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(traducao)
    return app


def abrir_link(link):
    from PyQt6.QtWidgets import QMessageBox

    from .config import ler_config
    from .interface import abrir_winthor, com_senha, efetiva
    from .sessao import link_do_servidor, problemas
    try:
        cfg = ler_config()
        faltam = problemas(efetiva(cfg))
        if faltam:
            raise Erro("\n".join(faltam))
        if link_do_servidor(link, cfg["host"]):
            cfg = com_senha(cfg)
        if cfg:
            abrir_winthor(cfg, link)
        return 0
    except (Erro, OSError) as e:
        QMessageBox.critical(None, NOME, str(e))
        return 1


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    a = argumentos()
    if a.restaurar_atalhos:
        from .atalhos import restaurar
        return 0 if restaurar(espera=30) else 1
    if a.atalhos:
        from .atalhos import vigiar
        return vigiar(a.atalhos)
    if not a.barra:
        from .migracao import migrar
        migrar()
        devolver_atalhos()
    if a.desinstalar:
        desinstalar(a.apagar_dados)
        return 0
    try:
        app = criar_aplicacao()
    except ImportError:
        print("Falta o PyQt6. Execute o instalador do programa.", file=sys.stderr)
        return 1
    if a.barra:
        from .barra import Barra
        barra = Barra()
        barra.show()
        return app.exec()
    from . import icones
    from .interface import Janela
    app.setWindowIcon(icones.programa())
    if a.link:
        return abrir_link(a.link)
    if a.assistente:
        from .assistente import Assistente
        assistente = Assistente()
        if not assistente.exec() or not assistente.deve_abrir():
            return 0
    janela = Janela()
    janela.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
