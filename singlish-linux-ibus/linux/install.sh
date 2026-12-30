#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
INSTALL_DIR="${HOME}/.local/share/ibus-singlish"
COMPONENT_XML="/usr/share/ibus/component/singlish.xml"
GTK_CSS="${HOME}/.config/gtk-3.0/gtk.css"
INSTALL_CSS=true

for arg in "$@"; do
    case "${arg}" in
        --no-css) INSTALL_CSS=false ;;
        *) echo "Unknown option: ${arg}" >&2; exit 1 ;;
    esac
done

check_deps() {
    local missing=()
    command -v cargo >/dev/null 2>&1 || missing+=("cargo/rustc")
    command -v python3 >/dev/null 2>&1 || missing+=("python3")
    command -v ibus >/dev/null 2>&1 || missing+=("ibus")
    python3 -c "import gi; gi.require_version('IBus', '1.0'); from gi.repository import IBus" >/dev/null 2>&1 || missing+=("IBus GObject bindings (gir1.2-ibus-1.0 / python3-gi)")

    if [[ ${#missing[@]} -gt 0 ]]; then
        echo "Missing dependencies: ${missing[*]}" >&2
        if command -v apt >/dev/null 2>&1; then
            echo "Install with: sudo apt install ibus gir1.2-ibus-1.0 python3-gi cargo rustc fonts-noto-core" >&2
        elif command -v dnf >/dev/null 2>&1; then
            echo "Install with: sudo dnf install ibus python3-gobject cargo rust google-noto-sans-sinhala-ui-fonts" >&2
        elif command -v pacman >/dev/null 2>&1; then
            echo "Install with: sudo pacman -S ibus python-gobject rust noto-fonts" >&2
        elif command -v zypper >/dev/null 2>&1; then
            echo "Install with: sudo zypper install ibus python3-gobject cargo rust noto-sans-sinhala-fonts" >&2
        fi
        exit 1
    fi
}

install_gtk_css() {
    mkdir -p "$(dirname "${GTK_CSS}")"
    touch "${GTK_CSS}"
    # Remove any previous Singlish CSS block cleanly before appending.
    python3 - "${GTK_CSS}" "${SCRIPT_DIR}/gtk-theme.css" << 'PY'
import re, sys
from pathlib import Path

css_path = Path(sys.argv[1])
theme = Path(sys.argv[2]).read_text(encoding="utf-8")
existing = css_path.read_text(encoding="utf-8")
cleaned = re.sub(
    r"\n?/\* BEGIN SINGLISH IBUS CSS \*/.*?/\* END SINGLISH IBUS CSS \*/\n?",
    "\n",
    existing,
    flags=re.DOTALL,
)
css_path.write_text(cleaned.rstrip() + "\n\n" + theme.strip() + "\n", encoding="utf-8")
PY
    echo "   GTK3 popup theme installed to ${GTK_CSS} (Noto Sans Sinhala UI)."
}

echo "1) Checking dependencies..."
check_deps

echo "2) Building Rust core (libliyamu.so)..."
(cd "${REPO_ROOT}" && cargo build --release -p liyamu-ffi)

echo "3) Installing engine files to ${INSTALL_DIR}..."
mkdir -p "${INSTALL_DIR}"
install -m 755 "${SCRIPT_DIR}/ibus_singlish.py" "${INSTALL_DIR}/ibus_singlish.py"
install -m 755 "${REPO_ROOT}/target/release/libliyamu.so" "${INSTALL_DIR}/libliyamu.so"

echo "4) Registering IBus component at ${COMPONENT_XML} (requires sudo)..."
TMP_XML="$(mktemp)"
sed "s|@INSTALL_DIR@|${INSTALL_DIR}|g" "${SCRIPT_DIR}/singlish.xml.in" > "${TMP_XML}"
sudo install -m 644 "${TMP_XML}" "${COMPONENT_XML}"
rm -f "${TMP_XML}"

if [[ "${INSTALL_CSS}" == true ]]; then
    echo "5) Installing macOS-style IBus popup CSS..."
    install_gtk_css
else
    echo "5) Skipping GTK3 CSS theme (--no-css)."
fi

echo "6) Configuring IBus font & restarting..."
if command -v gsettings >/dev/null 2>&1; then
    gsettings set org.freedesktop.ibus.panel use-custom-font true 2>/dev/null || true
    gsettings set org.freedesktop.ibus.panel custom-font 'Noto Sans Sinhala UI 13' 2>/dev/null || true
fi
ibus restart || true

echo ""
echo "Done! Add 'Singlish (Sinhala)' in ibus-setup (or your desktop keyboard settings)."
echo "Tip: if you previously installed under the old 'liyamu' name, remove the old entry"
echo "     with: sudo rm -f /usr/share/ibus/component/liyamu.xml"
