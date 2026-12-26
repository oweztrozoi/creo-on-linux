#!/usr/bin/env bash
# Sets up PTC Creo Parametric 13 on Linux with Wine. Run without arguments for help.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE="${CREO_BASE:-$HOME/.local/share/creo13}"
WORK="${CREO_WORKDIR:-$(xdg-user-dir DOCUMENTS 2>/dev/null || echo "$HOME")/Creo}"
BIN="$HOME/.local/bin"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
PATH="$PATH:/usr/sbin:/sbin"  # ldconfig is there on Debian

die() { echo "$1" >&2; exit 1; }
ask() { local a=""; read -rp "$1 " a || true; printf '%s' "$a"; }
# Yes/no question: confirm "TEXT" [y|n], the second value is the default. --yes answers yes, without a terminal it means no
confirm() {
    local a="" default="${2:-y}"
    [ -z "$YES" ] || return 0
    [ -t 0 ] || return 1
    if [ "$default" = y ]; then a="$(ask "$1 [Y/n]")"; else a="$(ask "$1 [y/N]")"; fi
    [[ "${a:-$default}" =~ ^[yY] ]]
}
YES=""; args=()
for a in "$@"; do if [ "$a" = --yes ]; then YES=1; else args+=("$a"); fi; done
set -- "${args[@]}"

usage() {
    echo "Usage:
  ./install.sh CREO.zip       install Creo (MED-100WIN-CD-500_13-…_Win64.zip from PTC)
  ./install.sh --mcp          let an AI control Creo: MCP server creo-mcp
  ./install.sh --tutor        let an AI teach you Creo: MCP server creo-tutor
  ./install.sh --mcp --tutor  both
More:
  --live-simulation           set up Live Simulation (NVIDIA card, .NET by Microsoft)
  --setup                     open the PTC installer again (add modules)
  --pdf [COMMAND]             choose the program for PDFs from Creo
  --desktop                   renew launcher, settings and menu entry
  --creoson [JAVA.zip CREOSON.zip]   set up the JSON interface, downloads the files if none are given
  --uninstall                 remove everything again, except your own files
  --yes                       answer yes to all downloads, to registering in Claude Code and, with
                              --live-simulation, to Microsoft's license terms (for use without a terminal)"
}

need() { command -v "$1" >/dev/null || die "Missing: $1 (package: $2)"; }

# Removes everything that this script has set up, but no files of the user
uninstall() {
    local p f found size="" server="$BASE/wine/bin/wineserver" skill="$HOME/.claude/skills/creo"
    case "$(readlink -m "$BASE")" in /|/home|"$(readlink -m "$HOME")") die "CREO_BASE points to $BASE. This folder is not deleted." ;; esac
    case "$(readlink -m "$WORK")/" in "$(readlink -m "$BASE")"/*) die "Your Creo files are in $WORK, inside the folder to delete. Move them somewhere else first." ;; esac
    if pgrep -x xtop.exe >/dev/null; then die "Creo is still running. Please save your work and close it first."; fi
    [ ! -d "$BASE" ] || size=" ($(du -sh "$BASE" 2>/dev/null | cut -f1))"
    echo "
This removes:
  $BASE$size
    Creo itself with its Wine environment, settings and license file, Creoson, Java, learning progress
  $BIN: creo, creo-open, creo-workarea, creo-window, creo-wine, creoson, creo-pdf, creo-check, creo-mcp, creo-tutor
  the menu entry, its icons and the file types
  the servers and the skill for Creo in Claude Code

This stays:
  $WORK
    your files, also config.pro and the practice parts
  packages such as wine, PDFCraft, and winetricks' downloads in ~/.cache/winetricks

To install Creo again you need PTC's installer, your product code and your PTC account."
    # Models that were saved inside of the Wine environment
    found="$(find "$BASE/prefix/drive_c" \( -path '*/Program Files*' -o -path '*/ProgramData' -o -path '*/windows' -o -path '*/AppData' \) -prune -o -type f \
        -regextype posix-extended -iregex '.*\.(prt|asm|drw|frm|sec|stp|step|stl|igs|iges|pdf|dxf)(\.[0-9]+)?' -print 2>/dev/null || true)"
    if [ -n "$found" ]; then
        echo "
