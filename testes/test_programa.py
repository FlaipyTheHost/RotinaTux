"""Testes que não precisam de tela. Execute com: python3 -m unittest discover testes"""
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

CASA = tempfile.TemporaryDirectory()
os.environ["HOME"] = CASA.name
for variavel in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
    os.environ.pop(variavel, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from rotinatux import NOME, atalhos, cofre, config, migracao, sessao, sistema, unidades, x11  # noqa: E402
from rotinatux.rotinas import candidatas  # noqa: E402

CFG = {**config.PADRAO, "host": "empresa.exemplo.com", "usuario": "maria", "modo": "xephyr"}


class Config(unittest.TestCase):
    def tearDown(self):
        for arquivo in (config.CONFIG, config.SENHA_ANTIGA):
            arquivo.unlink(missing_ok=True)

    def test_nao_grava_senha(self):
        config.salvar_config({**CFG, "senha": "segredo"})
        self.assertNotIn("segredo", config.CONFIG.read_text())
        self.assertEqual(config.ler_config(), CFG)

    def test_ignora_valores_invalidos(self):
        config.gravar_json(config.CONFIG, {"modo": "outro", "cheia": "sim", "host": 3})
        self.assertEqual(config.ler_config(), config.PADRAO)

    def test_aproveita_opcoes_da_versao_1(self):
        config.gravar_json(config.CONFIG, {"acao": "retomar", "modo": "xwayland"})
        config.SENHA_ANTIGA.write_text("SENHA=x\n")
        cfg = config.ler_config()
        self.assertEqual((cfg["acao"], cfg["modo"], cfg["lembrar_senha"]),
                         ("lista", "xwayland", True))

    def test_nome_exibido(self):
        self.assertEqual(config.nome_exibido(CFG), NOME)
        self.assertEqual(config.nome_exibido({**CFG, "nome": " Meu\nExec=x "}), "Meu Exec=x")

    def test_limpa_endereco(self):
        for texto in ("https://Empresa.exemplo.com:491/goglobal/?x=1", " empresa.exemplo.com "):
            self.assertEqual(config.limpar_host(texto), "empresa.exemplo.com")

    def test_recusa_dados_que_virariam_opcoes(self):
        self.assertTrue(config.validar_conexao("-h", "maria"))
        self.assertTrue(config.validar_conexao("a.com", "-p"))
        self.assertFalse(config.validar_conexao("a.com", "maria"))

    def test_resolucao(self):
        self.assertFalse(config.validar_resolucao("1600x900"))
        for ruim in ("abc", "100x100", "1600"):
            self.assertTrue(config.validar_resolucao(ruim))


class Cofre(unittest.TestCase):
    def tearDown(self):
        config.SENHA_ANTIGA.unlink(missing_ok=True)

    def antiga(self):
        config.SENHA_ANTIGA.parent.mkdir(parents=True, exist_ok=True)
        config.SENHA_ANTIGA.write_text("SENHA=a#'b \n")

    def test_senha_antiga_vai_para_o_cofre(self):
        self.antiga()
        with mock.patch.object(cofre, "_executar", return_value=None), \
                mock.patch.object(cofre, "guardar", return_value=True) as guardar:
            self.assertEqual(cofre.ler("a.com", "maria"), "a#'b ")
        guardar.assert_called_once_with("a.com", "maria", "a#'b ")
        self.assertFalse(config.SENHA_ANTIGA.exists())

    def test_sem_cofre_a_senha_antiga_nao_se_perde(self):
        self.antiga()
        with mock.patch.object(cofre, "_executar", return_value=None):
            self.assertEqual(cofre.ler("a.com", "maria"), "a#'b ")
        self.assertTrue(config.SENHA_ANTIGA.exists())


class Migracao(unittest.TestCase):
    def test_nome_antigo(self):
        pasta = config.CONFIG.parent
        antigos = pasta / "winthor-launcher-icones"
        antigos.mkdir(parents=True, exist_ok=True)
        (antigos / "201.png").write_text("x")
        config.gravar_json(pasta / "winthor-launcher.json", {"host": "a.com", "usuario": "maria"})
        config.gravar_json(pasta / "winthor-launcher-barra.json",
                           {"201": {"icone": str(antigos / "201.png")}, "_ordem": ["201"]})
        migracao.migrar()
        self.assertEqual(config.ler_config()["host"], "a.com")
        barra = config.ler_json(config.BARRA)
        self.assertTrue(Path(barra["201"]["icone"]).is_file())
        self.assertEqual(barra["_ordem"], ["201"])
        self.assertEqual(list(pasta.glob("winthor-launcher*")), [])
        config.gravar_json(pasta / "winthor-launcher.json", {"host": "velho.com"})
        migracao.migrar()
        self.assertEqual(config.ler_config()["host"], "a.com")


class Sessao(unittest.TestCase):
    def test_previa_esconde_senha(self):
        cfg = {**CFG, "senha": "segredo"}
        self.assertNotIn("segredo", sessao.previa(cfg))
        self.assertIn("segredo", sessao.comando_app(cfg))

    def test_link_de_fora_nao_leva_dados(self):
        cfg = {**CFG, "senha": "segredo"}
        for link in ("appcontroller://outro.com/", "appcontroller://empresa.exemplo.com.mal.com/",
                     "appcontroller://empresa.exemplo.com@mal.com/",
                     "appcontroller://empresa.exemplo.com/?host=mal.com",
                     "appcontroller://mal.com/?x=empresa.exemplo.com", "appcontroller:x"):
            self.assertEqual(sessao.comando_app(cfg, link), [sistema.APPCTL, link])

    def test_link_do_servidor_leva_dados(self):
        link = "appcontroller://empresa.exemplo.com:491/?host=empresa.exemplo.com"
        self.assertIn("segredo", sessao.comando_app({**CFG, "senha": "segredo"}, link))

    def test_modo_automatico(self):
        def modo(wayland, escalado, programas=("Xephyr", "Xwayland")):
            with mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": wayland}), \
                    mock.patch.object(sessao.shutil, "which",
                                      lambda p: p if p in programas else None), \
                    mock.patch.object(sessao, "suporta", return_value=True):
                return sessao.resolver_modo("auto", escalado)
        self.assertEqual(modo("wayland-0", False), "xephyr")
        self.assertEqual(modo("wayland-0", True), "xwayland")
        self.assertEqual(modo("", True), "xephyr")
        self.assertEqual(modo("wayland-0", False, ("Xwayland",)), "xwayland")
        self.assertEqual(modo("wayland-0", True, ("Xephyr",)), "xephyr")


