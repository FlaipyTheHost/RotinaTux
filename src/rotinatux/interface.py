"""Janela principal e configurações."""
import os
import signal
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QDesktopServices, QFont, QFontDatabase, QGuiApplication, QPalette
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QTableWidget,
    QTableWidgetItem, QTabWidget, QToolButton, QToolTip, QVBoxLayout, QWidget)

from . import NOME, PROJETO, VERSAO, Erro, atalhos, cofre, icones, janela_virtual
from .config import (
    ACOES, CASA, MODOS, PADRAO, REGISTRO, VIDEOS, ler_config, limpar_host, nome_exibido,
    salvar_config, validar_conexao, validar_resolucao)
from .instalacao import gravar_atalhos, instalado
from .sessao import (
    VIRTUAIS, appcontroller_aberto, iniciar, lancar, previa, problemas, resolver_modo, tela_viva)
from .unidades import ROTULO_MAX, TIPOS_UNIDADE, UNIDADES, gravar_unidades, ler_unidades


def combo(opcoes):
    c = QComboBox()
    for valor, texto in opcoes:
        c.addItem(texto, valor)
    return c


def discreto(rotulo):
    rotulo.setForegroundRole(QPalette.ColorRole.PlaceholderText)
    return rotulo


def efetiva(cfg):
    """As opções com o modo automático já resolvido para as telas deste computador."""
    escalado = any(t.devicePixelRatio() != 1 for t in QGuiApplication.screens())
    return {**cfg, "modo": resolver_modo(cfg["modo"], escalado)}


def com_espera(funcao, *args):
    """Executa algo demorado mostrando o cursor de espera."""
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        return funcao(*args)
    finally:
        QApplication.restoreOverrideCursor()


def abrir_winthor(cfg, link=None):
    def ao_abrir_tela(c, tela):
        janela_virtual.ajustar(c, tela, icones.programa(c["icone_goglobal"]))
        if c["alt_tab"] and atalhos.disponivel():
            iniciar(atalhos.argumento(tela["pid"]))
    return com_espera(lancar, efetiva(cfg), link, ao_abrir_tela)


class Ajuda(QToolButton):
    """Um ? com a explicação ao passar o mouse ou clicar."""

    def __init__(self, conteudo):
        super().__init__()
        self.setText("?")
        self.setAutoRaise(True)
        self.setToolTip(conteudo)
        self.setAccessibleName("Ajuda")
        self.clicked.connect(lambda: QToolTip.showText(
            self.mapToGlobal(self.rect().bottomLeft()), conteudo, self))


class CampoSenha(QWidget):
    def __init__(self):
        super().__init__()
        self.campo = QLineEdit()
        self.campo.setEchoMode(QLineEdit.EchoMode.Password)
        self.ver = QPushButton("Mostrar")
        self.ver.setCheckable(True)
        self.ver.setAutoDefault(False)
        self.ver.toggled.connect(self.mostrar)
        self.ver.setEnabled(False)
        self.campo.textChanged.connect(lambda t: self.ver.setEnabled(bool(t)))
        linha = QHBoxLayout(self)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.addWidget(self.campo)
        linha.addWidget(self.ver)
        self.setFocusProxy(self.campo)

    def mostrar(self, ver):
        self.campo.setEchoMode(QLineEdit.EchoMode.Normal if ver else QLineEdit.EchoMode.Password)
        self.ver.setText("Ocultar" if ver else "Mostrar")


class PedirSenha(QDialog):
    def __init__(self, cfg, pai=None):
        super().__init__(pai)
        self.setWindowTitle("Senha")
        self.senha = CampoSenha()
        self.lembrar = QCheckBox("Salvar senha")
        self.lembrar.setVisible(cofre.disponivel())
        botoes = QDialogButtonBox()
        ok = botoes.addButton("Conectar", QDialogButtonBox.ButtonRole.AcceptRole)
        botoes.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        ok.setDefault(True)
        ok.setEnabled(False)
        self.senha.campo.textChanged.connect(lambda t: ok.setEnabled(bool(t)))
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        rotulo = QLabel(f"Senha de {cfg['usuario']}:")
        rotulo.setTextFormat(Qt.TextFormat.PlainText)
        tudo = QVBoxLayout(self)
        tudo.setContentsMargins(16, 16, 16, 16)
        tudo.addWidget(rotulo)
        tudo.addWidget(self.senha)
        tudo.addWidget(self.lembrar)
        tudo.addSpacing(6)
        tudo.addWidget(botoes)
        self.setMinimumWidth(400)


