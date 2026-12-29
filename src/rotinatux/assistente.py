"""Assistente que verifica o sistema, instala o que falta e cria os atalhos."""
import shlex
import shutil
from pathlib import Path

from PyQt6.QtCore import QProcess, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QFontDatabase
from PyQt6.QtWidgets import (
    QCheckBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWizard,
    QWizardPage)

from . import NOME, Erro, sistema
from .config import CASA, ler_config, limpar_host, salvar_config, validar_conexao
from .instalacao import instalado, instalar


def texto(conteudo):
    rotulo = QLabel(conteudo)
    rotulo.setWordWrap(True)
    rotulo.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return rotulo


class Terminal(QPlainTextEdit):
    """Executa um comando como administrador e mostra a saída."""

    def __init__(self, ao_mudar):
        super().__init__(readOnly=True)
        self.ao_mudar = ao_mudar
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.processo = None
        self.hide()

    def ocupado(self):
        return self.processo is not None

    def executar(self, cmd):
        self.show()
        if not shutil.which("pkexec"):
            self.appendPlainText(f"Execute no terminal:\nsudo {shlex.join(cmd)}")
            return
        self.appendPlainText(f"$ {shlex.join(cmd)}")
        self.processo = QProcess(self)
        self.processo.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.processo.readyReadStandardOutput.connect(self.ler)
        self.processo.finished.connect(self.terminou)
        self.processo.errorOccurred.connect(self.falhou)
        self.processo.start("pkexec", cmd)
        self.ao_mudar()

    def ler(self):
        saida = bytes(self.processo.readAllStandardOutput()).decode("utf-8", "replace")
        for linha in saida.replace("\r", "\n").splitlines():
            if linha.strip():
                self.appendPlainText(linha.rstrip())

    def falhou(self, erro):
        if erro == QProcess.ProcessError.FailedToStart and self.processo:
            self.appendPlainText("Não foi possível iniciar o pkexec.")
            self.processo = None
            self.ao_mudar()

    def terminou(self, codigo, _):
        self.ler()
        self.processo = None
        self.appendPlainText({0: "Concluído.", 126: "Autorização cancelada.",
                              127: "Autorização negada."}.get(
                                  codigo, f"Terminou com erro (código {codigo})."))
        self.ao_mudar()


class PaginaConexao(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Conexão")
        self.cfg = ler_config()
        self.host, self.usuario = QLineEdit(self.cfg["host"]), QLineEdit(self.cfg["usuario"])
        self.host.setPlaceholderText("empresa.winthor.cloudtotvs.com.br")
        self.aviso = texto("")
        f = QFormLayout(self)
        f.addRow("Servidor:", self.host)
        f.addRow("Usuário:", self.usuario)
        f.addRow(self.aviso)
        for campo in (self.host, self.usuario):
            campo.textChanged.connect(self.completeChanged)

    def servidor(self):
        host = limpar_host(self.host.text())
        return "" if validar_conexao(host, "x") else host

    def isComplete(self):
        """Os campos podem ficar vazios: a janela principal pede depois."""
        host, usuario = limpar_host(self.host.text()), self.usuario.text().strip()
        erro = validar_conexao(host or "x", usuario or "x")
        self.aviso.setText(erro)
        return not erro

    def salvar(self):
        host, usuario = limpar_host(self.host.text()), self.usuario.text().strip()
        if (host, usuario) != (self.cfg["host"], self.cfg["usuario"]):
            self.cfg.update(host=host, usuario=usuario)
            salvar_config(self.cfg)


class PaginaComponentes(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Componentes")
        self.lista = QTreeWidget()
        self.lista.setHeaderLabels(["Componente", "Situação"])
        self.lista.setRootIsDecorated(False)
        self.lista.setSelectionMode(QTreeWidget.SelectionMode.NoSelection)
        self.lista.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.aviso = texto("")
        self.terminal = Terminal(self.verificar)
        self.b_instalar = QPushButton("Instalar")
        self.b_instalar.setAutoDefault(False)
        self.b_instalar.clicked.connect(self.instalar)
        linha = QHBoxLayout()
        linha.addWidget(self.aviso, 1)
        linha.addWidget(self.b_instalar)
        tudo = QVBoxLayout(self)
        tudo.addWidget(self.lista)
        tudo.addLayout(linha)
        tudo.addWidget(self.terminal)

    def initializePage(self):
        self.verificar()

    def faltando(self):
        return [c for c in sistema.COMPONENTES if not c.presente()]

    def verificar(self):
        faltam, ger, ocupado = self.faltando(), sistema.gerenciador(), self.terminal.ocupado()
        self.lista.clear()
        for c in sistema.COMPONENTES:
            situacao = ("Instalado" if c not in faltam else
                        "Ausente" if c.obrigatorio else "Ausente (opcional)")
            item = QTreeWidgetItem([c.nome, situacao])
            item.setToolTip(0, c.motivo)
            self.lista.addTopLevelItem(item)
        self.lista.resizeColumnToContents(0)
        self.b_instalar.setVisible(bool(faltam and ger))
        self.b_instalar.setEnabled(not ocupado)
        self.aviso.setText("Instalando…" if ocupado else
                           "Instale os itens ausentes pelo gerenciador de pacotes."
                           if faltam and not ger else "")
        self.completeChanged.emit()

    def instalar(self):
        self.terminal.executar(sistema.comando_instalar(self.faltando(), sistema.gerenciador()))

    def isComplete(self):
        return not self.terminal.ocupado() and not any(c.obrigatorio for c in self.faltando())


class PaginaCliente(QWizardPage):
    def __init__(self, conexao):
        super().__init__()
        self.conexao = conexao
        self.setTitle("GO-Global AppController")
        self.situacao = texto("")
        self.b_servidor = QPushButton("Baixar do servidor")
        self.b_repositorio = QPushButton("Baixar da GraphOn")
        self.b_arquivo = QPushButton("Instalar arquivo…")
        self.b_servidor.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(
            sistema.endereco_cliente(self.conexao.servidor(), self.formato))))
        self.b_repositorio.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(sistema.REPOSITORIO_GRAPHON)))
        self.b_arquivo.clicked.connect(self.instalar)
        self.depois = QCheckBox("Instalar depois")
        self.depois.toggled.connect(self.completeChanged)
        self.terminal = Terminal(self.verificar)
        linha = QHBoxLayout()
        for b in (self.b_servidor, self.b_repositorio, self.b_arquivo):
            b.setAutoDefault(False)
            linha.addWidget(b)
        linha.addStretch()
        tudo = QVBoxLayout(self)
        tudo.addWidget(self.situacao)
        tudo.addLayout(linha)
        tudo.addWidget(self.terminal, 1)
        tudo.addWidget(self.depois)
        tudo.addStretch()

    def initializePage(self):
        self.ger = sistema.gerenciador()
        self.formato = sistema.formato_cliente(self.ger)
        self.verificar()

    def verificar(self):
        tem, ocupado = sistema.tem_appcontroller(), self.terminal.ocupado()
        # Servidores 6.4 em diante podem não oferecer mais o .rpm.
        self.b_servidor.setVisible(self.formato == "deb")
        self.b_servidor.setEnabled(bool(self.conexao.servidor()))
        self.b_arquivo.setVisible(self.formato is not None)
        self.b_arquivo.setEnabled(not ocupado)
        self.depois.setVisible(not tem)
        if ocupado:
            aviso = "Instalando…"
        elif tem:
            aviso = f"Instalado {sistema.versao_appcontroller()}".strip()
        elif self.formato:
            aviso = f"Baixe o arquivo AppController.{self.formato} e instale."
        else:
            aviso = "Não há pacote para esta distribuição."
        self.situacao.setText(aviso)
        self.completeChanged.emit()

    def instalar(self):
        achado = sistema.procurar_cliente(self.formato)
        arquivo, _ = QFileDialog.getOpenFileName(
            self, "Instalar arquivo", str(achado or CASA), f"Pacote (*.{self.formato})")
        if not arquivo:
            return
        r = QMessageBox.question(
            self, "Instalar arquivo", f"Instalar {Path(arquivo).name} como administrador?\n"
            "Use somente arquivos da GraphOn ou do servidor da empresa.")
        if r == QMessageBox.StandardButton.Yes:
            self.terminal.executar(sistema.comando_instalar_cliente(arquivo, self.ger))

    def isComplete(self):
        return not self.terminal.ocupado() and (
            sistema.tem_appcontroller() or self.depois.isChecked())