class Sistema(unittest.TestCase):
    def test_todo_componente_tem_pacote(self):
        for c in sistema.COMPONENTES:
            self.assertEqual(set(c.pacotes), set(sistema.GERENCIADORES), c.nome)

    def test_comandos(self):
        for ger in sistema.GERENCIADORES:
            cmd = sistema.comando_instalar(sistema.COMPONENTES, ger)
            self.assertEqual(cmd[0], ger)
            if sistema.formato_cliente(ger):
                self.assertTrue(sistema.comando_instalar_cliente("a.rpm", ger)[-1].startswith("/"))


class Atalhos(unittest.TestCase):
    ALT_TAB, META_TAB = [atalhos.ALT | atalhos.TAB, 0, 0, 0], [atalhos.META | atalhos.TAB, 0, 0, 0]

    def setUp(self):
        self.kde = {a: [self.ALT_TAB, self.META_TAB] for a in atalhos.ACOES}
        self.funciona = True

        def gravar(acao, teclas):
            if self.funciona:
                self.kde[acao] = teclas
            return self.funciona
        for nome, falso in (("ler", self.kde.get), ("_gravar", gravar),
                            ("_servico", lambda *a: [False])):
            p = mock.patch.object(atalhos, nome, falso)
            p.start()
            self.addCleanup(p.stop)

    def test_ida_e_volta(self):
        original = dict(self.kde)
        atalhos.liberar()
        self.assertEqual(self.kde["Walk Through Windows"], [self.META_TAB])
        self.assertTrue(atalhos.SALVOS.exists() and atalhos.LOGIN.exists())
        atalhos.liberar()  # repetir não pode trocar o original pelo alterado
        self.assertTrue(atalhos.restaurar())
        self.assertEqual(self.kde, original)
        self.assertFalse(atalhos.SALVOS.exists() or atalhos.LOGIN.exists())

    def test_falha_ao_devolver_nao_esquece_o_original(self):
        original = dict(self.kde)
        atalhos.liberar()
        self.funciona = False
        self.assertFalse(atalhos.restaurar())
        self.assertTrue(atalhos.SALVOS.exists())
        self.funciona = True
        self.assertTrue(atalhos.restaurar())
        self.assertEqual(self.kde, original)

    def test_sequencia_malformada_nao_sai_daqui(self):
        for ruim in ([[1]], [[1, 0, 0]], [["1", 0, 0, 0]], [1], None):
            self.assertFalse(atalhos._validas(ruim))

    def test_so_ocupa_o_super_tab_se_estiver_livre(self):
        meta = self.META_TAB[0]
        self.assertEqual(atalhos.sem_alt_tab([self.ALT_TAB], meta, True), [self.META_TAB])
        self.assertEqual(atalhos.sem_alt_tab([self.ALT_TAB], meta, False), [])