def com_senha(cfg, pai=None):
    """Junta a senha às opções: do cofre ou, sem ela, pedindo. None se a pessoa cancelar."""
    if cfg["lembrar_senha"]:
        senha = com_espera(cofre.ler, cfg["host"], cfg["usuario"])
        if senha:
            return {**cfg, "senha": senha}
    d = PedirSenha(cfg, pai)
    if d.exec() != QDialog.DialogCode.Accepted:
        return None
    senha = d.senha.campo.text()
    if d.lembrar.isChecked():
        if com_espera(cofre.guardar, cfg["host"], cfg["usuario"], senha):
            cfg["lembrar_senha"] = True
            salvar_config(cfg)
        else:
            QMessageBox.warning(pai, NOME, "Não foi possível salvar a senha.")
    return {**cfg, "senha": senha}


class EditarUnidade(QDialog):
    def __init__(self, unidade, em_uso, pai=None):
        super().__init__(pai)
        self.setWindowTitle("Unidade")
        self.unidade = unidade
        self.letra = QComboBox()
        self.letra.addItems([x for x in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if x not in em_uso])
        self.letra.setCurrentText(unidade["letra"])
        self.pasta = QLineEdit(unidade["pasta"])
        escolher = QPushButton("Escolher…")
        escolher.setAutoDefault(False)
        escolher.clicked.connect(self.escolher)
        self.rotulo = QLineEdit(unidade["rotulo"])
        self.rotulo.setMaxLength(ROTULO_MAX)
        self.tipo = combo(TIPOS_UNIDADE)
        if self.tipo.findData(unidade["tipo"]) < 0:
            self.tipo.addItem(unidade["tipo"], unidade["tipo"])
        self.tipo.setCurrentIndex(self.tipo.findData(unidade["tipo"]))
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        botoes = QDialogButtonBox()
        self.ok = botoes.addButton("OK", QDialogButtonBox.ButtonRole.AcceptRole)
        botoes.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        linha = QHBoxLayout()
        linha.addWidget(self.pasta)
        linha.addWidget(escolher)
        f = QFormLayout(self)
        f.setContentsMargins(16, 16, 16, 16)
        f.addRow("Letra:", self.letra)
        f.addRow("Pasta:", linha)
        f.addRow("Nome:", self.rotulo)
        f.addRow("Tipo:", self.tipo)
        f.addRow(self.aviso)
        f.addRow(botoes)
        self.pasta.textChanged.connect(self.conferir)
        self.setMinimumWidth(460)
        self.conferir()

    def escolher(self):
        pasta = QFileDialog.getExistingDirectory(
            self, "Escolher pasta", self.pasta.text() or str(CASA))
        if pasta:
            if not self.rotulo.text().strip():
                self.rotulo.setText(Path(pasta).name[:ROTULO_MAX])
            self.pasta.setText(pasta)

    def caminho(self):
        return os.path.expanduser(self.pasta.text().strip())

    def conferir(self, *_):
        pasta = self.caminho()
        self.ok.setEnabled(os.path.isabs(pasta) and os.path.isdir(pasta))
        texto = ""
        if pasta and not os.path.isdir(pasta):
            texto = "Essa pasta não existe."
        elif pasta and Path(pasta).resolve() in (CASA.resolve(), *CASA.resolve().parents):
            texto = "Todos os seus arquivos pessoais ficarão acessíveis ao servidor."
        self.aviso.setText(texto)

    def resultado(self):
        pasta = os.path.normpath(self.caminho())
        return {**self.unidade, "letra": self.letra.currentText(), "pasta": pasta,
                "rotulo": self.rotulo.text().strip() or Path(pasta).name[:ROTULO_MAX],
                "tipo": self.tipo.currentData()}