class PaginaInstalar(QWizardPage):
    def __init__(self, conexao):
        super().__init__()
        self.conexao = conexao
        acao = "Atualizar" if instalado() else "Instalar"
        self.setTitle(acao)
        self.setCommitPage(True)
        self.setButtonText(QWizard.WizardButton.CommitButton, acao)
        self.links = QCheckBox("Abrir links appcontroller:// com este programa")
        tudo = QVBoxLayout(self)
        tudo.addWidget(self.links)
        tudo.addStretch()

    def validatePage(self):
        try:
            self.conexao.salvar()
            instalar(self.links.isChecked())
        except (Erro, OSError) as e:
            QMessageBox.critical(self, NOME, f"Não foi possível instalar.\n\n{e}")
            return False
        return True


class PaginaFim(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Concluído")
        self.setFinalPage(True)
        self.abrir = QCheckBox("Abrir agora")
        self.abrir.setChecked(True)
        tudo = QVBoxLayout(self)
        tudo.addWidget(self.abrir)
        tudo.addStretch()


class Assistente(QWizard):
    def __init__(self, pai=None, so_verificar=False):
        super().__init__(pai)
        self.setWindowTitle(NOME)
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.setOption(QWizard.WizardOption.NoBackButtonOnStartPage)
        for botao, nome in ((QWizard.WizardButton.BackButton, "Voltar"),
                            (QWizard.WizardButton.NextButton, "Avançar"),
                            (QWizard.WizardButton.CancelButton, "Cancelar"),
                            (QWizard.WizardButton.FinishButton, "Concluir")):
            self.setButtonText(botao, nome)
        self.so_verificar = so_verificar
        self.conexao = PaginaConexao()
        self.componentes = PaginaComponentes()
        self.cliente = PaginaCliente(self.conexao)
        self.fim = None
        self.paginas = [self.componentes, self.cliente]
        if not so_verificar:
            self.fim = PaginaFim()
            self.paginas = [self.conexao, *self.paginas, PaginaInstalar(self.conexao), self.fim]
        for p in self.paginas:
            self.addPage(p)
        self.resize(560, 420)

    def nextId(self):
        """Pula as etapas em que não há nada a fazer."""
        proxima = super().nextId()
        if self.so_verificar or proxima < 0:
            return proxima
        if self.paginas[proxima] is self.componentes and not self.componentes.faltando():
            proxima += 1
        if self.paginas[proxima] is self.cliente and sistema.tem_appcontroller():
            proxima += 1
        return proxima

    def reject(self):
        """Fechar no meio de uma instalação deixaria o sistema com pacotes pela metade."""
        if self.componentes.terminal.ocupado() or self.cliente.terminal.ocupado():
            QMessageBox.information(self, NOME, "Aguarde o fim da instalação.")
            return
        super().reject()

    def deve_abrir(self):
        return self.fim is not None and self.fim.abrir.isChecked()
