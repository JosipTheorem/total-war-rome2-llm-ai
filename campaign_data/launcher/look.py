"""ROME II look shared by every Tk window: colours, inscription font, theme and banner.

The web launcher uses the same colours in web/styles.css.
"""
from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from tkinter import ttk

import app_paths

BG, PANEL, INSET, EDGE = "#15100d", "#271c15", "#110c09", "#6b4f2c"
TEXT, MUTED, GOLD = "#f1e6d0", "#c8b699", "#f0cd8a"
DISABLED = "#a08d72"
BUTTON, BUTTON_HOVER, BUTTON_DOWN = "#3b2c22", "#513d2f", "#634b39"
CRIMSON, CRIMSON_BRIGHT, CRIMSON_DEEP = "#8c211b", "#ad3026", "#56100f"
SELECTED, ROW_ALT = "#5a1a16", "#1a130f"
PARCHMENT, INK = "#ead9b5", "#2b1a10"
OK_TEXT, WARN_TEXT, ERROR_TEXT = "#cbdc92", "#fbd98c", "#ffab98"
BADGES = {
    "neutral": ("#34281e", "#dccdb2"),
    "good": ("#333a1a", OK_TEXT),
    "busy": ("#4f2a19", "#f7bd94"),
    "warning": ("#4a3614", WARN_TEXT),
    "error": ("#4d1714", ERROR_TEXT),
}
FONT = "Segoe UI"
LETTER = "Palatino Linotype"


def _load_display_font() -> str:
    """Make the bundled Cinzel visible to this process only. Fall back to a Windows serif."""
    path = app_paths.bundle_root() / "campaign_data" / "launcher" / "assets" / "fonts" / "Cinzel.ttf"
    if sys.platform == "win32" and path.is_file():
        fr_private = 0x10
        if ctypes.windll.gdi32.AddFontResourceExW(str(path), fr_private, None):
            return "Cinzel"
    return LETTER


DISPLAY = _load_display_font()