class AbaUnidades(QWidget):
    def __init__(self):
        super().__init__()
        self.erro = ""
        try:
            self.antes, self.unidades = ler_unidades()
        except (OSError, UnicodeError) as e:
            self.antes, self.unidades = "", []
            self.erro = f"Não foi possível ler {UNIDADES}: {e}"
        self.original = [dict(u) for u in self.unidades]

        self.tabela = QTableWidget(0, 4)
        self.tabela.setHorizontalHeaderLabels(["Unidade", "Nome", "Pasta", "Tipo"])
        self.tabela.verticalHeader().hide()
        self.tabela.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabela.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabela.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabela.setShowGrid(False)
        cab = self.tabela.horizontalHeader()
        cab.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        cab.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        cab.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.b_novo, self.b_editar, self.b_remover = (
            QPushButton(t) for t in ("Adicionar…", "Editar…", "Remover"))
        linha = QHBoxLayout()
        for b, acao in ((self.b_novo, self.adicionar), (self.b_editar, self.editar),
                        (self.b_remover, self.remover)):
            b.setAutoDefault(False)
            b.clicked.connect(acao)
            linha.addWidget(b)
        linha.addStretch()
        tudo = QVBoxLayout(self)
        tudo.setContentsMargins(16, 16, 16, 16)
        tudo.addWidget(self.tabela)
        if self.erro:
            aviso = QLabel(self.erro)
            aviso.setWordWrap(True)
            tudo.addWidget(aviso)
        tudo.addLayout(linha)
        self.tabela.itemSelectionChanged.connect(self.botoes)
        self.tabela.itemDoubleClicked.connect(self.editar)
        self.listar()

    def listar(self, letra=None):
        self.unidades.sort(key=lambda u: u["letra"])
        self.tabela.setRowCount(len(self.unidades))
        for n, u in enumerate(self.unidades):
            existe = os.path.isdir(u["pasta"])
            for c, texto in enumerate((
                    f"{u['letra']}:", u["rotulo"],
                    u["pasta"] if existe else f"{u['pasta']} (não encontrada)",
                    dict(TIPOS_UNIDADE).get(u["tipo"], u["tipo"]))):
                item = QTableWidgetItem(texto)
                item.setToolTip(u["pasta"])
                self.tabela.setItem(n, c, item)
            if u["letra"] == letra:
                self.tabela.selectRow(n)
        self.botoes()

    def linha(self):
        linhas = self.tabela.selectionModel().selectedRows()
        return linhas[0].row() if linhas else -1

    def botoes(self):
        self.b_novo.setEnabled(not self.erro and len(self.unidades) < 26)
        for b in (self.b_editar, self.b_remover):
            b.setEnabled(self.linha() >= 0)

    def adicionar(self):
        em_uso = {u["letra"] for u in self.unidades}
        livre = next(x for x in "CDEFGHIJKLMNOPQRSTUVWXYZAB" if x not in em_uso)
        d = EditarUnidade({"letra": livre, "pasta": "", "rotulo": "", "tipo": "hd",
                           "extra": []}, em_uso, self)
        if d.exec() == QDialog.DialogCode.Accepted:
            nova = d.resultado()
            self.unidades.append(nova)
            self.listar(nova["letra"])

    def editar(self, *_):
        n = self.linha()
        if n < 0:
            return
        em_uso = {u["letra"] for k, u in enumerate(self.unidades) if k != n}
        d = EditarUnidade(self.unidades[n], em_uso, self)
        if d.exec() == QDialog.DialogCode.Accepted:
            self.unidades[n] = d.resultado()
            self.listar(self.unidades[n]["letra"])

    def remover(self):
        if self.linha() >= 0:
            del self.unidades[self.linha()]
            self.listar()

    def gravar(self):
        """Só toca no arquivo se algo mudou."""
        if not self.erro and self.unidades != self.original:
            gravar_unidades(self.antes, self.unidades)


