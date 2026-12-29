"""Barra de tarefas da tela virtual, com os menus do WinThor fixos no começo."""
import re
import sys
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QGuiApplication, QIcon
from PyQt6.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QInputDialog, QMenu, QMessageBox, QPushButton,
    QWidget)

from . import icones
from .alternador import Alternador
from .config import BARRA, CASA, ICONES, gravar_json, ler_json
from .rotinas import FIXOS, NOMES_FIXOS, PRINCIPAL, VM, chave_item
from .x11 import X11


class ItemBarra(QPushButton):
    """Botão da barra: um clique ativa a janela, e arrastar muda a ordem."""

    def __init__(self, barra, janela, fixo):
        super().__init__()
        self.barra, self.janela, self.fixo = barra, janela, fixo
        self.inicio = None

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton and not self.fixo:
            self.inicio = ev.globalPosition().toPoint()
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self.inicio is None:
            super().mouseMoveEvent(ev)
            return
        ponto = ev.globalPosition().toPoint()
        distancia = (ponto - self.inicio).manhattanLength()
        if self.barra.arrastado is None and distancia >= QApplication.startDragDistance():
            self.barra.arrastado = self
            self.setDown(False)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        if self.barra.arrastado is self:
            self.barra.arrastar(self, self.barra.mapFromGlobal(ponto).x())

    def mouseReleaseEvent(self, ev):
        self.inicio = None
        if self.barra.arrastado is self:
            self.unsetCursor()
            self.barra.soltar()
        else:
            super().mouseReleaseEvent(ev)


