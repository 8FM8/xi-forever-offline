"""The GM game's own window settings (2026-11-30, Stanjoly: "I prefer to have my GM char in a window, but I play
borderless fullscreen"; the user: "have a setting window for them").

Since 2026-11-26 (JØ) the GM game takes the Graphics page's values every time it starts (App.gm_graphics). This keeps that
as the default and adds an option: the GM game can have its own window mode, window size and menu size. Quality
(textures, fonts, background resolution...) still comes from the Graphics page.

Stored in config.json under "gm_graphics": {"own": bool, "window_mode": 0|1|3, "screen_w", "screen_h", "menu_w", "menu_h"}.
SYSTEM > GM and testing > "GM graphics..." opens the window."""
import os
import sys

import launcher_core as core

KEY = "gm_graphics"
OWN_KEYS = ("window_mode", "screen_w", "screen_h", "menu_w", "menu_h")


def stored(cfg):
    """The saved GM settings, cleaned: {"own": bool, the OWN_KEYS}. Not saved yet: own off, the Graphics defaults."""
    raw = cfg.get(KEY) if isinstance(cfg, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    values = core.clean_graphics({k: raw.get(k, core.GRAPHICS_DEFAULTS[k]) for k in OWN_KEYS})
    out = {k: values[k] for k in OWN_KEYS}
    out["own"] = bool(raw.get("own", False))
    return out


def merge(page_values, cfg):
    """The values the GM boot file gets: the Graphics page's, with the GM's own window settings when they're switched on."""
    values = dict(page_values or {})
    gm = stored(cfg)
    if gm["own"]:
        for k in OWN_KEYS:
            values[k] = gm[k]
    return core.clean_graphics(values)


def _colours():
    main = sys.modules.get("__main__")
    pick = lambda name, default: getattr(main, name, default) if main is not None else default
    return (pick("BG", "#0a1118"), pick("PANEL", "#101c28"), pick("PANEL2", "#162634"), pick("FG", "#e9f1f5"),
            pick("DIM", "#8aa0ad"), pick("BORDER", "#1d3445"), pick("UI_FONT", "Segoe UI"))


def kit_dir():
    """The kit folder (next to the exe when built, as launcher_gui's HERE)."""
    return os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))


def _save(app, value):
    """Into app.cfg and config.json, with launcher_gui's own save_config_value (keeps every other value as it is)."""
    app.cfg[KEY] = value
    main = sys.modules.get("__main__")
    save = getattr(main, "save_config_value", None) if main is not None else None
    if callable(save):
        save(KEY, value)
        return
    import json
    path = os.path.join(kit_dir(), "config.json")
    with open(path, encoding="utf-8-sig") as handle:
        cfg = json.load(handle)
    cfg[KEY] = value
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2)


def open_window(app):
    import tkinter as tk
    from tkinter import ttk, messagebox

    BG, PANEL, PANEL2, FG, DIM, BORDER, UI_FONT = _colours()
    gm = stored(app.cfg)
    win = tk.Toplevel(app, bg=BG)
    win.title("GM game graphics")
    win.resizable(False, False)
    try:
        win.transient(app)
    except Exception:
        pass

    tk.Label(win, text="GM game graphics", bg=BG, fg=FG, font=(UI_FONT, 12, "bold")).pack(anchor="w", padx=14, pady=(12, 2))
    tk.Label(win, text=("By default the GM game uses the same window settings as your Graphics page. Switch this on to give it "
                        "its own, for example a window for the GM game while you play borderless. Quality still comes from the "
                        "Graphics page. Used the next time you press Start GM game."),
             bg=BG, fg=DIM, wraplength=430, justify="left", font=(UI_FONT, 9)).pack(anchor="w", padx=14, pady=(0, 8))

    own = tk.BooleanVar(value=gm["own"])
    mode = tk.StringVar(value=core.WINDOW_MODES[gm["window_mode"]])
    sizes = {k: tk.StringVar(value=str(gm[k])) for k in ("screen_w", "screen_h", "menu_w", "menu_h")}

    tk.Checkbutton(win, text="The GM game has its own window settings", variable=own, bg=BG, fg=FG, selectcolor=PANEL2,
                   activebackground=BG, activeforeground=FG).pack(anchor="w", padx=14)

    grid = tk.Frame(win, bg=BG)
    grid.pack(fill="x", padx=14, pady=8)
    tk.Label(grid, text="Window mode", bg=BG, fg=FG).grid(row=0, column=0, sticky="w", pady=3)
    mode_box = ttk.Combobox(grid, textvariable=mode, values=list(core.WINDOW_MODES.values()), state="readonly", width=20)
    mode_box.grid(row=0, column=1, columnspan=3, sticky="w", padx=8)
    entries = []
    for row, (label, w, h) in enumerate((("Window size", "screen_w", "screen_h"), ("Menu size", "menu_w", "menu_h")), start=1):
        tk.Label(grid, text=label, bg=BG, fg=FG).grid(row=row, column=0, sticky="w", pady=3)
        a = tk.Entry(grid, textvariable=sizes[w], width=7, bg=PANEL2, fg=FG, insertbackground=FG, relief="flat")
        a.grid(row=row, column=1, sticky="w", padx=(8, 2))
        tk.Label(grid, text="x", bg=BG, fg=DIM).grid(row=row, column=2)
        b = tk.Entry(grid, textvariable=sizes[h], width=7, bg=PANEL2, fg=FG, insertbackground=FG, relief="flat")
        b.grid(row=row, column=3, sticky="w", padx=2)
        entries += [a, b]

    def sync_state(*_):
        state = "normal" if own.get() else "disabled"
        mode_box.configure(state="readonly" if own.get() else "disabled")
        for e in entries:
            e.configure(state=state)

    own.trace_add("write", sync_state)
    sync_state()

    def copy_page():
        tab = getattr(app, "graphics_tab", None)
        if tab is None:
            return
        page = tab.collect()
        mode.set(core.WINDOW_MODES[page["window_mode"]])
        for k, var in sizes.items():
            var.set(str(page[k]))

    def save():
        reverse = {v: k for k, v in core.WINDOW_MODES.items()}
        values = {"window_mode": reverse.get(mode.get(), core.GRAPHICS_DEFAULTS["window_mode"])}
        values.update({k: var.get() for k, var in sizes.items()})
        cleaned = core.clean_graphics({**core.GRAPHICS_DEFAULTS, **values})
        value = {"own": bool(own.get())}
        value.update({k: cleaned[k] for k in OWN_KEYS})
        try:
            _save(app, value)
        except Exception as problem:
            messagebox.showerror("GM game graphics", f"Could not save: {problem}", parent=win)
            return
        win.destroy()

    bar = tk.Frame(win, bg=BG)
    bar.pack(fill="x", padx=14, pady=(4, 12))
    for text, command in (("Copy from Graphics page", copy_page), ("Save", save), ("Cancel", win.destroy)):
        tk.Button(bar, text=text, command=command, bg=PANEL2, fg=FG, relief="flat", padx=12, pady=4,
                  activebackground=BORDER, activeforeground=FG).pack(side="left", padx=(0, 8))
    return win