def theme(root: tk.Tk) -> None:
    root.configure(background=BG)
    root.option_add("*TCombobox*Listbox.background", INSET)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", SELECTED)
    root.option_add("*TCombobox*Listbox.selectForeground", TEXT)
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=TEXT, font=(FONT, 10),
                    bordercolor=EDGE, darkcolor=EDGE, lightcolor=EDGE, focuscolor=GOLD)
    style.configure("Card.TFrame", background=PANEL, borderwidth=1, relief="solid")
    style.configure("CardInner.TFrame", background=PANEL, borderwidth=0, relief="flat")
    style.configure("TLabel", background=BG)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("ErrorStatus.TLabel", background=BG, foreground=ERROR_TEXT)
    style.configure("WarnStatus.TLabel", background=BG, foreground=WARN_TEXT)
    style.configure("Warn.TLabel", background=PANEL, foreground=WARN_TEXT, font=(FONT, 9))
    style.configure("Heading.TLabel", foreground=GOLD, font=(DISPLAY, 15, "bold"))
    for name, color, font in (
        ("Card", TEXT, (FONT, 10)), ("Hint", MUTED, (FONT, 10)),
        ("Section", GOLD, (DISPLAY, 12, "bold")),
    ):
        style.configure(f"{name}.TLabel", background=PANEL, foreground=color, font=font)
    style.configure("Step.TLabel", background=CRIMSON, foreground=GOLD, font=(DISPLAY, 11, "bold"),
                    padding=(7, 2), anchor="center")
    for name, (background, foreground) in BADGES.items():
        style.configure(f"{name}.Badge.TLabel", background=background, foreground=foreground,
                        padding=(9, 4), anchor="center", font=(FONT, 9, "bold"))

    style.configure("TLabelframe.Label", background=BG, foreground=GOLD, font=(DISPLAY, 11, "bold"))
    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 5))
    style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(18, 8), font=(DISPLAY, 11, "bold"))
    style.map("TNotebook.Tab", background=[("selected", CRIMSON), ("active", BUTTON)],
              foreground=[("selected", GOLD)], padding=[("selected", (18, 8))],
              lightcolor=[("selected", CRIMSON), ("", PANEL)], bordercolor=[("selected", GOLD), ("", EDGE)])
    plain = [("disabled", PANEL), ("pressed", BUTTON_DOWN), ("active", BUTTON_HOVER)]
    style.configure("TButton", background=BUTTON, foreground=TEXT, padding=(10, 5), relief="flat", width=0)
    style.map("TButton", background=plain, foreground=[("disabled", DISABLED)])
    style.configure("Danger.TButton", background="#2a1210", foreground=ERROR_TEXT, bordercolor="#a34a3c",
                    padding=(10, 5), relief="flat", width=0)
    style.map("Danger.TButton", background=[("disabled", PANEL), ("pressed", "#5c211b"), ("active", "#451814")],
              foreground=[("disabled", DISABLED)])
    style.configure("Primary.TButton", background="#cfa058", foreground="#22140a", padding=(16, 8), font=(FONT, 10, "bold"))
    style.map("Primary.TButton", background=[("disabled", PANEL), ("pressed", "#b5853f"), ("active", "#e3bc76")],
              foreground=[("disabled", DISABLED)])
    style.configure("Launch.TButton", background=CRIMSON, foreground="#fdebc4", bordercolor=GOLD,
                    padding=(18, 9), font=(DISPLAY, 12, "bold"))
    style.map("Launch.TButton", background=[("disabled", PANEL), ("pressed", CRIMSON_DEEP), ("active", CRIMSON_BRIGHT)],
              foreground=[("disabled", DISABLED)])
    style.configure("Attach.TButton", background=BUTTON, foreground=TEXT, padding=(18, 9), font=(DISPLAY, 12, "bold"))
    style.map("Attach.TButton", background=plain, foreground=[("disabled", DISABLED)])
    style.configure("TCheckbutton", background=BG, indicatorbackground=INSET, indicatorforeground=INK, padding=(0, 4))
    style.map("TCheckbutton", background=[("active", BG)],
              indicatorbackground=[("selected", "#d9ae62"), ("active", BUTTON_HOVER)])
    style.configure("Card.TCheckbutton", background=PANEL)
    style.map("Card.TCheckbutton", background=[("active", PANEL)])
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(name, fieldbackground=INSET, foreground=TEXT, insertcolor=TEXT, padding=(7, 6),
                        selectforeground=TEXT, selectbackground=SELECTED)
        style.map(name, fieldbackground=[("readonly", INSET), ("disabled", PANEL)], foreground=[("disabled", DISABLED)])
    for name in ("TCombobox", "TSpinbox"):
        style.configure(name, background=BUTTON, arrowcolor=GOLD)
        style.map(name, background=[("active", BUTTON_HOVER)])
    style.configure("Treeview", background=INSET, fieldbackground=INSET, foreground=TEXT, rowheight=29)
    style.configure("Treeview.Heading", background="#35231a", foreground=GOLD, relief="flat",
                    font=(DISPLAY, 10, "bold"), padding=(6, 5))
    style.map("Treeview.Heading", background=[("active", BUTTON)])
    style.map("Treeview", background=[("selected", SELECTED)], foreground=[("selected", TEXT)])
    for name in ("Vertical", "Horizontal"):
        style.configure(f"{name}.TScrollbar", background=BUTTON_HOVER, troughcolor=INSET, arrowcolor=MUTED)
        style.map(f"{name}.TScrollbar", background=[("active", BUTTON_DOWN), ("disabled", PANEL)])


def banner(parent: tk.Misc, title: str, *, size: int = 19) -> tk.Canvas:
    """Crimson legion banner with a Greek key border along its lower edge."""
    height, strip = size * 2 + 26, 14
    canvas = tk.Canvas(parent, height=height, background=CRIMSON, highlightthickness=0, borderwidth=0)

    def draw(event: tk.Event) -> None:
        canvas.delete("all")
        width, top = event.width, height - strip
        for y in range(top):
            t = y / top
            shade = (int(0x9a + (0x56 - 0x9a) * t), int(0x27 + (0x10 - 0x27) * t), int(0x20 + (0x0f - 0x20) * t))
            canvas.create_line(0, y, width, y, fill="#%02x%02x%02x" % shade)
        canvas.create_rectangle(0, top, width, height, fill="#1a100b", outline="")
        points = []
        for x in range(0, width + 20, 20):
            for dx, dy in ((0, 11), (3, 11), (3, 3), (17, 3), (17, 11), (8, 11), (8, 7), (12, 7), (8, 7), (8, 11), (20, 11)):
                points += (x + dx, top + dy)
        canvas.create_line(*points, fill="#c89a56")
        canvas.create_line(0, top, width, top, fill="#9a6f35")
        canvas.create_line(0, height - 1, width, height - 1, fill="#9a6f35")
        canvas.create_text(17, top // 2 + 2, text=title, anchor="w", fill="#3a0806", font=(DISPLAY, size, "bold"))
        canvas.create_text(16, top // 2, text=title, anchor="w", fill="#f8e6bd", font=(DISPLAY, size, "bold"))

    canvas.bind("<Configure>", draw)
    return canvas