WARNING: these files are inside of the Wine environment and would be deleted, too:
$(head -20 <<< "$found")$([ "$(wc -l <<< "$found")" -le 20 ] || printf '\n... %s files in total' "$(wc -l <<< "$found")")"
        [ -z "$YES" ] || die "
Nothing was removed. Move these files somewhere else first, or run it without --yes and confirm."
    fi
    echo
    confirm "Remove it?" n || die "Canceled, nothing removed."

    if command -v claude >/dev/null; then
        for p in creo:creo-mcp creo-tutor:creo-tutor; do
            # only if the entry with this name belongs to this script
            if claude mcp get "${p%%:*}" 2>/dev/null | grep -F "$BIN/${p#*:}" >/dev/null; then claude mcp remove -s user "${p%%:*}" || true; fi
        done
    fi
    if grep -qx 'name: creo' "$skill/SKILL.md" 2>/dev/null; then rm -r "$skill"; fi
    [ ! -x "$BIN/creoson" ] || "$BIN/creoson" stop >/dev/null 2>&1 || true
    [ ! -x "$server" ] || WINEPREFIX="$BASE/prefix" "$server" -k 2>/dev/null || true
    for f in creo creo-open creo-workarea creo-window creo-wine creoson creo-pdf creo-check creo-mcp creo-tutor; do rm -f "$BIN/$f"; done
    rm -f "$DATA/applications/creo-parametric.desktop" "$DATA/mime/packages/creo-mime.xml" "$DATA"/icons/hicolor/*/apps/creo-parametric.png
    [ ! -d "$BASE" ] || { chmod -R u+w "$BASE" 2>/dev/null || true; rm -rf "$BASE" || true; }
    update-mime-database "$DATA/mime" >/dev/null 2>&1 || true
    update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
    command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1 || true
    [ ! -e "$BASE" ] || die "Not everything could be deleted: $BASE"
    echo "Done. Your files are still in $WORK."
}

case "${1:-}" in ""|-h|--help) usage; exit 0 ;; --uninstall) uninstall; exit 0 ;; esac
need wine wine
need python3 python3

export WINEPREFIX="$BASE/prefix" WINEARCH=win64 WINEDEBUG=-all
export WINEDLLOVERRIDES="winemenubuilder.exe=d"
# Wine variant with the functions that Creo's built-in browser needs
[ -n "${CREO_WINE_BIN:-}" ] || python3 "$HERE/creo-wine" "$BASE/wine" || true
WINEBIN="${CREO_WINE_BIN:-$BASE/wine/bin}"
[ -x "$WINEBIN/wine" ] && export PATH="$WINEBIN:$PATH"
WINESERVER="$(command -v wineserver || echo /usr/lib/x86_64-linux-gnu/wine/wineserver)"

reg() { wine reg add "$1" /v "$2" /t "$3" /d "$4" /f >/dev/null; }

prefix() {
    mkdir -p "$BASE/logs" "$WORK"
    [ -e "$WINEPREFIX/system.reg" ] || { echo "Creating the Wine environment …"; wineboot -i >/dev/null 2>&1; "$WINESERVER" -w; }

    # Wine's user folders must not point to the real ones, only Documents -> $WORK
    local u="$WINEPREFIX/drive_c/users/$USER" d
    for d in Desktop Documents Downloads Music Pictures Videos; do
        [ -L "$u/$d" ] && rm "$u/$d"
        [ -e "$u/$d" ] || mkdir -p "$u/$d"
    done
    if [ ! -L "$u/Documents" ] && rmdir "$u/Documents" 2>/dev/null; then ln -s "$WORK" "$u/Documents"; fi

    echo "Applying Wine settings …"
    wine winecfg /v win11 >/dev/null 2>&1 || true
    # Creo checks that the Windows service "Workstation" is running; Wine does not have it
    local s='HKLM\System\CurrentControlSet\Services\LanmanWorkstation'
    wine sc create LanmanWorkstation binPath= 'C:\windows\system32\wuauserv.exe' type= own start= auto DisplayName= Workstation >/dev/null 2>&1 || true
    reg "$s" ImagePath REG_SZ 'C:\windows\system32\wuauserv.exe'
    # Take the scaling from the desktop
    local dpi; dpi="$(xrdb -query 2>/dev/null | awk '/Xft.dpi/{print int($2)}' || true)"
    reg 'HKCU\Control Panel\Desktop' LogPixels REG_DWORD "${dpi:-96}"
    "$WINESERVER" -w
}

# Fixes that an existing installation gets too (./install.sh --desktop)
fixes() {
    [ -e "$WINEPREFIX/system.reg" ] || return 0
    local x='HKCU\Software\Wine\AppDefaults\xtop.exe\X11 Driver'
    # Creo draws its own title bar
    reg "$x" Decorated REG_SZ N
    # Draw directly: from Wine's buffer, Creo paints over the browser when switching tabs
    reg "$x" ClientSideGraphics REG_SZ N
    # Microsoft's OpenMP (ships with Creo) instead of Wine's own, otherwise Generative Design hangs
    reg 'HKCU\Software\Wine\DllOverrides' vcomp140 REG_SZ native,builtin
    "$WINESERVER" -w
}

setup() {
    local exe="$BASE/setup/setup.exe"
    [ -e "$exe" ] || die "No unpacked installer in $BASE/setup"
    echo '
The PTC installer opens. Please do this yourself:
  1. "Install new software" -> Next, read and accept the agreements
  2. Expand the node-locked license section, enter your product code,
     install the licensing and sign in with your PTC account
  3. Next. Only for the AI servers: "Customize" -> tick the Java object toolkit
     among the API toolkits (also possible later with ./install.sh --setup)
  4. Install, then Finish
Warnings about Simulation Live, Generative Topology and Render Studio are normal.
'
    (cd "$BASE" && wine "$exe" >"$BASE/logs/setup.log" 2>&1) || true
    "$WINESERVER" -k || true
}

desktop() {
    install -Dm755 "$HERE/creo" "$BIN/creo"
    install -Dm755 "$HERE/creo-open" "$BIN/creo-open"
    install -Dm755 "$HERE/creo-workarea" "$BIN/creo-workarea"
    install -Dm755 "$HERE/creo-window" "$BIN/creo-window"
    install -Dm755 "$HERE/creo-wine" "$BIN/creo-wine"
    install -Dm755 "$HERE/creoson" "$BIN/creoson"
    install -Dm755 "$HERE/creo-pdf" "$BIN/creo-pdf"
    install -Dm755 "$HERE/creo-check" "$BIN/creo-check"
    mkdir -p "$BASE/tests" "$BASE/tools"
    cp "$HERE"/tests/*.py "$HERE"/tests/*.tsv "$BASE/tests/"; cp "$HERE/tools/creo-click.py" "$BASE/tools/"
    if command -v cc >/dev/null; then
        cc -shared -fPIC -O2 -o "$BASE/creo-ports.so" "$HERE/creo-ports.c" -ldl
    else
        echo "Note: no C compiler found. Creo will start much slower, and the browser and 3D view may stay blank." >&2
    fi
    fixes
    mkdir -p "$WORK"
    [ -e "$WORK/config.pro" ] || install -m644 "$HERE/config/config.pro" "$WORK/config.pro"
    grep -qi '^acrobat_reader' "$WORK/config.pro" || printf '\nacrobat_reader C:\\windows\\system32\\winebrowser.exe\n' >> "$WORK/config.pro"

    install -Dm644 "$HERE/desktop/creo-parametric.desktop" "$DATA/applications/creo-parametric.desktop"
    sed -i "s|^Exec=creo|Exec=$BIN/creo|" "$DATA/applications/creo-parametric.desktop"
    install -Dm644 "$HERE/desktop/creo-mime.xml" "$DATA/mime/packages/creo-mime.xml"
    # Take the icon from the local installation (it belongs to PTC and is therefore not in this repo)
    local ico tmp; ico="$(find "$WINEPREFIX/drive_c/Program Files/PTC" -path '*install/nt/parametric.ico' 2>/dev/null | head -1 || true)"
    if [ -n "$ico" ] && command -v convert >/dev/null; then
        tmp="$(mktemp -d)"; convert "$ico" "$tmp/i.png"
        ico="$(identify -format '%w %d/%f\n' "$tmp"/*.png | sort -rn | head -1 | cut -d' ' -f2-)"
        for s in 256 128 64 48 32; do
            mkdir -p "$DATA/icons/hicolor/${s}x$s/apps"
            convert "$ico" -resize "${s}x$s" "$DATA/icons/hicolor/${s}x$s/apps/creo-parametric.png"
        done
        rm -rf "$tmp"
    fi
    update-mime-database "$DATA/mime" >/dev/null 2>&1 || true
    update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
    command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1 || true
    echo "Done. Creo is in your app menu, files go to $WORK."
}

# Program for PDFs from Creo: detect PDFCraft, install it or take your own command
pdf() {
    local d choice="" cmd="" default_app
    reg 'HKCU\Software\Wine\WineBrowser' Browsers REG_SZ "$BIN/creo-pdf,xdg-open"
    if [ -n "${1:-}" ]; then "$BIN/creo-pdf" --program "$1"; echo "PDFs from Creo now open with: $1"; return; fi
    for d in "$DATA/applications" "$DATA/flatpak/exports/share/applications" /var/lib/flatpak/exports/share/applications \
             /usr/local/share/applications /usr/share/applications; do
        d="$(ls "$d"/*pdfcraft*.desktop 2>/dev/null | head -1)" && [ -n "$d" ] && break
    done
    default_app="$(xdg-mime query default application/pdf 2>/dev/null || true)"
    if [ -n "$d" ]; then
        if [ "$default_app" = "$(basename "$d")" ]; then
            "$BIN/creo-pdf" --program ""; echo "PDFs from Creo open with PDFCraft (system default)."; return
        fi
        if [ ! -t 0 ] || confirm "PDFCraft found. Open PDFs from Creo with it?"; then "$BIN/creo-pdf" --program "gio launch $d"; return; fi
    fi
    [ -t 0 ] && [ -z "$YES" ] || return 0
    echo "
Which program should open PDFs from Creo?
  1  system default (${default_app:-none set})
  2  install PDFCraft (free software, Flatpak from github.com/storytold/pdfcraft, about 110 MB)
  3  enter a program"
    choice="$(ask "Choice [1]:")"
    case "$choice" in
        2) pdfcraft && cmd="gio launch $DATA/flatpak/exports/share/applications/ai.storyteller.pdfcraft.desktop" ;;
        3) cmd="$(ask "Command or path:")" ;;
    esac
    "$BIN/creo-pdf" --program "$cmd"
}

pdfcraft() {
    need flatpak flatpak; need curl curl
    local url file tmp
    url="$(curl -fsSL https://api.github.com/repos/storytold/pdfcraft/releases/latest \
        | grep -o "https://[^\"]*linux-$(uname -m)\.flatpak\"" | tr -d '"' | head -1)"
    [ -n "$url" ] || { echo "No matching PDFCraft package found." >&2; return 1; }
    tmp="$(mktemp -d)"; file="$tmp/$(basename "$url")"
    curl -fL -o "$file" "$url" && curl -fsSL -o "$tmp/sums" "${url%/*}/SHA256SUMS.txt" \
        && (cd "$tmp" && grep -F "$(basename "$url")" sums | grep -v '\.asc' | sha256sum -c -) \
        && flatpak install --user -y "$file"
    local rc=$?; rm -rf "$tmp"; return $rc
}

# Downloads a file and verifies its checksum: fetch URL SHA256 TARGET
fetch() {
    [ -e "$3" ] || { curl -fL --progress-bar -o "$3.part" "$1" && mv "$3.part" "$3"; } || die "Download failed: $1"
    echo "$2  $3" | sha256sum -c --quiet - || { rm -f "$3"; die "Checksum mismatch: $1"; }
}

# Creoson and Java for Windows: from your own files, or downloaded after asking
creoson() {
    need unzip unzip
    local java="${1:-}" server="${2:-}" d="$BASE/downloads" fetched=""
    if [ -z "$java$server" ]; then
        [ -t 0 ] || [ -n "$YES" ] || die "Creoson and Java are missing. Add --yes to download them, or run: ./install.sh --creoson JAVA25_WINDOWS.zip CREOSON.zip"
        need curl curl
        echo "
Two free programs are downloaded to $BASE to connect to Creo:
  Creoson 3.0.2 (MIT license), github.com/SimplifiedLogic/creoson, 19 MB
  Amazon Corretto 25, Java for Windows (GPLv2 with Classpath Exception), corretto.aws, 222 MB"
        confirm "Download?" || die "Canceled, nothing changed."
        mkdir -p "$d"; java="$d/corretto-25-windows.zip"; server="$d/creoson-3.0.2.zip"; fetched=1
        fetch https://github.com/SimplifiedLogic/creoson/releases/download/v3.0.2/CreosonServer-3.0.2-win64.zip \
            133f1ef05acf736f186f67fba5af43121a263e3e3d307a70ea94a5fa688ce1b2 "$server"
        fetch https://corretto.aws/downloads/resources/25.0.5.1.2/amazon-corretto-25.0.5.1.2-windows-x64-jdk.zip \
            7536e55e8cd5f43ad2f91ece72255afb55cd1d467406c3019c49f518675ce24f "$java"
    fi
    [ -e "$java" ] && [ -e "$server" ] || die "File not found: $java $server"
    rm -rf "$BASE/java" "$BASE/creoson"; mkdir -p "$BASE/java" "$BASE/creoson"
    unzip -q "$java" -d "$BASE/java"; unzip -q "$server" -d "$BASE/creoson"
    ls "$BASE"/java/jdk*/bin/java.exe "$BASE/creoson/jshellnative.dll" >/dev/null || die "java.exe or jshellnative.dll is missing in the files."
    [ -z "$fetched" ] || rm -f "$java" "$server"
    install -Dm755 "$HERE/creoson" "$BIN/creoson"
    echo "Creoson is set up. To start it by hand: first Creo, then creoson"
}

