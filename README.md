# singlish
a singlish keyboard script with a panel for linux.
# Singlish for Linux (IBus)

Offline Sinhala input method for Linux desktops using **IBus**, bundled with:

- **Layouts:** Singlish (smart phonetic with word suggestions), Wijesekara, and Helakuru keys
- **Output:** Unicode, FM (Abhaya), and Isi legacy-font encoding
- **Ligatures:** Optional **Repaya (`ර්‍`)** and **Joined letters (`ක්‍ෂ`)** toggles right in the IBus menu
- **UI:** macOS-style dark translucent IBus candidate popup (`~/.config/gtk-3.0/gtk.css`) using **Noto Sans Sinhala UI**
- **Privacy:** 100% offline — no network code, no telemetry, local learning only

## Dependencies

Install the prerequisites for your distro:

- **Ubuntu / Pop!_OS / Debian:**
  ```bash
  sudo apt install ibus gir1.2-ibus-1.0 python3-gi cargo rustc fonts-noto-core
  ```
- **Fedora:**
  ```bash
  sudo dnf install ibus python3-gobject cargo rust google-noto-sans-sinhala-ui-fonts
  ```
- **Arch Linux:**
  ```bash
  sudo pacman -S ibus python-gobject rust noto-fonts
  ```
- **openSUSE:**
  ```bash
  sudo zypper install ibus python3-gobject cargo rust noto-sans-sinhala-fonts
  ```

*(For native Wayland compositors such as COSMIC, **IBus ≥ 1.5.32** is recommended for full `zwp_input_method_v2` support.)*

## Install

```bash
./linux/install.sh
```

Options:
- `./linux/install.sh --no-css` — skip installing the GTK3 candidate popup theme.

After installation:
1. Open `ibus-setup` (or your desktop's Keyboard / Input Sources settings) and add **Sinhala → Singlish (Sinhala)** alongside **English (US)**.
2. Switch input sources with `Super+Space` (or your configured IBus shortcut).
3. Use the IBus panel menu to switch layouts, output encodings, word suggestions, repaya, and joined letters.

### Running without `sudo` (session testing)

```bash
cargo build --release -p liyamu-ffi
python3 linux/ibus_singlish.py
```

## Custom Shortcuts & Local Learning

- Add custom shortcuts (one `keys=words` line each, e.g. `bs=බුදු සරණයි`) in `~/.config/singlish/shortcuts.txt`.
- Learned word choices are stored locally in `~/.local/share/singlish/learned.txt` and never leave your machine.

## Uninstall

```bash
./linux/uninstall.sh
```
 **Disclaimer:** The Linux IBus wrapper and packaging scripts were put together with AI assistance and are provided as-is, without warranty or support. Use at your own risk—the maintainer isn't responsible for any issues on your system.

## License & Attribution

This package is free software licensed under **GNU General Public License v3.0 or later (GPL-3.0-or-later)** — see [`LICENSE`](LICENSE).

The Rust Sinhala engine (`core/liyamu-core`, `core/liyamu-ffi`) and offline lexicon data (`data/`) are sourced from the open-source **Liyamu** project by **Path Nirvana Foundation** (GPL-3.0-or-later), which incorporates:
- Akkharapadayo (Wijesekara extras and Pali mode) by Ven. M. Pagngnaseeha Thero
- FM/Isi encoding tables and book counts from pitaka.lk
- Sinhala Dictionary Office headwords, OpenSubtitles (OPUS), Digital Pāḷi Dictionary, OCHA COD-AB Sri Lanka, OpenStreetMap contributors, and Wikidata (derived word lists/counts only)