class Configuracoes(QDialog):
    def __init__(self, cfg, pai=None):
        super().__init__(pai)
        self.setWindowTitle("Configurações")
        self.carregando = False

        self.host, self.usuario, self.app = QLineEdit(), QLineEdit(), QLineEdit()
        self.host.setPlaceholderText("empresa.winthor.cloudtotvs.com.br")
        self.lembrar = QCheckBox("Salvar senha")
        self.lembrar.setEnabled(cofre.disponivel())
        if not cofre.disponivel():
            self.lembrar.setToolTip("Falta o secret-tool, da libsecret.")
        self.senha = CampoSenha()
        self.fechar_apos = QCheckBox("Fechar ao conectar")

        self.modo = combo(MODOS)
        self.resolucao = QComboBox()
        self.resolucao.setEditable(True)
        tamanhos = ["1280x720", "1366x768", "1440x900", "1600x900", "1920x1080", "2560x1440"]
        livre = QGuiApplication.primaryScreen().availableGeometry()
        monitor = f"{livre.width()}x{livre.height()}"
        self.resolucao.addItems(tamanhos if monitor in tamanhos else [*tamanhos, monitor])
        self.maximizada = QCheckBox("Iniciar maximizado")
        self.cheia = QCheckBox("Tela cheia")
        self.barra = QCheckBox("Barra de tarefas")
        self.um_monitor = QCheckBox("Somente monitor principal")
        self.alt_tab = QCheckBox("Alt+Tab entre as rotinas")
        self.no_kde = atalhos.disponivel()
        self.nome = QLineEdit()
        self.nome.setPlaceholderText(NOME)
        self.nome.setMaxLength(40)
        self.icone_goglobal = QCheckBox("Usar ícone do GO-Global")

        self.video = combo(VIDEOS)
        self.comandos = QPlainTextEdit(readOnly=True)
        self.comandos.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))

        self.unidades = AbaUnidades()
        self.abas = QTabWidget()
        for aba, nome in ((self.aba_conexao(), "Conexão"), (self.aba_tela(), "Tela"),
                          (self.unidades, "Unidades"), (self.aba_avancado(), "Avançado"),
                          (self.aba_sobre(), "Sobre")):
            self.abas.addTab(aba, nome)

        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        b = QDialogButtonBox.StandardButton
        botoes = QDialogButtonBox(b.RestoreDefaults | b.Save | b.Cancel)
        for botao, texto in ((b.RestoreDefaults, "Restaurar padrões"), (b.Save, "Salvar"),
                             (b.Cancel, "Cancelar")):
            botoes.button(botao).setText(texto)
        self.salvar = botoes.button(b.Save)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        botoes.button(b.RestoreDefaults).clicked.connect(self.restaurar)
        tudo = QVBoxLayout(self)
        tudo.addWidget(self.abas)
        tudo.addWidget(self.aviso)
        tudo.addWidget(botoes)

        self.combos = {"modo": self.modo, "video": self.video}
        self.caixas = {"maximizada": self.maximizada, "cheia": self.cheia, "barra": self.barra,
                       "um_monitor": self.um_monitor, "alt_tab": self.alt_tab,
                       "fechar_apos": self.fechar_apos, "lembrar_senha": self.lembrar,
                       "icone_goglobal": self.icone_goglobal}
        self.campos = {"usuario": self.usuario, "app": self.app, "nome": self.nome}
        self.base = cfg
        self.mostrar(cfg)
        for c in self.combos.values():
            c.currentIndexChanged.connect(self.mudou)
        for c in self.caixas.values():
            c.toggled.connect(self.mudou)
        for c in (*self.campos.values(), self.host, self.senha.campo):
            c.textChanged.connect(self.mudou)
        self.resolucao.currentTextChanged.connect(self.mudou)
        self.mudou()
        self.resize(540, 420)

    @staticmethod
    def formulario(aba):
        f = QFormLayout(aba)
        f.setContentsMargins(16, 16, 16, 16)
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return f

    def aba_conexao(self):
        aba = QWidget()
        f = self.formulario(aba)
        f.addRow("Servidor:", self.host)
        f.addRow("Usuário:", self.usuario)
        f.addRow("Aplicativo:", self.app)
        f.addRow("", self.lembrar)
        f.addRow("Senha:", self.senha)
        f.addRow("", self.fechar_apos)
        return aba

    def aba_tela(self):
        aba = QWidget()
        f = self.formulario(aba)
        f.addRow("Exibição:", self.modo)
        f.addRow("Tamanho:", self.resolucao)
        for c in (self.maximizada, self.cheia, self.barra, self.um_monitor):
            f.addRow("", c)
        linha = QHBoxLayout()
        linha.addWidget(self.alt_tab)
        linha.addWidget(Ajuda(
            "<p>Com a janela do WinThor em foco, Alt+Tab troca de rotina.<br>"
            "Super+Tab troca entre as janelas do sistema.<br>"
            "Disponível no KDE Plasma.</p>"))
        linha.addStretch()
        f.addRow("", linha)
        f.addRow("Nome no menu:", self.nome)
        f.addRow("", self.icone_goglobal)
        return aba

    def aba_avancado(self):
        aba = QWidget()
        f = self.formulario(aba)
        f.addRow("Renderização:", self.video)
        f.addRow(QLabel("Comando:"))
        f.addRow(self.comandos)
        b_copiar, b_log = QPushButton("Copiar"), QPushButton("Registro")
        b_verificar = QPushButton("Componentes…")
        b_copiar.clicked.connect(
            lambda: QGuiApplication.clipboard().setText(self.comandos.toPlainText()))
        b_log.setEnabled(REGISTRO.exists())
        b_log.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(REGISTRO))))
        b_verificar.clicked.connect(self.verificar)
        linha = QHBoxLayout()
        for b in (b_copiar, b_log, b_verificar):
            b.setAutoDefault(False)
            linha.addWidget(b)
        linha.addStretch()
        f.addRow(linha)
        return aba

    @staticmethod
    def aba_sobre():
        aba = QWidget()
        figura = QLabel()
        figura.setPixmap(icones.programa().pixmap(48, 48))
        nome = QLabel(f"<b>{NOME}</b><br>Versão {VERSAO}")
        topo = QHBoxLayout()
        topo.setSpacing(14)
        topo.addWidget(figura)
        topo.addWidget(nome, 1)
        tudo = QVBoxLayout(aba)
        tudo.setContentsMargins(16, 16, 16, 16)
        tudo.setSpacing(12)
        tudo.addLayout(topo)
        for conteudo in (
                f'<a href="{PROJETO}">{PROJETO.removeprefix("https://")}</a>',
                "Cliente não oficial para acessar o WinThor no Linux, sem vínculo com a TOTVS ou "
                "a GraphOn. WinThor e TOTVS são marcas da TOTVS S.A. GO-Global e "
                "AppController são marcas da GraphOn Corporation.",
                'Software livre sob a <a href="https://www.gnu.org/licenses/gpl-3.0.html">'
                "GPL-3.0</a>, sem garantia."):
            rotulo = QLabel(conteudo)
            rotulo.setWordWrap(True)
            rotulo.setOpenExternalLinks(True)
            tudo.addWidget(rotulo)
        tudo.addStretch()
        return aba

    def verificar(self):
        from .assistente import Assistente
        Assistente(self, so_verificar=True).exec()
        self.mudou()

    def mostrar(self, cfg):
        self.carregando = True
        for k, c in self.combos.items():
            c.setCurrentIndex(max(0, c.findData(cfg[k])))
        for k, c in self.caixas.items():
            c.setChecked(cfg[k])
        for k, c in self.campos.items():
            c.setText(cfg[k])
        self.host.setText(cfg["host"])
        self.resolucao.setCurrentText(cfg["resolucao"])
        self.carregando = False

    def restaurar(self):
        """Volta tela e avançado ao padrão, sem mexer na conexão nem nas unidades."""
        atual = self.config()
        conexao = ("host", "usuario", "app", "lembrar_senha", "fechar_apos")
        self.mostrar({**PADRAO, **{k: atual[k] for k in conexao}})
        self.mudou()

    def config(self):
        cfg = {**self.base, **{k: c.currentData() for k, c in self.combos.items()}}
        cfg.update({k: c.isChecked() for k, c in self.caixas.items()})
        cfg.update({k: c.text().strip() for k, c in self.campos.items()})
        cfg["app"] = cfg["app"] or PADRAO["app"]
        cfg["host"] = limpar_host(self.host.text())
        cfg["resolucao"] = self.resolucao.currentText().strip().lower().replace(" ", "")
        return cfg

    def mudou(self, *_):
        if self.carregando:
            return
        cfg = self.config()
        ef = efetiva(cfg)
        virtual = ef["modo"] in VIRTUAIS
        self.senha.setEnabled(cfg["lembrar_senha"])
        guardada = self.base["lembrar_senha"] and all(
            cfg[k] == self.base[k] for k in ("host", "usuario"))
        self.senha.campo.setPlaceholderText("••••••••" if guardada else "")
        self.resolucao.setEnabled(virtual and not cfg["cheia"])
        self.maximizada.setEnabled(virtual and not cfg["cheia"])
        self.cheia.setEnabled(virtual)
        self.barra.setEnabled(virtual)
        self.alt_tab.setEnabled(virtual and self.no_kde)
        self.comandos.setPlainText(previa(ef))
        faltam = problemas(ef)
        self.aviso.setText("\n".join(faltam))
        self.aviso.setVisible(bool(faltam))
        self.salvar.setEnabled(not validar_conexao(cfg["host"], cfg["usuario"])
                               and (cfg["cheia"] or not validar_resolucao(cfg["resolucao"])))

    def aplicar(self):
        """Grava tudo e devolve as opções novas e a mensagem de falha, se houver."""
        cfg, senha = self.config(), self.senha.campo.text()
        falha = ""
        outra_conta = any(cfg[k] != self.base[k] for k in ("host", "usuario"))
        if self.base["lembrar_senha"] and (outra_conta or not cfg["lembrar_senha"]):
            com_espera(cofre.apagar, self.base["host"], self.base["usuario"])
        if cfg["lembrar_senha"] and senha and not com_espera(
                cofre.guardar, cfg["host"], cfg["usuario"], senha):
            falha = "Não foi possível salvar a senha."
        try:
            salvar_config(cfg)
            self.unidades.gravar()
            aparencia = ("nome", "icone_goglobal")
            if instalado() and any(cfg[k] != self.base[k] for k in aparencia):
                com_espera(gravar_atalhos, cfg)
        except OSError as e:
            falha = f"Não foi possível salvar: {e}"
        return cfg, falha


