#!/usr/bin/env python3
"""Singlish — universal Linux IBus engine (powered by liyamu-core via ctypes).

Licensed under GPL-3.0-or-later. See LICENSE and README.md for attribution.
"""

import ctypes
import os
import sys
import threading
from pathlib import Path

import gi

gi.require_version("IBus", "1.0")
from gi.repository import GLib, IBus

# ---------------------------------------------------------------------------
# C ABI bindings (core/liyamu-ffi/include/liyamu.h)
# ---------------------------------------------------------------------------

KEY_CHAR = 0
KEY_SPACE = 1
KEY_BACKSPACE = 2
KEY_ENTER = 3
KEY_TAB = 4
KEY_ESCAPE = 5
KEY_OTHER = 6
KEY_LEFT = 7
KEY_RIGHT = 8
KEY_UP = 9
KEY_DOWN = 10

LAYOUT_WIJESEKARA = 0
LAYOUT_SINGLISH = 1
LAYOUT_HELAKURU = 2

OUTPUT_UNICODE = 0
OUTPUT_FM = 1
OUTPUT_ISI = 2

ORDER_TRADITIONAL = 0
ORDER_LOGICAL = 1


class EngineOptions(ctypes.Structure):
    _fields_ = [
        ("layout", ctypes.c_uint32),
        ("output", ctypes.c_uint32),
        ("order", ctypes.c_uint32),
        ("pali", ctypes.c_bool),
        ("suggest", ctypes.c_bool),
        ("repaya", ctypes.c_bool),
        ("conjuncts", ctypes.c_bool),
        ("pali_words", ctypes.c_bool),
    ]


class EngineResponse(ctypes.Structure):
    _fields_ = [
        ("handled", ctypes.c_bool),
        ("lossy", ctypes.c_bool),
        ("commit", ctypes.c_char_p),
        ("preedit", ctypes.c_char_p),
        ("preedit_unicode", ctypes.c_char_p),
        ("candidate_count", ctypes.c_uint32),
        ("candidates", ctypes.POINTER(ctypes.c_char_p)),
        ("selected", ctypes.c_uint32),
    ]


def _load_library() -> ctypes.CDLL:
    here = Path(__file__).resolve().parent
    candidates = [
        os.environ.get("SINGLISH_LIB"),
        str(here / "libliyamu.so"),
        str(here.parent / "target" / "release" / "libliyamu.so"),
        "/usr/local/lib/libliyamu.so",
        "/usr/lib/libliyamu.so",
    ]
    for path in candidates:
        if path and Path(path).is_file():
            lib = ctypes.CDLL(path)
            break
    else:
        raise FileNotFoundError(
            "Could not find libliyamu.so. Build it with `cargo build --release -p liyamu-ffi` "
            "or set SINGLISH_LIB=/path/to/libliyamu.so."
        )

    lib.liyamu_session_new.argtypes = [ctypes.POINTER(EngineOptions)]
    lib.liyamu_session_new.restype = ctypes.c_void_p

    lib.liyamu_session_free.argtypes = [ctypes.c_void_p]
    lib.liyamu_session_free.restype = None

    lib.liyamu_session_set_options.argtypes = [ctypes.c_void_p, ctypes.POINTER(EngineOptions)]
    lib.liyamu_session_set_options.restype = ctypes.POINTER(EngineResponse)

    lib.liyamu_session_set_predict.argtypes = [ctypes.c_void_p, ctypes.c_bool]
    lib.liyamu_session_set_predict.restype = None

    lib.liyamu_session_key.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_bool,
        ctypes.c_bool,
    ]
    lib.liyamu_session_key.restype = ctypes.POINTER(EngineResponse)

    lib.liyamu_session_commit.argtypes = [ctypes.c_void_p]
    lib.liyamu_session_commit.restype = ctypes.POINTER(EngineResponse)

    lib.liyamu_session_pick.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.liyamu_session_pick.restype = ctypes.POINTER(EngineResponse)

    lib.liyamu_session_reset.argtypes = [ctypes.c_void_p]
    lib.liyamu_session_reset.restype = None

    lib.liyamu_warm_up.argtypes = []
    lib.liyamu_warm_up.restype = None

    lib.liyamu_set_shortcuts.argtypes = [ctypes.c_char_p]
    lib.liyamu_set_shortcuts.restype = None

    lib.liyamu_set_learning.argtypes = [ctypes.c_char_p, ctypes.c_bool]
    lib.liyamu_set_learning.restype = None

    lib.liyamu_response_free.argtypes = [ctypes.POINTER(EngineResponse)]
    lib.liyamu_response_free.restype = None

    return lib