class Titulo(unittest.TestCase):
    """Um programa mínimo: cabeçalho ELF, uma instrução que usa o título e os textos."""
    TEXTO, AJUDA = b"Xwayland on :%s%s", b"-geometry WxH          set Xwayland window size when rootful\n"

    def programa(self, texto=TEXTO):
        cabeca = bytearray(64 + 56)
        cabeca[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<H", cabeca, 18, 62)
        struct.pack_into("<Q", cabeca, 32, 64)
        struct.pack_into("<HH", cabeca, 54, 56, 1)
        inicio = len(cabeca) + 7 + 1
        codigo = b"\x48\x8d\x15" + struct.pack("<i", 1)
        corpo = codigo + b"\0" + texto + b"\0" + self.AJUDA + b"\0fim"
        struct.pack_into("<IIQQQQ", cabeca, 64, 1, 5, 0, 0x1000, 0, len(cabeca) + len(corpo))
        self.assertEqual(corpo[8:8 + len(texto)], texto)
        return bytes(cabeca) + corpo, inicio

    def titulo(self, texto):
        antes, inicio = self.programa()
        novo = sessao.com_titulo(antes, texto)
        self.assertEqual(len(novo), len(antes))
        # O texto original e o fim da ajuda são usados por outras partes do Xwayland.
        self.assertEqual(novo[inicio:inicio + 18], self.TEXTO + b"\0")
        self.assertTrue(novo.endswith(self.AJUDA[-12:] + b"\0fim"))
        alvo = inicio - 1 + struct.unpack_from("<i", novo, inicio - 5)[0]
        return novo[alvo:].split(b"\0")[0].decode()

    def test_a_instrucao_aponta_para_o_titulo_novo(self):
        self.assertEqual(self.titulo("Empresa for Linux"), "Empresa for Linux")
        self.assertEqual(self.titulo("a" * 40), "a" * 40)

    def test_corta_sem_quebrar_acentos(self):
        self.assertEqual(self.titulo("ã" * 40), "ã" * 24)

    def test_porcento_nao_vira_formato(self):
        self.assertEqual(self.titulo("100%s"), "100s")

    def test_programa_desconhecido(self):
        self.assertIsNone(sessao.com_titulo(b"outra coisa", "WinThor"))
        self.assertIsNone(sessao.com_titulo(self.programa(b"Outra versao")[0], "WinThor"))


class Troca(unittest.TestCase):
    MENU = (1, "WinThor - Sistema de Gestão", False)
    A, B = (2, "336 - Alterar", False), (3, "316 - Digitar", False)

    def lista(self, janelas, donas=None):
        return candidatas(janelas, donas or {})

    def test_comeca_na_proxima_rotina(self):
        self.assertEqual(self.lista([self.A, self.B, self.MENU]), ([2, 3], 1))

    def test_do_menu_volta_para_a_ultima(self):
        self.assertEqual(self.lista([self.MENU, self.A, self.B]), ([2, 3], 0))

    def test_dialogo_conta_como_a_rotina_que_o_abriu(self):
        d = (9, "Deseja salvar?", False)
        self.assertEqual(self.lista([d, self.A, self.B], {9: 2}), ([2, 3], 1))

    def test_rotina_aberta_por_outra_janela_continua_na_lista(self):
        self.assertEqual(self.lista([self.A, self.B, self.MENU], {2: 1, 3: 2}), ([2, 3], 1))

    def test_minimizadas_no_fim_e_casos_vazios(self):
        self.assertEqual(self.lista([(2, "336 - A", True), self.B]), ([3, 2], 1))
        self.assertEqual(self.lista([(2, "336 - A", True), self.MENU]), ([2], 0))
        self.assertEqual(self.lista([self.MENU]), ([], 0))


class Unidades(unittest.TestCase):
    def test_ida_e_volta(self):
        texto = (unidades.CABECALHO_UNIDADES + "[Drive C]\nPath=/home/maria/Público\n"
                 "Label=Público\nType=hd\nReadOnly=1\n")
        unidades.UNIDADES.parent.mkdir(exist_ok=True)
        unidades.UNIDADES.write_text(texto, encoding="utf-8")
        unidades.gravar_unidades(*unidades.ler_unidades())
        self.assertEqual(unidades.UNIDADES.read_text(encoding="utf-8"), texto)


class Titulos(unittest.TestCase):
    def test_acentos(self):
        for dados in ("Gestão".encode(), "Gestão".encode("latin-1"), "GestÃ£o".encode()):
            self.assertEqual(x11.texto_x11(dados), "Gestão")


if __name__ == "__main__":
    unittest.main()