# Live Simulation (Ansys): needs CUDA and the real .NET Framework, with Wine Mono Creo hangs
live() {
    need winetricks winetricks; need curl curl
    [ -e "$WINEPREFIX/system.reg" ] || die "Install Creo first."
    if pgrep -x xtop.exe >/dev/null; then die "Please close Creo first."; fi
    ldconfig -p | grep -F 'libcuda.so.1 ' >/dev/null || die "No CUDA library found. You need an NVIDIA card with NVIDIA's own driver."

    local sys="$WINEPREFIX/drive_c/windows/system32" loader
    if [ ! -e "$WINEPREFIX/drive_c/windows/dotnet48.installed.workaround" ]; then
        echo "
Live Simulation needs Microsoft's .NET Framework 4.8. winetricks downloads it from Microsoft and
installs it without further questions. Microsoft's license terms for .NET apply, they require a
Windows license. This takes about 5 minutes.
"
        confirm "Accept the terms and install?" n || die "Canceled, nothing changed."
        # winetricks only recognizes the Wine binary itself, not the start script
        loader="$(dirname "$(readlink -f "$WINESERVER")")/wine"
        [ -x "$loader" ] || loader="$(command -v wine)"
        echo "Installing .NET Framework 4.8 …"
        WINE="$loader" WINESERVER="$WINESERVER" winetricks -q dotnet48 >"$BASE/logs/dotnet48.log" 2>&1 \
            || die "Failed, see $BASE/logs/dotnet48.log"
    fi
    # winetricks switches to Windows 7
    wine winecfg /v win11 >/dev/null 2>&1 || true

    # CUDA bridge: passes calls to nvcuda.dll on to the Linux driver
    local v=nvidia-libs-v1.0.5 archive="$BASE/downloads/nvidia-libs-v1.0.5.tar.xz"
    mkdir -p "$BASE/downloads" "$BASE/nvidia"
    fetch "https://github.com/SveSop/nvidia-libs/releases/download/v1.0.5/$v.tar.xz" \
        17d4fdfc59bdad4e8425fbd75df1f2828b8e7d6f1ef6434881be47447f78f8de "$archive"
    tar -xf "$archive" -C "$BASE/nvidia"
    ln -sfn "$BASE/nvidia/$v/x64/nvcuda.dll" "$sys/nvcuda.dll"
    reg 'HKCU\Software\Wine\DllOverrides' nvcuda REG_SZ native
    rm -f "$BASE/parts/simulation.prt.1"  # is built again, now with a study

    # Microsoft's Visual C++ runtime (ships with Creo) instead of Wine's own, which crashes when
    # .NET catches a C++ exception, and that happens in every Live Simulation run
    local d x='HKCU\Software\Wine\AppDefaults\xtop.exe\DllOverrides'
    for d in vcruntime140 vcruntime140_1; do reg "$x" "$d" REG_SZ native,builtin; done
    # Do not start the .NET compile service every time Creo starts
    for d in 32 64; do reg "HKLM\\System\\CurrentControlSet\\Services\\clr_optimization_v4.0.30319_$d" Start REG_DWORD 3; done
    "$WINESERVER" -w
    desktop
    echo "Live Simulation is set up: open a part with a material in Creo, then the Live Simulation tab."
}

