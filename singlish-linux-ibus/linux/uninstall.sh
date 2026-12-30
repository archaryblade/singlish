#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="${HOME}/.local/share/ibus-singlish"
COMPONENT_XML="/usr/share/ibus/component/singlish.xml"
GTK_CSS="${HOME}/.config/gtk-3.0/gtk.css"

sudo rm -f "${COMPONENT_XML}"
rm -rf "${INSTALL_DIR}"

if [[ -f "${GTK_CSS}" ]]; then
    python3 - "${GTK_CSS}" << 'PY'
import re, sys
from pathlib import Path

css_path = Path(sys.argv[1])
text = css_path.read_text(encoding="utf-8")
cleaned = re.sub(
    r"\n?/\* BEGIN SINGLISH IBUS CSS \*/.*?/\* END SINGLISH IBUS CSS \*/\n?",
    "\n",
    text,
    flags=re.DOTALL,
)
css_path.write_text(cleaned, encoding="utf-8")
PY
fi

ibus restart || true
echo "Singlish IBus engine and popup CSS removed."
