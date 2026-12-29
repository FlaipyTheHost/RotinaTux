"""Acesso direto à Xlib, sem depender de pacotes extras."""
import ctypes
import ctypes.util
import os

from . import Erro


ALT, SHIFT = 8, 1  # modificadores do X11
APERTOU, SOLTOU = 2, 3


class EventoX(ctypes.Structure):
    """XClientMessageEvent."""
    _fields_ = [("tipo", ctypes.c_int), ("serial", ctypes.c_ulong), ("enviado", ctypes.c_int),
                ("display", ctypes.c_void_p), ("janela", ctypes.c_ulong),
                ("mensagem", ctypes.c_ulong), ("formato", ctypes.c_int),
                ("dados", ctypes.c_long * 5), ("folga", ctypes.c_long * 24)]


def texto_x11(dados):
    """Título de janela em texto. O AppController nem sempre declara a codificação certa."""
    try:
        texto = dados.decode("utf-8")
    except UnicodeDecodeError:
        texto = dados.decode("cp1252", "replace")
    for cod in ("cp1252", "latin-1"):  # "GestÃ£o" -> "Gestão"
        try:
            return texto.encode(cod).decode("utf-8")
        except UnicodeError:
            pass
    return texto


class TeclaX(ctypes.Structure):
    """XKeyEvent."""
    _fields_ = [("tipo", ctypes.c_int), ("serial", ctypes.c_ulong), ("enviado", ctypes.c_int),
                ("display", ctypes.c_void_p), ("janela", ctypes.c_ulong),
                ("raiz", ctypes.c_ulong), ("sub", ctypes.c_ulong), ("hora", ctypes.c_ulong),
                ("x", ctypes.c_int), ("y", ctypes.c_int), ("xr", ctypes.c_int),
                ("yr", ctypes.c_int), ("estado", ctypes.c_uint), ("tecla", ctypes.c_uint),
                ("mesma_tela", ctypes.c_int), ("folga", ctypes.c_long * 16)]