# MCP servers: creo-mcp controls Creo, creo-tutor teaches it right on the screen
# Usage: ai creo-mcp | ai creo-tutor | ai creo-mcp creo-tutor
ai() {
    local jdk jar p missing="" skills="$HOME/.claude/skills"
    [ -e "$WINEPREFIX/system.reg" ] || die "Install Creo first."
    need tesseract tesseract-ocr; need xwininfo x11-utils
    python3 -c 'import PyQt6.QtWidgets' 2>/dev/null || missing="$missing python3-pyqt6"
    python3 -c 'import PIL' 2>/dev/null || missing="$missing python3-pil"
    [ -z "$missing" ] || die "Missing:$missing"
    if pgrep -x xtop.exe >/dev/null; then die "Creo is still running. Please close it first."; fi
    jar="$(ls -d "$WINEPREFIX/drive_c/Program Files/PTC/"Creo*/"Common Files/text/java/pfcasync.jar" 2>/dev/null | tail -1 || true)"
    [ -n "$jar" ] || die "The Java object toolkit is missing. ./install.sh --setup opens the PTC installer: choose to customize the application and tick the Java object toolkit."
    ls "$BASE"/creoson/CreosonServer*.jar "$BASE"/java/jdk*/bin/javac.exe >/dev/null 2>&1 || creoson
    jdk="$(ls -d "$BASE"/java/jdk*/bin/javac.exe | tail -1)"
    mkdir -p "$BASE/mcp/classes" "$BASE/tests" "$BASE/tools"
    install -m755 "$HERE/mcp/creo-mcp" "$HERE/mcp/creo-tutor" "$BASE/mcp/"
    install -m644 "$HERE"/mcp/*.py "$HERE/mcp/lessons.json" "$HERE/mcp/CreoPointer.java" "$BASE/mcp/"
    cp "$HERE"/tests/*.py "$HERE"/tests/*.tsv "$BASE/tests/"; cp "$HERE/tools/creo-click.py" "$BASE/tools/"
    install -Dm755 "$HERE/creo-check" "$BIN/creo-check"
    echo "Compiling the link to the 3D model …"
    wine "$jdk" -encoding UTF-8 -cp "$(winepath -w "$jar" 2>/dev/null)" -d "$(winepath -w "$BASE/mcp/classes" 2>/dev/null)" "$(winepath -w "$BASE/mcp/CreoPointer.java" 2>/dev/null)" \
        2> >(grep -v 'process group affinity' >&2)
    "$WINESERVER" -w
    mkdir -p "$BIN"
    for p in "$@"; do ln -sfn "$BASE/mcp/$p" "$BIN/$p"; done
    if command -v claude >/dev/null && confirm "Claude Code found. Register the servers and the Creo skill there now?"; then
        for p in "$@"; do claude mcp add -s user "$(name "$p")" -- "$BIN/$p" || true; done
        mkdir -p "$skills"; cp -r "$HERE/skills/creo" "$skills/"
    fi
    if [ -n "${DISPLAY:-}" ]; then
        echo "
Creo now starts once and builds the parts for practicing and testing. This takes about 3 minutes, please do not use Creo meanwhile."
        "$BIN/creo-check" --parts || echo "This is tried again when a part is needed." >&2
    fi
    echo "
Done. How to connect it:
  Claude Code:"
    for p in "$@"; do echo "    claude mcp add -s user $(name "$p") -- $BIN/$p"; done
    echo "  Other programs (JSON, section mcpServers):"
    for p in "$@"; do echo "    \"$(name "$p")\": {\"command\": \"$BIN/$p\", \"args\": []}"; done
    echo "  The skill in $HERE/skills/creo explains to an AI how to use the servers well."
}
name() { case "$1" in creo-mcp) echo creo ;; *) echo "$1" ;; esac; }

ask_ai() {
    [ -t 0 ] && [ -z "$YES" ] || return 0
    echo "
Should an AI (e.g. Claude) be able to work with Creo? Also possible later with --mcp and --tutor.
  1  no
  2  control: open, change, check and export models
  3  tutor: shows you on screen where to click (18 lessons)
  4  both"
    case "$(ask "Choice [1]:")" in
        2) ai creo-mcp ;;
        3) ai creo-tutor ;;
        4) ai creo-mcp creo-tutor ;;
    esac
}

case "$1" in
    --desktop) desktop; pdf ;;
    --pdf) pdf "${2:-}" ;;
    --setup) setup ;;
    --mcp|--tutor)
        server=()
        for a in "$@"; do
            case "$a" in
                --mcp) server+=(creo-mcp) ;;
                --tutor) server+=(creo-tutor) ;;
                *) usage; exit 1 ;;
            esac
        done
        ai "${server[@]}" ;;
    --creoson) creoson "${2:-}" "${3:-}" ;;
    --live-simulation) live ;;
    *.zip)
        need unzip unzip
        [ -e "$1" ] || die "File not found: $1"
        prefix
        if [ ! -e "$BASE/setup/setup.exe" ]; then echo "Unpacking the installer …"; mkdir -p "$BASE/setup"; unzip -q "$1" -d "$BASE/setup"; fi
        setup
        ls "$WINEPREFIX"/drive_c/Program\ Files/PTC/Creo\ */Parametric/bin/parametric.exe >/dev/null 2>&1 \
            || die "Creo was not installed. Try again: ./install.sh --setup, then ./install.sh --desktop"
        desktop; pdf; ask_ai ;;
    *) usage; exit 1 ;;
esac