LIB = _load_library()

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "singlish"
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "singlish"


def _init_user_data() -> None:
    shortcuts_file = CONFIG_DIR / "shortcuts.txt"
    if shortcuts_file.is_file():
        LIB.liyamu_set_shortcuts(shortcuts_file.read_text(encoding="utf-8").encode("utf-8"))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    learn_file = str(DATA_DIR / "learned.txt").encode("utf-8")
    LIB.liyamu_set_learning(learn_file, True)


def _decode_cstr(value: bytes | None) -> str:
    return value.decode("utf-8") if value else ""


# ---------------------------------------------------------------------------
# IBus Engine
# ---------------------------------------------------------------------------

class SinglishEngine(IBus.Engine):
    __gtype_name__ = "SinglishEngine"

    def __init__(self) -> None:
        super().__init__()
        self._opts = EngineOptions(
            layout=LAYOUT_SINGLISH,
            output=OUTPUT_UNICODE,
            order=ORDER_TRADITIONAL,
            pali=False,
            suggest=True,
            repaya=True,
            conjuncts=True,
            pali_words=False,
        )
        self._session = LIB.liyamu_session_new(ctypes.byref(self._opts))
        self._preedit_visible = False
        self._lookup_visible = False
        self._props_registered = False
        self._lookup_table = IBus.LookupTable.new(
            page_size=9,
            cursor_pos=0,
            cursor_visible=True,
            round=True,
        )
        self._lookup_table.set_orientation(IBus.Orientation.HORIZONTAL)
        self._prop_list = self._build_prop_list()

    def do_destroy(self) -> None:
        if self._session:
            LIB.liyamu_session_free(self._session)
            self._session = None
        super().do_destroy()

    def _build_prop_list(self) -> IBus.PropList:
        props = IBus.PropList()

        layout_prop = IBus.Property(
            key="layout",
            prop_type=IBus.PropType.MENU,
            label=IBus.Text.new_from_string("Layout"),
            tooltip=IBus.Text.new_from_string("Sinhala keyboard layout"),
        )
        layout_menu = IBus.PropList()
        for key, label, val in [
            ("layout.singlish", "Singlish", LAYOUT_SINGLISH),
            ("layout.wijesekara", "Wijesekara", LAYOUT_WIJESEKARA),
            ("layout.helakuru", "Helakuru keys", LAYOUT_HELAKURU),
        ]:
            layout_menu.append(
                IBus.Property(
                    key=key,
                    prop_type=IBus.PropType.RADIO,
                    label=IBus.Text.new_from_string(label),
                    state=IBus.PropState.CHECKED if self._opts.layout == val else IBus.PropState.UNCHECKED,
                )
            )
        layout_prop.set_sub_props(layout_menu)
        props.append(layout_prop)

        output_prop = IBus.Property(
            key="output",
            prop_type=IBus.PropType.MENU,
            label=IBus.Text.new_from_string("Output"),
            tooltip=IBus.Text.new_from_string("Character encoding output"),
        )
        output_menu = IBus.PropList()
        for key, label, val in [
            ("output.unicode", "Unicode", OUTPUT_UNICODE),
            ("output.fm", "FM (Abhaya)", OUTPUT_FM),
            ("output.isi", "Isi", OUTPUT_ISI),
        ]:
            output_menu.append(
                IBus.Property(
                    key=key,
                    prop_type=IBus.PropType.RADIO,
                    label=IBus.Text.new_from_string(label),
                    state=IBus.PropState.CHECKED if self._opts.output == val else IBus.PropState.UNCHECKED,
                )
            )
        output_prop.set_sub_props(output_menu)
        props.append(output_prop)

        for key, label, checked in [
            ("suggest", "Word suggestions", self._opts.suggest),
            ("repaya", "Repaya (ර්‍)", self._opts.repaya),
            ("conjuncts", "Joined letters (ක්‍ෂ)", self._opts.conjuncts),
        ]:
            props.append(
                IBus.Property(
                    key=key,
                    prop_type=IBus.PropType.TOGGLE,
                    label=IBus.Text.new_from_string(label),
                    state=IBus.PropState.CHECKED if checked else IBus.PropState.UNCHECKED,
                )
            )

        return props

    def _apply_response(self, resp_ptr) -> bool:
        if not resp_ptr:
            return False
        try:
            resp = resp_ptr.contents
            handled = bool(resp.handled)
            commit = _decode_cstr(resp.commit)
            preedit = _decode_cstr(resp.preedit)
            cand_count = int(resp.candidate_count)
            selected = int(resp.selected)

            if commit:
                self.commit_text(IBus.Text.new_from_string(commit))

            if preedit:
                text = IBus.Text.new_from_string(preedit)
                text.append_attribute(
                    IBus.AttrType.UNDERLINE,
                    IBus.AttrUnderline.SINGLE,
                    0,
                    len(preedit),
                )
                self.update_preedit_text(text, len(preedit), True)
                self._preedit_visible = True
            elif self._preedit_visible:
                self.hide_preedit_text()
                self._preedit_visible = False

            if cand_count > 0:
                self._lookup_table.clear()
                for i in range(cand_count):
                    word = _decode_cstr(resp.candidates[i])
                    self._lookup_table.append_candidate(IBus.Text.new_from_string(word))
                self._lookup_table.set_cursor_pos(min(selected, cand_count - 1))
                self.update_lookup_table(self._lookup_table, True)
                self._lookup_visible = True
            elif self._lookup_visible:
                self._lookup_table.clear()
                self.hide_lookup_table()
                self._lookup_visible = False

            return handled
        finally:
            LIB.liyamu_response_free(resp_ptr)

    def _commit_if_composing(self) -> None:
        if self._session and (self._preedit_visible or self._lookup_visible):
            self._apply_response(LIB.liyamu_session_commit(self._session))

    def do_focus_in(self) -> None:
        if not self._props_registered:
            self.register_properties(self._prop_list)
            self._props_registered = True

    def do_focus_out(self) -> None:
        # Avoid calling commit_text during focus_out (can wedge input focus on Wayland tab switches).
        if self._session:
            LIB.liyamu_session_reset(self._session)
        if self._preedit_visible:
            self.hide_preedit_text()
            self._preedit_visible = False
        if self._lookup_visible:
            self._lookup_table.clear()
            self.hide_lookup_table()
            self._lookup_visible = False

    def do_reset(self) -> None:
        if self._session:
            LIB.liyamu_session_reset(self._session)
        if self._preedit_visible:
            self.hide_preedit_text()
            self._preedit_visible = False
        if self._lookup_visible:
            self._lookup_table.clear()
            self.hide_lookup_table()
            self._lookup_visible = False

    def do_candidate_clicked(self, index: int, button: int, state: int) -> None:
        if self._session:
            page_size = self._lookup_table.get_page_size()
            page_start = page_size * (self._lookup_table.get_cursor_pos() // page_size)
            self._apply_response(LIB.liyamu_session_pick(self._session, page_start + index))

    def do_property_activate(self, prop_name: str, state: int) -> None:
        if prop_name == "layout.singlish":
            self._opts.layout = LAYOUT_SINGLISH
        elif prop_name == "layout.wijesekara":
            self._opts.layout = LAYOUT_WIJESEKARA
        elif prop_name == "layout.helakuru":
            self._opts.layout = LAYOUT_HELAKURU
        elif prop_name == "output.unicode":
            self._opts.output = OUTPUT_UNICODE
        elif prop_name == "output.fm":
            self._opts.output = OUTPUT_FM
        elif prop_name == "output.isi":
            self._opts.output = OUTPUT_ISI
        elif prop_name == "suggest":
            self._opts.suggest = state == IBus.PropState.CHECKED
        elif prop_name == "repaya":
            self._opts.repaya = state == IBus.PropState.CHECKED
        elif prop_name == "conjuncts":
            self._opts.conjuncts = state == IBus.PropState.CHECKED
        else:
            return

        if self._session:
            self._apply_response(LIB.liyamu_session_set_options(self._session, ctypes.byref(self._opts)))

    def do_process_key_event(self, keyval: int, keycode: int, state: int) -> bool:
        if state & IBus.ModifierType.RELEASE_MASK:
            return False

        ctrl = bool(state & IBus.ModifierType.CONTROL_MASK)
        alt = bool(state & IBus.ModifierType.MOD1_MASK)
        super_key = bool(state & (IBus.ModifierType.SUPER_MASK | IBus.ModifierType.META_MASK))
        altgr = bool(state & IBus.ModifierType.MOD5_MASK)

        # Let compositor/app shortcuts (Ctrl+Tab, Alt+Tab, Super+..., etc.) pass through cleanly.
        if ctrl or super_key or (alt and not altgr):
            self._commit_if_composing()
            return False

        # Never swallow Tab or navigation keys when nothing is being composed.
        is_composing = self._preedit_visible or self._lookup_visible

        if keyval in (IBus.KEY_Tab, IBus.KEY_ISO_Left_Tab):
            if not is_composing:
                return False
            kind, ch = KEY_TAB, 0
        elif keyval == IBus.KEY_space:
            if not is_composing:
                return False
            kind, ch = KEY_SPACE, ord(" ")
        elif keyval == IBus.KEY_BackSpace:
            if not is_composing:
                return False
            kind, ch = KEY_BACKSPACE, 0
        elif keyval in (IBus.KEY_Return, IBus.KEY_KP_Enter):
            if not is_composing:
                return False
            kind, ch = KEY_ENTER, 0
        elif keyval == IBus.KEY_Escape:
            if not is_composing:
                return False
            kind, ch = KEY_ESCAPE, 0
        elif keyval == IBus.KEY_Left:
            if not is_composing:
                return False
            kind, ch = KEY_LEFT, 0
        elif keyval == IBus.KEY_Right:
            if not is_composing:
                return False
            kind, ch = KEY_RIGHT, 0
        elif keyval == IBus.KEY_Up:
            if not is_composing:
                return False
            kind, ch = KEY_UP, 0
        elif keyval == IBus.KEY_Down:
            if not is_composing:
                return False
            kind, ch = KEY_DOWN, 0
        elif 0x20 <= keyval <= 0x7E and not ctrl:
            kind, ch = KEY_CHAR, keyval
        else:
            if not is_composing:
                return False
            kind, ch = KEY_OTHER, 0

        resp_ptr = LIB.liyamu_session_key(self._session, kind, ch, altgr, ctrl)
        return self._apply_response(resp_ptr)


def main() -> None:
    IBus.init()
    _init_user_data()
    threading.Thread(target=LIB.liyamu_warm_up, daemon=True).start()

    bus = IBus.Bus()
    if not bus.is_connected():
        print("Cannot connect to IBus daemon.", file=sys.stderr)
        sys.exit(1)

    factory = IBus.Factory.new(bus.get_connection())
    factory.add_engine("singlish", SinglishEngine)

    if "--ibus" in sys.argv:
        bus.request_name("org.freedesktop.IBus.Singlish", 0)
    else:
        component = IBus.Component.new(
            "org.freedesktop.IBus.Singlish",
            "Singlish Sinhala Input Method",
            "0.1.0",
            "GPL-3.0-or-later",
            "Singlish Linux / upstream liyamu-core",
            "",
            "",
            "singlish",
        )
        engine_desc = IBus.EngineDesc.new(
            "singlish",
            "Singlish (Sinhala)",
            "Offline Sinhala keyboard: Singlish, Wijesekara, Helakuru keys",
            "si",
            "GPL-3.0-or-later",
            "Singlish Linux / upstream liyamu-core",
            "",
            "us",
        )
        component.add_engine(engine_desc)
        bus.register_component(component)

    loop = GLib.MainLoop()
    try:
        loop.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()