class X11:
    """O mínimo da Xlib para listar, ativar, minimizar e fechar janelas."""

    def __init__(self, corrigir_titulos=False):
        self.corrigir_titulos = corrigir_titulos
        self._titulos = {}
        x = self.x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        ul, vp, ci, cl = ctypes.c_ulong, ctypes.c_void_p, ctypes.c_int, ctypes.c_long
        x.XOpenDisplay.restype = vp
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XDefaultRootWindow.restype = ul
        x.XDefaultRootWindow.argtypes = [vp]
        x.XInternAtom.restype = ul
        x.XInternAtom.argtypes = [vp, ctypes.c_char_p, ci]
        x.XGetWindowProperty.argtypes = [
            vp, ul, ul, cl, cl, ci, ul, ctypes.POINTER(ul), ctypes.POINTER(ci),
            ctypes.POINTER(ul), ctypes.POINTER(ul), ctypes.POINTER(vp)]
        x.XChangeProperty.argtypes = [vp, ul, ul, ul, ci, ci, vp, ci]
        x.XSendEvent.argtypes = [vp, ul, ci, cl, vp]
        x.XIconifyWindow.argtypes = [vp, ul, ci]
        x.XFree.argtypes = [vp]
        x.XFlush.argtypes = [vp]
        x.XKeysymToKeycode.argtypes = [vp, ul]
        x.XKeysymToKeycode.restype = ctypes.c_ubyte
        x.XGrabKey.argtypes = [vp, ci, ctypes.c_uint, ul, ci, ci, ci]
        x.XGrabKeyboard.argtypes = [vp, ul, ci, ci, ci, ul]
        x.XUngrabKeyboard.argtypes = [vp, ul]
        x.XConnectionNumber.argtypes = [vp]
        x.XPending.argtypes = [vp]
        x.XNextEvent.argtypes = [vp, vp]
        x.XQueryPointer.argtypes = [vp, ul, *[ctypes.POINTER(ul)] * 2,
                                    *[ctypes.POINTER(ci)] * 4, ctypes.POINTER(ctypes.c_uint)]
        x.XGetInputFocus.argtypes = [vp, ctypes.POINTER(ul), ctypes.POINTER(ci)]
        # Uma janela pode fechar enquanto é consultada: ignora esse erro.
        self._erro = ctypes.CFUNCTYPE(ci, vp, vp)(lambda *_: 0)
        x.XSetErrorHandler.argtypes = [vp]
        x.XSetErrorHandler.restype = vp
        x.XSetErrorHandler(ctypes.cast(self._erro, vp))
        self.d = x.XOpenDisplay(None)
        if not self.d:
            raise Erro("Não foi possível falar com a tela virtual.")
        self.raiz = x.XDefaultRootWindow(self.d)
        self._atomos = {}

    def atomo(self, nome):
        if nome not in self._atomos:
            self._atomos[nome] = self.x.XInternAtom(self.d, nome.encode(), 0)
        return self._atomos[nome]

    def ler(self, janela, nome, limite=4096):
        tipo, itens, resto = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_ulong()
        formato, dados = ctypes.c_int(), ctypes.c_void_p()
        if self.x.XGetWindowProperty(
                self.d, janela, self.atomo(nome), 0, limite, 0, 0, ctypes.byref(tipo),
                ctypes.byref(formato), ctypes.byref(itens), ctypes.byref(resto),
                ctypes.byref(dados)) or not dados.value:
            return None
        try:
            if formato.value == 32:
                return list((ctypes.c_ulong * itens.value).from_address(dados.value))
            if formato.value == 8:
                return ctypes.string_at(dados.value, itens.value)
            return None
        finally:
            self.x.XFree(dados)

    def janelas(self):
        lista = []
        for j in self.ler(self.raiz, "_NET_CLIENT_LIST") or []:
            estado = self.ler(j, "_NET_WM_STATE") or []
            tipo = self.ler(j, "_NET_WM_WINDOW_TYPE") or []
            if (self.atomo("_NET_WM_STATE_SKIP_TASKBAR") in estado
                    or self.atomo("_NET_WM_WINDOW_TYPE_DOCK") in tipo
                    or self.ler(j, "_NET_WM_PID") == [os.getpid()]):
                continue
            lista.append((j, " ".join(self._titulo(j).split()) or "(sem título)",
                          self.atomo("_NET_WM_STATE_HIDDEN") in estado))
        return lista

    def _titulo(self, janela):
        """Título com os acentos certos. Com corrigir_titulos, conserta também na janela."""
        novo, antigo = (v if isinstance(v, bytes) else b"" for v in (
            self.ler(janela, "_NET_WM_NAME"), self.ler(janela, "WM_NAME")))
        gravado = self._titulos.get(janela)
        if gravado == (novo, antigo):
            return novo.decode("utf-8")
        # O que nós gravamos não conta como novidade: vale o que o programa mudou.
        origem = antigo if gravado and novo == gravado[0] else novo or antigo
        titulo = texto_x11(origem)
        if self.corrigir_titulos and titulo:
            certo = titulo.encode("utf-8")
            if novo != certo:
                self.gravar(janela, "_NET_WM_NAME", "UTF8_STRING", certo)
            self._titulos[janela] = (certo, antigo)
        return titulo

    def ativa(self):
        visiveis = {j for j, _, minimizada in self.janelas() if not minimizada}
        ativa = (self.ler(self.raiz, "_NET_ACTIVE_WINDOW") or [0])[0]
        if ativa in visiveis:
            return ativa
        # Há janelas que não recebem foco: nesse caso, vale a que está por cima.
        pilha = self.ler(self.raiz, "_NET_CLIENT_LIST_STACKING") or []
        return next((j for j in reversed(pilha) if j in visiveis), 0)

    def empilhadas(self):
        """As mesmas janelas, da que está por cima até a de baixo."""
        janelas = {j[0]: j for j in self.janelas()}
        pilha = self.ler(self.raiz, "_NET_CLIENT_LIST_STACKING") or []
        return [janelas[j] for j in reversed(pilha) if j in janelas]

    def dona(self, janela):
        return (self.ler(janela, "WM_TRANSIENT_FOR") or [0])[0]

    # teclado

    def conexao(self):
        return self.x.XConnectionNumber(self.d)

    def tecla(self, simbolo):
        return self.x.XKeysymToKeycode(self.d, simbolo)

    def capturar(self, tecla, modificadores):
        for travas in (0, 2, 16, 18):  # com e sem Caps Lock e Num Lock
            self.x.XGrabKey(self.d, tecla, modificadores | travas, self.raiz, 0, 1, 1)
        self.x.XFlush(self.d)

    def prender_teclado(self):
        self.x.XGrabKeyboard(self.d, self.raiz, 0, 1, 1, 0)

    def soltar_teclado(self):
        self.x.XUngrabKeyboard(self.d, 0)
        self.x.XFlush(self.d)

    def teclas(self):
        """Eventos de teclado pendentes: (tipo, tecla, modificadores)."""
        lidas = []
        while self.x.XPending(self.d):
            ev = TeclaX()
            self.x.XNextEvent(self.d, ctypes.byref(ev))
            if ev.tipo in (APERTOU, SOLTOU):
                lidas.append((ev.tipo, ev.tecla, ev.estado))
        return lidas

    def modificadores(self):
        a, b, n, estado = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_int(), ctypes.c_uint()
        self.x.XQueryPointer(self.d, self.raiz, a, b, n, n, n, n, estado)
        return estado.value

    def pedir(self, janela, mensagem, *dados):
        """Pede algo ao gerenciador de janelas."""
        ev = EventoX(tipo=33, enviado=1, display=self.d, janela=janela,
                     mensagem=self.atomo(mensagem), formato=32)
        for n, valor in enumerate(dados):
            ev.dados[n] = valor
        self.x.XSendEvent(self.d, self.raiz, 0, (1 << 20) | (1 << 19), ctypes.byref(ev))
        self.x.XFlush(self.d)

    def ativar(self, janela):
        self.pedir(janela, "_NET_ACTIVE_WINDOW", 2)

    def pedir_fechar(self, janela):
        """O pedido do botão X, direto à janela. Devolve False se ela não o aceita.

        Não passa pelo gerenciador, que pode ignorá-lo ou matar o AppController inteiro.
        """
        apagar = self.atomo("WM_DELETE_WINDOW")
        if apagar not in (self.ler(janela, "WM_PROTOCOLS") or []):
            return False
        ev = EventoX(tipo=33, enviado=1, display=self.d, janela=janela,
                     mensagem=self.atomo("WM_PROTOCOLS"), formato=32)
        ev.dados[0] = apagar
        self.x.XSendEvent(self.d, janela, 0, 0, ctypes.byref(ev))
        self.x.XFlush(self.d)
        return True

    def alt_f4(self, janela):
        """Alt+F4 enviado à janela, sem passar pelos atalhos do gerenciador."""
        foco, modo = ctypes.c_ulong(), ctypes.c_int()
        self.x.XGetInputFocus(self.d, ctypes.byref(foco), ctypes.byref(modo))
        alvo = foco.value if foco.value > 1 else janela
        alt, f4 = (self.x.XKeysymToKeycode(self.d, k) for k in (0xFFE9, 0xFFC1))
        for tipo, tecla, estado in ((2, alt, 0), (2, f4, 8), (3, f4, 8), (3, alt, 8)):
            ev = TeclaX(tipo=tipo, enviado=1, display=self.d, janela=alvo, raiz=self.raiz,
                        estado=estado, tecla=tecla, mesma_tela=1)
            self.x.XSendEvent(self.d, alvo, 1, 1 if tipo == 2 else 2, ctypes.byref(ev))
        self.x.XFlush(self.d)

    def maximizar(self, janela):
        self.pedir(janela, "_NET_WM_STATE", 1, self.atomo("_NET_WM_STATE_MAXIMIZED_VERT"),
                   self.atomo("_NET_WM_STATE_MAXIMIZED_HORZ"), 2)

    def minimizar(self, janela):
        self.x.XIconifyWindow(self.d, janela, 0)
        self.x.XFlush(self.d)

    def gravar(self, janela, nome, tipo, dados):
        texto = isinstance(dados, bytes)
        valores = dados if texto else (ctypes.c_ulong * len(dados))(*dados)
        self.x.XChangeProperty(self.d, janela, self.atomo(nome), self.atomo(tipo),
                               8 if texto else 32, 0, valores, len(dados))
        self.x.XFlush(self.d)

    def reservar(self, janela, altura, largura):
        valores = [0, 0, 0, altura, 0, 0, 0, 0, 0, 0, 0, largura - 1]
        self.gravar(janela, "_NET_WM_STRUT", "CARDINAL", valores[:4])
        self.gravar(janela, "_NET_WM_STRUT_PARTIAL", "CARDINAL", valores)
