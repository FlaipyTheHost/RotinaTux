"""Ícones próprios, desenhados aqui. O projeto não distribui marcas de terceiros."""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

from . import ICONE_GOGLOBAL, ID

AZUL, LARANJA, CLARO = "#2f7391", "#c8641b", "#e9f1f4"


def _desenhar(pintar):
    """Desenha em uma área de 64x64 e devolve o ícone em vários tamanhos."""
    figura = QIcon()
    for lado in (16, 22, 32, 48, 64, 128):
        imagem = QPixmap(lado, lado)
        imagem.fill(Qt.GlobalColor.transparent)
        p = QPainter(imagem)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(lado / 64, lado / 64)
        p.setPen(Qt.PenStyle.NoPen)
        pintar(p)
        p.end()
        figura.addPixmap(imagem)
    return figura


def _monitor(p):
    p.setBrush(QColor(AZUL))
    p.drawRoundedRect(QRectF(5, 9, 54, 38), 5, 5)
    p.drawRect(QRectF(27, 47, 10, 6))
    p.drawRect(QRectF(20, 53, 24, 4))
    p.setBrush(QColor(CLARO))
    p.drawRoundedRect(QRectF(9, 13, 46, 30), 2, 2)
    p.setPen(QPen(QColor(LARANJA), 5, cap=Qt.PenCapStyle.RoundCap,
                  join=Qt.PenJoinStyle.RoundJoin))
    p.drawLine(QPointF(20, 28), QPointF(42, 28))
    p.drawPolyline([QPointF(34, 20), QPointF(42, 28), QPointF(34, 36)])


def _grade(p):
    for n, (x, y) in enumerate(((8, 8), (35, 8), (8, 35), (35, 35))):
        p.setBrush(QColor(LARANJA if n == 0 else CLARO))
        p.drawRoundedRect(QRectF(x, y, 21, 21), 4, 4)


def _servidor(p):
    for y in (8, 25, 42):
        p.setBrush(QColor(CLARO))
        p.drawRoundedRect(QRectF(8, y, 48, 14), 3, 3)
        p.setBrush(QColor(LARANJA))
        p.drawEllipse(QRectF(13, y + 4, 6, 6))


def nome_no_tema(do_goglobal):
    """Nome do ícone para os atalhos. Sem o do GO-Global no sistema, vale o próprio."""
    QIcon.setFallbackThemeName("hicolor")
    if "/usr/share/pixmaps" not in QIcon.fallbackSearchPaths():
        QIcon.setFallbackSearchPaths([*QIcon.fallbackSearchPaths(), "/usr/share/pixmaps"])
    if do_goglobal and not QIcon.fromTheme(ICONE_GOGLOBAL).isNull():
        return ICONE_GOGLOBAL
    return ID


def programa(do_goglobal=False):
    return QIcon.fromTheme(nome_no_tema(do_goglobal), _desenhar(_monitor))


def menu():
    return _desenhar(_grade)


def servidor():
    return _desenhar(_servidor)
