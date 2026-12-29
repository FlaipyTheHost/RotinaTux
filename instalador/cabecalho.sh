#!/usr/bin/env bash
# Instalador do RotinaTux @VERSAO@
#
# Uso: bash rotinatux-instalador.sh
#
# Este arquivo contém o programa inteiro, depois da linha __DADOS__. Esta parte só garante
# que o Python e o PyQt6 existam e abre o assistente, que cuida do resto.
set -u

TITULO="RotinaTux"
SOMA="@SOMA@"

janela() { [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v "$1" >/dev/null; }

avisar() {
    echo "$1" >&2
    if [ ! -t 2 ]; then
        if janela kdialog; then kdialog --title "$TITULO" --error "$1"
        elif janela zenity; then zenity --title="$TITULO" --error --no-markup --text="$1"
        fi
    fi
}

perguntar() {
    if [ -t 0 ]; then
        local r
        read -r -p "$1 [s/N] " r
        [[ $r =~ ^[sSyY] ]]
    elif janela kdialog; then kdialog --title "$TITULO" --yesno "$1"
    elif janela zenity; then zenity --title="$TITULO" --question --no-markup --text="$1"
    else return 1
    fi
}

como_admin() {
    if [ -t 0 ] && command -v sudo >/dev/null; then sudo "$@"
    elif command -v pkexec >/dev/null; then pkexec "$@"
    else return 127
    fi
}

tem_pyqt() { python3 -c "import PyQt6.QtWidgets" 2>/dev/null; }

instalar_pyqt() {
    local cmd
    if [ -e /run/ostree-booted ]; then
        avisar "Este sistema é imutável. Instale antes o PyQt6, o Xephyr e o Openbox com: rpm-ostree install python3-pyqt6 xorg-x11-server-Xephyr openbox"
        return 1
    elif command -v dnf >/dev/null; then
        # Instalar o PyQt6 com o Qt ou o KDE desatualizados atualiza só parte deles e pode
        # quebrar a área de trabalho. O código 100 do dnf significa "há atualizações".
        dnf -q check-upgrade 'qt6-*' 'kf6-*' >/dev/null 2>&1
        if [ $? -eq 100 ]; then
            avisar "Há atualizações pendentes do Qt ou do KDE. Atualize o sistema e reinicie antes de instalar: sudo dnf upgrade --refresh"
            return 1
        fi
        cmd=(dnf install -y python3-pyqt6)
    elif command -v apt-get >/dev/null; then
        cmd=(sh -c "apt-get update && apt-get install -y python3-pyqt6 libxcb-cursor0")
    elif command -v pacman >/dev/null; then
        cmd=(pacman -S --needed --noconfirm python-pyqt6)
    elif command -v zypper >/dev/null; then
        cmd=(zypper --non-interactive install python3-PyQt6)
    else
        avisar "Distribuição não reconhecida. Instale o PyQt6 e execute este arquivo de novo."
        return 1
    fi
    perguntar "Falta o PyQt6, usado nas janelas do programa. Instalar agora? Será executado: ${cmd[*]}" || return 1
    como_admin "${cmd[@]}"
}

if [ "$(id -u)" -eq 0 ]; then
    avisar "Execute sem sudo. A senha de administrador é pedida só quando for preciso."
    exit 1
fi
if [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
    avisar "Execute dentro da sua sessão gráfica."
    exit 1
fi
if ! python3 -c "import sys; sys.exit(sys.version_info < (3, 9))" 2>/dev/null; then
    avisar "É preciso ter o Python 3.9 ou mais novo."
    exit 1
fi
if ! tem_pyqt; then
    instalar_pyqt && tem_pyqt || { avisar "O PyQt6 não foi instalado. Nada foi alterado pelo instalador do programa."; exit 1; }
fi

PASTA=$(mktemp -d) || exit 1
trap 'rm -rf "$PASTA"' EXIT
PROGRAMA="$PASTA/rotinatux"
sed '1,/^__DADOS__$/d' "$0" | base64 -d > "$PROGRAMA" 2>/dev/null
if [ "$(sha256sum < "$PROGRAMA" | cut -d' ' -f1)" != "$SOMA" ]; then
    avisar "O instalador está incompleto ou foi alterado. Baixe o arquivo de novo."
    exit 1
fi
chmod +x "$PROGRAMA"
python3 "$PROGRAMA" --assistente
exit $?
__DADOS__
