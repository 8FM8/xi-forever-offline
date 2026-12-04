"""Run by render_pages.py with "logs" (2026-12-04): SYSTEM > Logs holds what sat beside PLAY (the status line, the hint,
the links, the server log), and the Play page shows the status line only while there is something to say. With "nologs"
too (the Logs page fails while being made) everything must still be beside PLAY. Uses render_pages.py's names."""
import tkinter as tk

P, done = pages_mod, 0


def ok(cond, what):
    global done
    done += 1
    if not cond:
        raise AssertionError(what)


def texts_in(widget, out=None):
    out = [] if out is None else out
    for child in widget.winfo_children():
        try:
            if child.winfo_ismapped() and str(child.cget("text")):      # (a picture has no text)
                out.append(str(child.cget("text")))
        except tk.TclError:
            pass
        texts_in(child, out)
    return out


def buttons_in(widget, out=None):
    out = {} if out is None else out
    for child in widget.winfo_children():
        if isinstance(child, tk.Button):
            out[str(child.cget("text"))] = child
        buttons_in(child, out)
    return out


LINKS = ["Choose a character", "Hardcore and Randomized characters", "Second window (dualbox)"]
page, play = app.play_page, app.page_index["Play"]
ok(page is not None, "the newer Play page was made")
app.select_tab(play); app.status.set("Ready when you are."); settle(0.8)
beside = texts_in(page.strip)

if "nologs" in flags:
    # the Logs page could not be made: nothing is out of reach, everything is beside PLAY as it was
    ok(app.logs_page is None and "Logs" not in app.page_index and not page.tucked, "no Logs page in this run")
    ok(all(name in beside for name in LINKS) and "PLAY starts your world, then the game." in beside, f"the links stay beside PLAY: {beside}")
    ok(page.status_label.winfo_ismapped(), "the status line stays beside PLAY")
    ok("Logs" not in [c[0] for c in P.system_chips(app)], "no Logs chip without the page")
    if not player:
        ok("Show the server log" in beside, "the dev PC keeps its log link")
        page.toggle_log(); settle(0.4)
        ok(app.showing_details and app.details.winfo_ismapped(), "the log link shows the log in the picture's place, as before")
        page.toggle_log(); settle(0.3)
    shot("play-nologs")
