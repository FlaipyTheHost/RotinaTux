"""Alt+Tab da tela virtual. Percorre só as rotinas, da mais recente para a mais antiga."""
from PyQt6.QtCore import QSize, QSocketNotifier, Qt, QTimer
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .rotinas import candidatas
from .x11 import ALT, SHIFT, SOLTOU, X11

TECLA_TAB, TECLA_ESC = 0xFF09, 0xFF1B
ICONE = 24


class Alternador(QWidget):
    """Lista mostrada enquanto o Alt está pressionado."""

    def __init__(self, barra):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.BypassWindowManagerHint)
        self.barra = barra
        self.setObjectName("troca")
        self.setStyleSheet(
            "#troca {background: #2a2e32; border: 1px solid #50565c}"
            "#linha {border-radius: 3px} #linha[atual='true'] {background: #2c6f9b}"
            "QLabel {color: white; background: transparent}")
        self.coluna = QVBoxLayout(self)
        self.coluna.setContentsMargins(6, 6, 6, 6)
        self.coluna.setSpacing(2)
        self.lista, self.linhas, self.atual = [], [], 0
        # Conexão só para o teclado: as consultas da barra não consomem estes eventos.
        self.x11 = X11()
        self.tab, self.esc = self.x11.tecla(TECLA_TAB), self.x11.tecla(TECLA_ESC)
        self.x11.capturar(self.tab, ALT)
        self.x11.capturar(self.tab, ALT | SHIFT)
        self.aviso = QSocketNotifier(self.x11.conexao(), QSocketNotifier.Type.Read, self)
        self.aviso.activated.connect(self.ler_teclas)
        self.mostrar = QTimer(self, singleShot=True, interval=120)  # um toque rápido não pisca
        self.mostrar.timeout.connect(self.abrir)
        self.vigia = QTimer(self, interval=50)
        self.vigia.timeout.connect(self.conferir)

    def ler_teclas(self, *_):
        for tipo, tecla, estado in self.x11.teclas():
            if tipo == SOLTOU:
                continue
            if tecla == self.tab:
                self.avancar(-1 if estado & SHIFT else 1)
            elif tecla == self.esc and self.lista:
                self.encerrar()
        self.conferir()

    def conferir(self):
        """Escolhe quando o Alt é solto, mesmo que o aviso da tecla se perca."""
        if self.lista and not self.x11.modificadores() & ALT:
            escolhida = self.lista[self.atual]
            self.encerrar()
            self.barra.x11.ativar(escolhida)

    def avancar(self, passo):
        if self.lista:
            self.atual = (self.atual + passo) % len(self.lista)
            self.pintar()
            return
        x = self.barra.x11
        janelas = x.empilhadas()
        self.lista, proxima = candidatas(
            janelas, {j: x.dona(j) for j, _, _ in janelas})
        if not self.lista:
            return
        self.atual = proxima if passo > 0 else len(self.lista) - 1
        self.montar({j: t for j, t, _ in janelas})
        self.x11.prender_teclado()
        self.mostrar.start()
        self.vigia.start()

    def montar(self, titulos):
        for linha in self.linhas:
            self.coluna.removeWidget(linha)
            linha.deleteLater()
        self.linhas = []
        for janela in self.lista:
            linha = QWidget(objectName="linha")
            linha.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            dentro = QHBoxLayout(linha)
            dentro.setContentsMargins(8, 6, 12, 6)
            dentro.setSpacing(10)
            figura, texto = QLabel(), QLabel()
            figura.setPixmap(self.barra.icone(titulos[janela]).pixmap(QSize(ICONE, ICONE)))
            texto.setTextFormat(Qt.TextFormat.PlainText)
            texto.setText(texto.fontMetrics().elidedText(
                self.barra.nome(titulos[janela]), Qt.TextElideMode.ElideRight, 420))
            dentro.addWidget(figura)
            dentro.addWidget(texto, 1)
            self.coluna.addWidget(linha)
            self.linhas.append(linha)
        self.pintar()

    def pintar(self):
        for n, linha in enumerate(self.linhas):
            linha.setProperty("atual", "true" if n == self.atual else "false")
            linha.style().unpolish(linha)
            linha.style().polish(linha)

    def abrir(self):
        self.setMinimumWidth(280)
        self.adjustSize()
        area = self.barra.tela.geometry()
        self.move(area.center() - self.rect().center())
        self.show()
        self.raise_()

    def encerrar(self):
        self.lista = []
        self.mostrar.stop()
        self.vigia.stop()
        self.hide()
        self.x11.soltar_teclado()