class Janela(QWidget):
    def __init__(self):
        super().__init__()
        self.cfg = ler_config()
        self.proc = None
        self.erro = ""

        self.figura = QLabel()
        self.titulo = titulo = QLabel()
        titulo.setTextFormat(Qt.TextFormat.PlainText)
        fonte = titulo.font()
        fonte.setPointSizeF(fonte.pointSizeF() * 1.6)
        fonte.setWeight(QFont.Weight.DemiBold)
        titulo.setFont(fonte)
        self.conta = discreto(QLabel())
        self.conta.setTextFormat(Qt.TextFormat.PlainText)
        nomes = QVBoxLayout()
        nomes.setSpacing(2)
        nomes.addWidget(titulo)
        nomes.addWidget(self.conta)
        topo = QHBoxLayout()
        topo.setSpacing(14)
        topo.addWidget(self.figura)
        topo.addLayout(nomes, 1)
        divisa = QFrame()
        divisa.setFrameShape(QFrame.Shape.HLine)
        divisa.setFrameShadow(QFrame.Shadow.Sunken)

        self.acoes = QButtonGroup(self)
        opcoes = QVBoxLayout()
        opcoes.setSpacing(8)
        for n, (valor, texto) in enumerate(ACOES):
            b = QRadioButton(texto)
            b.setChecked(valor == self.cfg["acao"])
            self.acoes.addButton(b, n)
            opcoes.addWidget(b)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.b_abrir = QPushButton("Conectar")
        self.b_abrir.setDefault(True)
        self.b_fechar = QPushButton("Encerrar")
        b_config = QPushButton("Configurações…")
        botoes = QHBoxLayout()
        botoes.addWidget(b_config)
        botoes.addStretch()
        botoes.addWidget(self.b_fechar)
        botoes.addWidget(self.b_abrir)

        tudo = QVBoxLayout(self)
        tudo.setContentsMargins(20, 18, 20, 16)
        tudo.setSpacing(14)
        tudo.addLayout(topo)
        tudo.addWidget(divisa)
        tudo.addLayout(opcoes)
        tudo.addStretch()
        tudo.addWidget(self.status)
        tudo.addLayout(botoes)
        self.setMinimumWidth(460)

        self.b_abrir.clicked.connect(self.abrir)
        self.b_fechar.clicked.connect(self.encerrar)
        b_config.clicked.connect(self.configurar)
        self.relogio = QTimer(self)
        self.relogio.timeout.connect(self.vigiar)
        self.relogio.start(1000)
        self.atualizar()
        if not (self.cfg["host"] and self.cfg["usuario"]):
            QTimer.singleShot(0, self.configurar)

    def atualizar(self):
        c = self.cfg
        figura = icones.programa(c["icone_goglobal"])
        QApplication.setWindowIcon(figura)
        self.figura.setPixmap(figura.pixmap(48, 48))
        self.setWindowTitle(nome_exibido(c))
        self.titulo.setText(nome_exibido(c))
        self.conta.setText(f"{c['usuario']} em {c['host']}" if c["host"] and c["usuario"]
                           else "Conexão não configurada")
        self.vigiar()

    def configurar(self):
        d = Configuracoes(self.cfg, self)
        if d.exec() == QDialog.DialogCode.Accepted:
            self.cfg, self.erro = d.aplicar()
        self.atualizar()

    def abrir(self):
        self.erro = ""
        if appcontroller_aberto():
            r = QMessageBox.question(self, NOME, "O WinThor já está aberto. Abrir outra sessão?")
            if r != QMessageBox.StandardButton.Yes:
                return
        self.cfg["acao"] = ACOES[self.acoes.checkedId()][0]
        try:
            cfg = com_senha(self.cfg, self)
            if cfg is None:
                return
            salvar_config(self.cfg)
            self.proc = abrir_winthor(cfg)
        except (Erro, OSError) as e:
            self.erro = str(e)
        self.vigiar()
        if not self.erro and self.cfg["fechar_apos"]:
            QTimer.singleShot(3000, self.fechar_se_abriu)

    def fechar_se_abriu(self):
        """Espera um pouco para não sumir junto com uma mensagem de erro."""
        self.vigiar()
        if not self.erro and self.cfg["fechar_apos"]:
            self.close()

    def vigiar(self):
        tela = tela_viva() is not None
        if self.proc and self.proc.poll() is not None:
            codigo, self.proc = self.proc.returncode, None
            if codigo > 0:
                self.erro = (f"O AppController terminou com erro ({codigo}).")
        faltam = problemas(efetiva(self.cfg))
        self.b_fechar.setVisible(tela)
        self.b_abrir.setEnabled(not faltam)
        texto = self.erro or "\n".join(faltam)
        if not texto and (self.proc or tela):
            texto = "Em execução"
        self.status.setText(texto)
        self.status.setVisible(bool(texto))

    def encerrar(self):
        tela = tela_viva()
        if not tela:
            return
        b = QMessageBox.StandardButton
        r = QMessageBox.warning(
            self, NOME, "Dados não salvos serão perdidos. Encerrar a sessão?",
            b.Yes | b.No, b.No)
        if r == b.Yes and tela_viva() == tela:
            self.proc = None  # o fim dele agora é esperado, não é erro
            os.kill(tela["pid"], signal.SIGTERM)
            self.erro = ""