else:
    # ---- the Play page: nothing beside PLAY while the world is asleep
    ok(page.tucked and app.logs_page is not None, "the Logs page was made and the Play page knows")
    ok(beside == [], f"nothing beside PLAY while the world is asleep: {beside}")
    ok(not page.status_label.winfo_ismapped() and not app.progress.winfo_ismapped(), "no status line, no loader at rest")
    shot("play-asleep")
    # ...the status line and the loader while it starts and runs
    app.running = True
    app.play_btn.configure(state="disabled"); app.stop_btn.configure(state="normal"); app.progress.start(14)
    app.status.set("Starting the game servers..."); settle(1.0)
    picture = type(app.progress).__name__ == "SceneLoader"      # (2026-12-04) a theme's loading picture: no words beside it
    ok(app.progress.winfo_ismapped() and app.stop_btn.winfo_ismapped(), "starting: the loader shows")
    if picture:
        ok(not page.status_label.winfo_ismapped() and texts_in(page.strip) == [], f"only the picture beside STOP: {texts_in(page.strip)}")
    else:
        ok(page.status_label.winfo_ismapped() and page.status_label.winfo_y() < app.progress.winfo_y(), "the status line is above the crystals")
        ok(texts_in(page.strip) == ["Starting the game servers..."], f"only the status line beside STOP: {texts_in(page.strip)}")
    shot("play-starting")
    # ...gone again once it has stopped
    app.running = False
    app.play_btn.configure(state="normal"); app.stop_btn.configure(state="disabled"); app.progress.stop()
    app.status.set("Servers stopped."); settle(1.0)
    ok(not page.status_label.winfo_ismapped() and not app.progress.winfo_ismapped() and app.play_btn.winfo_ismapped(), "stopped: clean again")
    # ...and a line that is not a resting one (a problem, a notice) is not hidden
    app.status.set("The world could not start: the database did not come up."); settle(0.8)
    ok(page.status_label.winfo_ismapped() and not app.progress.winfo_ismapped(), "a problem is told beside PLAY")
    shot("play-problem")
    app.status.set("Ready when you are."); settle(0.8)
    ok(not page.status_label.winfo_ismapped(), "back to rest")

    # ---- SYSTEM > Logs
    chips = [c[0] for c in P.system_chips(app)]
    ok("Logs" in chips and chips.index("Logs") == chips.index("About") - 1, f"Logs is a System page, before About: {chips}")
    system = next(g for g in app.nav_groups if g["title"] == "SYSTEM")
    ok(any(name == "Logs" for name, _i in system["members"]), "Logs belongs to the SYSTEM button")
    ok("MORE" not in [g["title"] for g in app.nav_groups], "no MORE button appeared")
    logs = app.logs_page
    app.select_tab(app.page_index["Logs"]); settle(0.6)
    shown = texts_in(logs.body)
    ok("Ready when you are." in shown and "PLAY starts your world, then the game." in shown, f"the status line and its hint are on Logs: {shown[:8]}")
    have = buttons_in(logs.body)
    ok(all(name in have for name in LINKS + ["Open logs folder"]), f"the links are on Logs: {sorted(have)}")
    ok(("Start the world only (for another game client)" in have) == (not gui.IS_WINDOWS), "the Linux-only link is Linux only")
    # the activity log follows the launcher's own
    empty = not app.log.get("1.0", "end").strip()            # (a player install has already said something at start)
    ok(("Nothing yet" in logs.text.get("1.0", "end")) == empty, "an empty log says so, and only an empty one")
    app.say("Starting the game servers..."); app.say("Game is running. Have fun!"); settle(1.4)
    copy = logs.text.get("1.0", "end")
    ok("Starting the game servers..." in copy and "Game is running. Have fun!" in copy and "Nothing yet" not in copy, f"the log is copied: {copy[:120]!r}")
    ok(copy.strip() == app.log.get("1.0", "end").strip(), "the copy is the launcher's log, line for line")
    ok("Game is running. Have fun!" in texts_in(logs.body), "the status line on Logs follows")
    # the server lights follow too
    class Alive:
        def poll(self):
            return None
    app.procs = {name: Alive() for name in gui.core.SERVERS}
    app.lights(); settle(0.9)
    ok(all(dot.cget("fg") == app.dots[name].cget("fg") == gui.GREEN for name, dot in logs.dots.items()) and len(logs.dots) == len(gui.core.SERVERS),
       "the lights on Logs are the launcher's")
    shot("system-logs-running")
    app.procs = {}
    app.lights(); settle(0.9)
    ok(all(dot.cget("fg") == gui.GREY for dot in logs.dots.values()), "and go grey with them")
    # the second window's button is the Home link's own action (the world is asleep here: it says to press PLAY first)
    said = []
    gui.messagebox.showinfo = lambda *a, **k: said.append(" ".join(str(x) for x in a))
    have["Second window (dualbox)"].invoke(); settle(0.2)
    ok(any("Press PLAY first" in line for line in said), f"Second window answers: {said}")
    # what sends a player to that button names the new place
    import launcher_second_window as SW
    ok("SYSTEM > Logs" in SW.NOT_SET_UP and "Home page" not in SW.NOT_SET_UP, SW.NOT_SET_UP)
    # the old log link's own action opens the page
    app.select_tab(play); settle(0.2)
    page.toggle_log(); settle(0.4)
    ok(app.tabs.index("current") == app.page_index["Logs"] and not app.showing_details, "the log link's action opens SYSTEM > Logs")
    app.select_tab(play); settle(0.3)
    ok(texts_in(page.strip) == ["Game is running. Have fun!"] or not page.status_label.winfo_ismapped(), "home again")

print(f"logs_checks: {done} checks passed ({'player' if player else 'dev'}{', no Logs page' if 'nologs' in flags else ''})")
