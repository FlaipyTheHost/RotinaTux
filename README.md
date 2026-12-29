# RotinaTux

Cliente **não oficial** para acessar o WinThor em nuvem no Linux. Ele abre o GO-Global
AppController em uma tela própria e organiza as rotinas em uma barra de tarefas com algumas melhorias.

> Projeto independente, sem vínculo com a TOTVS ou a GraphOn. WinThor, TOTVS, GO-Global e
> AppController são marcas de seus donos, citadas só para indicar com o que o programa
> funciona. Nenhum programa deles é incluído ou redistribuído aqui.
>
> **Não abra chamado na TOTVS ou na GraphOn por problemas do RotinaTux.** Use as
> [issues](https://github.com/FlaipyTheHost/RotinaTux/issues) deste projeto. Antes de usar no
> trabalho, confirme com a TI da sua empresa.

## Por que existe

No Wayland, as janelas do GO-Global AppController podem aparecer misturadas, com partes pretas
ou borradas. Este programa abre o AppController dentro de uma tela virtual própria, com um
gerenciador de janelas e uma barra de tarefas feita para o WinThor.

## Recursos

- Tela virtual com Xephyr ou Xwayland, escolhida automaticamente conforme a escala do monitor.
- Barra de tarefas com o Menu do WinThor e o Menu da VM fixos. As rotinas podem ser
  arrastadas, renomeadas, recolhidas e fechadas.
- Alt+Tab entre as rotinas, com o Super+Tab livre para o sistema (KDE Plasma).
- Senha no cofre do sistema (KWallet, GNOME Keyring), nunca em arquivo de texto.
- Editor das pastas do Linux que o WinThor enxerga como unidades de disco.
- Assistente que verifica e instala o que falta.

## Instalação

Baixe `rotinatux-instalador.sh` na [página de versões](https://github.com/FlaipyTheHost/RotinaTux/releases) e
execute:

```bash
bash rotinatux-instalador.sh
```

Não use `sudo`: a senha de administrador é pedida só para instalar pacotes do sistema. O
programa fica em `~/.local/bin/rotinatux`.

**Fedora:** atualize o sistema e reinicie antes (`sudo dnf upgrade --refresh`). Instalar o PyQt6
com o KDE desatualizado pode atualizar só parte dele e quebrar a área de trabalho. O instalador
verifica isso e para, se for o caso.

### Cliente do GO-Global

O AppController é um programa proprietário da GraphOn e precisa ser baixado à parte. O
assistente indica de onde:

| Distribuição | Formato | De onde |
| --- | --- | --- |
| Debian, Ubuntu | `.deb` | servidor da empresa, `https://SERVIDOR:491/clients/AppController.deb` |
| Fedora, openSUSE | `.rpm` | [repositório da GraphOn, 6.3.2](https://releases.graphon.com/6.x/6.3/6.3.2.34154/) |
| Arch | não há | a GraphOn não publica pacote |

A partir da versão 6.4, a GraphOn não lista mais Red Hat entre os clientes. Clientes 6.3
continuam se conectando a servidores 6.4.

## Compatibilidade

| Distribuição | Situação |
| --- | --- |
| Fedora com Plasma (Wayland) | em uso real |
| Ubuntu 24.04 | testado sem o AppController real |
| Debian, Arch, openSUSE | nomes de pacotes conferidos, sem teste |
| Silverblue, Kinoite | instalação manual dos pacotes |

Relatos de outras distribuições são bem-vindos.

## Alt+Tab

Com a tela virtual em foco, o programa tira o Alt+Tab do alternador de janelas do Plasma, e a
tecla passa a trocar de rotina. Ao mudar de janela ou fechar a tela, o atalho volta ao
sistema. Se o Super+Tab estiver sem uso, ele troca de janela nesse intervalo.

Os atalhos originais são salvos antes da mudança. Se o computador desligar no meio, eles voltam
no próximo login ou ao abrir o RotinaTux. Para devolver na hora:

```bash
~/.local/bin/rotinatux --restaurar-atalhos
```

O Menu do WinThor e o Menu da VM não entram na troca. Eles continuam na barra.

A opção fica em **Configurações > Tela**.

## Limitações conhecidas

- Podem sobrar restos de janelas já fechadas na tela. Minimizar e restaurar a janela costuma
  limpar. Confira os valores antes de alterar um pedido.
- O AppController recebe a senha pela linha de comando, então ela fica visível na lista de
  processos do computador enquanto ele roda.
- Copiar e colar entre a tela virtual e os outros programas pode não funcionar.
- Com o Xwayland, iniciar maximizado só funciona no KDE Plasma.
- O Xwayland não tem opção para o título da janela. O programa usa uma cópia do Xwayland
  instalado, em `~/.local/state/rotinatux`, que mostra o nome escolhido. Só em x86-64.

## Remoção

```bash
~/.local/bin/rotinatux --desinstalar                  # mantém as configurações
~/.local/bin/rotinatux --desinstalar --apagar-dados   # apaga tudo
```

## Desenvolvimento

Precisa só do Python 3.9 ou mais novo. O PyQt6 é usado apenas para abrir as janelas.

```bash
python3 -m unittest discover testes   # testes
python3 construir.py                  # gera dist/
```

O mesmo código gera o mesmo instalador na mesma versão da zlib. Para conferir uma versão publicada, compare o
resultado de `sha256sum`.

| Arquivo em `src/rotinatux` | Responsabilidade |
| --- | --- |
| `sessao.py` | tela virtual, AppController e links |
| `janela_virtual.py` | ícone e tamanho inicial da tela virtual |
| `atalhos.py`, `kwin.py` | Alt+Tab e acesso ao KWin |
| `alternador.py`, `rotinas.py` | lista do Alt+Tab e ordem das rotinas |
| `barra.py`, `x11.py` | barra de tarefas e acesso à Xlib |
| `interface.py` | janela principal e configurações |
| `assistente.py`, `instalacao.py` | assistente, atalhos e remoção |
| `sistema.py` | pacotes de cada distribuição |
| `config.py`, `cofre.py`, `unidades.py` | opções, senha e unidades |

Ao relatar um problema, **não publique** prints com dados de clientes, endereços de servidor ou
senhas. O registro fica em `~/.local/state/rotinatux/registro.log` e contém o servidor e
o usuário.

## Licença

[GPL-3.0](LICENSE), a mesma família de licença do PyQt6.