class Barra(QWidget):
    """Barra de tarefas dentro da tela virtual."""

    ALTURA = 32

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_X11NetWmWindowTypeDock)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.setWindowTitle("Barra de tarefas")
        self.setObjectName("barra")
        self.setStyleSheet(
            "#barra {background: #2a2e32}"
            "QPushButton {background: #3b4045; color: white; border: none; border-radius: 3px;"
            " padding: 4px 10px; text-align: left}"
            "QPushButton[recolhido='true'] {padding: 0; text-align: center}"
            "QPushButton:hover {background: #4a5056}"
            "QPushButton[estado='ativa'] {background: #2c6f9b}"
            "QPushButton[estado='minimizada'] {color: #a8a8a8; font-style: italic}")
        self.linha = QHBoxLayout(self)
        self.linha.setContentsMargins(4, 3, 4, 3)
        self.linha.setSpacing(4)
        self.linha.addStretch()
        self.x11 = X11(corrigir_titulos=True)
        salvo = ler_json(BARRA)
        self.itens = {k: v for k, v in salvo.items() if isinstance(v, dict)}
        ordem = salvo.get("_ordem")
        self.ordem_salva = [k for k in ordem if isinstance(k, str)] if isinstance(
            ordem, list) else []
        self.ordem = []  # janelas abertas, na ordem da barra
        self.arrastado = None
        self.vista = None
        self.tela = QGuiApplication.primaryScreen()
        self.tela.geometryChanged.connect(self.posicionar)
        self.posicionar()
        self.relogio = QTimer(self)
        self.relogio.timeout.connect(self.atualizar)
        self.relogio.start(400)
        self.alternador = Alternador(self)

    def posicionar(self, *_):
        g = self.tela.geometry()
        self.setFixedSize(g.width(), self.ALTURA)
        self.move(0, g.height() - self.ALTURA)
        self.x11.reservar(int(self.winId()), self.ALTURA, g.width())
        self.vista = None

    # preferências de cada item

    def nome(self, titulo):
        chave = chave_item(titulo)
        return self.itens.get(chave, {}).get("nome") or NOMES_FIXOS.get(chave, titulo)

    def recolhido(self, titulo):
        chave = chave_item(titulo)
        return bool(self.itens.get(chave, {}).get("recolhido", chave in FIXOS))

    def mudar(self, titulo, campo, valor):
        item = self.itens.setdefault(chave_item(titulo), {})
        if valor is None:
            item.pop(campo, None)
        else:
            item[campo] = valor
        self.salvar()
        self.vista = None
        self.atualizar()

    def salvar(self):
        try:
            gravar_json(BARRA, {**self.itens, "_ordem": self.ordem_salva})
        except OSError as e:
            print(f"Barra: não foi possível salvar: {e}", file=sys.stderr)

    def icone(self, titulo):
        """O escolhido pela pessoa ou, na falta dele, um desenho simples."""
        chave = chave_item(titulo)
        antigo = "rotinatux-icone-vm.png" if chave == VM else "rotinatux-icone.png"
        for arquivo in (self.itens.get(chave, {}).get("icone"), BARRA.with_name(antigo)):
            figura = QIcon(str(arquivo)) if arquivo and Path(arquivo).is_file() else QIcon()
            if figura.availableSizes():
                return figura
        return {PRINCIPAL: icones.menu, VM: icones.servidor}.get(chave, icones.programa)()

    def escolher_icone(self, titulo):
        arquivo, _ = QFileDialog.getOpenFileName(
            None, "Escolher ícone", str(CASA), "Imagens (*.png *.jpg *.jpeg *.svg *.ico)")
        if not arquivo:
            return
        imagem = QIcon(arquivo).pixmap(128, 128)
        if imagem.isNull():
            QMessageBox.warning(None, "Ícone", "Não foi possível abrir essa imagem.")
            return
        # Cópia própria: o original pode ser movido ou apagado.
        nome = re.sub(r"\W+", "-", chave_item(titulo)).strip("-") or "item"
        ICONES.mkdir(parents=True, exist_ok=True)
        destino = ICONES / f"{nome}.png"
        imagem.save(str(destino), "PNG")
        self.mudar(titulo, "icone", str(destino))

    # ordem

    def ordenar(self, janelas):
        """Menus primeiro e depois as rotinas. As novas entram onde ficavam, ou no fim."""
        chaves = {j: chave_item(t) for j, t, _ in janelas}
        self.ordem = [j for j in self.ordem if j in chaves]
        salva = {k: n for n, k in enumerate(self.ordem_salva)}
        for j, chave in chaves.items():
            if j in self.ordem:
                continue
            lugar = len(self.ordem)
            if chave in salva:
                lugar = next((n for n, o in enumerate(self.ordem)
                              if salva.get(chaves[o], -1) > salva[chave]), lugar)
            self.ordem.insert(lugar, j)
        return sorted(janelas, key=lambda x: (
            FIXOS.index(chaves[x[0]]) if chaves[x[0]] in FIXOS else len(FIXOS),
            self.ordem.index(x[0])))

    def botoes(self):
        return [self.linha.itemAt(n).widget() for n in range(self.linha.count() - 1)]

    def arrastar(self, botao, x):
        todos = self.botoes()
        fixos = [b for b in todos if b.fixo]
        outros = [b for b in todos if not b.fixo and b is not botao]
        # Posições calculadas sem o item arrastado, para ele não ficar pulando.
        borda = self.linha.contentsMargins().left() + sum(
            b.width() + self.linha.spacing() for b in fixos)
        lugar = 0
        for b in outros:
            if x > borda + b.width() / 2:
                lugar += 1
            borda += b.width() + self.linha.spacing()
        lugar += len(fixos)
        if todos.index(botao) != lugar:
            self.linha.removeWidget(botao)
            self.linha.insertWidget(lugar, botao)

    def soltar(self):
        self.arrastado = None
        self.ordem = [b.janela for b in self.botoes()]
        titulos = {j: t for j, t, _ in self.x11.janelas()}
        novas = list(dict.fromkeys(chave_item(titulos[j]) for j in self.ordem if j in titulos))
        # Rotinas fechadas agora guardam o lugar que tinham.
        fila = iter([k for k in novas if k not in FIXOS])
        abertas = set(novas)
        self.ordem_salva = [next(fila) if k in abertas else k
                            for k in self.ordem_salva if k not in FIXOS]
        self.ordem_salva += fila
        self.salvar()
        self.vista = None
        self.atualizar()

    # desenho

    def atualizar(self):
        if self.arrastado is not None:
            return
        janelas, ativa = self.x11.janelas(), self.x11.ativa()
        if (janelas, ativa) == self.vista:
            return
        self.vista = (janelas, ativa)
        janelas = self.ordenar(janelas)
        while self.linha.count() > 1:
            self.linha.takeAt(0).widget().deleteLater()
        curtos = sum(self.recolhido(t) for _, t, _ in janelas)
        livre = self.width() - 8 - curtos * (self.ALTURA + 8)
        largura = min(240, max(40, livre // max(1, len(janelas) - curtos) - 4))
        for n, (janela, titulo, minimizada) in enumerate(janelas):
            b = ItemBarra(self, janela, chave_item(titulo) in FIXOS)
            nome = self.nome(titulo)
            if self.recolhido(titulo):
                b.setIcon(self.icone(titulo))
                b.setIconSize(QSize(22, 22))
                b.setProperty("recolhido", "true")
                b.setFixedSize(self.ALTURA + 4, self.ALTURA - 6)
            else:
                b.setText(b.fontMetrics().elidedText(
                    nome, Qt.TextElideMode.ElideRight, largura - 24).replace("&", "&&"))
                b.setFixedSize(largura, self.ALTURA - 6)
            b.setToolTip(nome)
            b.setProperty("estado", "minimizada" if minimizada else
                          "ativa" if janela == ativa else "normal")
            b.clicked.connect(lambda _, j=janela: self.clicar(j))
            b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            b.customContextMenuRequested.connect(
                lambda p, b=b, j=janela, t=titulo: self.menu(j, t, b.mapToGlobal(p)))
            self.linha.insertWidget(n, b)

    # ações

    def minimizada(self, janela):
        return any(j == janela and m for j, _, m in self.x11.janelas())

    def clicar(self, janela):
        if janela == self.x11.ativa() and not self.minimizada(janela):
            self.x11.minimizar(janela)
        else:
            self.x11.ativar(janela)

    def menu(self, janela, titulo, ponto):
        m = QMenu()
        if self.minimizada(janela):
            m.addAction("Restaurar", lambda: self.x11.ativar(janela))
        else:
            m.addAction("Minimizar", lambda: self.x11.minimizar(janela))
        m.addSeparator()
        curto = self.recolhido(titulo)
        m.addAction("Mostrar nome" if curto else "Recolher",
                    lambda: self.mudar(titulo, "recolhido", not curto))
        m.addAction("Renomear…", lambda: self.renomear(titulo))
        if self.itens.get(chave_item(titulo), {}).get("nome"):
            m.addAction("Usar o nome original", lambda: self.mudar(titulo, "nome", None))
        if curto:
            m.addAction("Escolher ícone…", lambda: self.escolher_icone(titulo))
            if self.itens.get(chave_item(titulo), {}).get("icone"):
                m.addAction("Usar o ícone padrão", lambda: self.mudar(titulo, "icone", None))
        m.addSeparator()
        m.addAction("Fechar", lambda: self.fechar(janela, titulo))
        m.exec(ponto)

    def renomear(self, titulo):
        nome, ok = QInputDialog.getText(None, "Renomear", "Nome na barra:",
                                        text=self.nome(titulo))
        if ok:
            nome = " ".join(nome.split())
            self.mudar(titulo, "nome", nome if nome and nome != titulo else None)

    def fechar(self, janela, titulo):
        chave = chave_item(titulo)
        if chave in FIXOS:
            b = QMessageBox.StandardButton
            r = QMessageBox.question(
                None, self.nome(titulo), "As rotinas abertas podem ser encerradas. Fechar?", b.Yes | b.No, b.No)
            if r != b.Yes:
                return
        self.x11.ativar(janela)
        abertas = {j for j, _, _ in self.x11.janelas()}
        QTimer.singleShot(300, lambda: self.fechar_pelo_x(janela, chave, abertas))

    def fechar_pelo_x(self, janela, chave, abertas):
        aceita = self.x11.pedir_fechar(janela)
        print(f"Fechar {chave}: pedido direto {'enviado' if aceita else 'não aceito'}",
              flush=True)
        QTimer.singleShot(2000 if aceita else 0,
                          lambda: self.fechar_por_tecla(janela, chave, abertas))

    def fechar_por_tecla(self, janela, chave, abertas):
        """Só se a janela não reagiu: nem fechou, nem abriu uma pergunta."""
        agora = {j for j, _, _ in self.x11.janelas()}
        if janela not in agora:
            print(f"Fechar {chave}: fechou", flush=True)
        elif agora - abertas or self.x11.ativa() != janela:
            print(f"Fechar {chave}: outra janela na frente, parei", flush=True)
        else:
            self.x11.alt_f4(janela)
            print(f"Fechar {chave}: Alt+F4 enviado", flush=True)
            QTimer.singleShot(2500, lambda: print(
                f"Fechar {chave}:", "continua aberta" if janela in {
                    j for j, _, _ in self.x11.janelas()} else "fechou", flush=True))
