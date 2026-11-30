"""VanaSync 0.5.0 browser check (cloud, headless Chrome under Xvfb): the Launcher Collection on a stand-in launcher
folder made from the bundled pack. Simulator evidence only (no game, no Windows)."""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = Path(__file__).parent / "shots"; SHOTS.mkdir(exist_ok=True)
results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok))); print(("PASS " if ok else "FAIL ") + name + (" - " + str(detail) if detail else ""), flush=True)

press = Path(tempfile.mkdtemp(prefix="vs-press-")); data = tempfile.mkdtemp(prefix="vs-data-")
pack = ROOT / "battle-pack"
shutil.copy(pack / "Plume de Chocobo (Les Ailes de l'Envol).mp3", press / "plume_de_chocobo.mp3")   # same recording as Mount
shutil.copy(pack / "Just One More Cast.mp3", press / "default.mp3")
(press / "music.json").write_text(json.dumps({"by": "JØ", "songs": {"default.mp3": "We Are Who We Choose",
    "plume_de_chocobo.mp3": {"title": "Plume de Chocobo (Les Ailes de l’Envol)", "by": "JØ and Nox"}}}), encoding="utf-8")
(press / "plume.json").write_text(json.dumps({"name": "Plume de Chocobo", "sound": "plume_de_chocobo.mp3"}))
env = dict(os.environ, VANASYNC_LAUNCHER_DIR=str(press))
srv = subprocess.Popen([sys.executable, str(ROOT / "server.py"), "--port", "0", "--no-open", "--data", data,
                        "--game-port", "0"], stdout=subprocess.PIPE, text=True, env=env)
origin = srv.stdout.readline().strip().split()[-1]
errors = []
try:
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=False,
                                    args=["--autoplay-policy=no-user-gesture-required"])
        page = browser.new_context(no_viewport=True).new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(origin + "/"); page.wait_for_selector("#track"); time.sleep(2.5)
        page.reload(); page.wait_for_selector("#track"); time.sleep(1.5)
        lib = page.evaluate("fetch('/api/library').then(r => r.json())")
        launcher = {k: v for k, v in lib["tracks"].items() if v["origin"] == "launcher"}
        check("two launcher entries", len(launcher) == 2, [v["title"] for v in launcher.values()])
        mount = lib["tracks"].get("a81fc81a119fc68167cbd5a902bdd059", {})
        check("original Mount Plume unchanged", mount.get("title") == "Plume de Chocobo (Les Ailes de l’Envol) (Mount Theme)"
              and mount.get("origin") == "bundled")
        listen_before = page.evaluate("JSON.parse(localStorage.getItem('vanasync.settings.v1')||'{}').listen")
        page.click("#library-section > summary")
        section = page.locator("#library h3:has-text('Launcher Collection')")
        check("album section in the library", section.count() == 1)
        tags = page.locator("#library li .tag")
        check("each launcher song labelled Launcher", tags.count() == 2)
        check("label once in titles", all(v["title"].count("(Launcher Version)") == 1 for v in launcher.values()))
        page.fill("#library-search", "plume launcher")
        visible = page.locator("#library li:visible").all_inner_texts()
        check("search finds the launcher Plume only", len(visible) == 1 and "Launcher Version" in visible[0], visible)
        page.screenshot(path=str(SHOTS / "8-launcher-search.png"), full_page=True)
        page.fill("#library-search", "")
        page.click("#launcher-refresh"); time.sleep(1)
        check("manual check says up to date", "up to date" in page.locator("#notice, .notice").first.inner_text().lower()
              if page.locator("#notice, .notice").count() else False)
        # a new theme arrives while the player is open
        shutil.copy(pack / "Beyond the Next Hill.mp3", press / "chronicle_roots.mp3")
        notes = json.loads((press / "music.json").read_text(encoding="utf-8")); notes["songs"]["chronicle_roots.mp3"] = "Roots"
        (press / "music.json").write_text(json.dumps(notes), encoding="utf-8")
        for _ in range(30):
            time.sleep(0.5)
            if page.locator("#library li:has-text('Roots (Launcher Version)')").count(): break
        check("new launcher song shows up by itself", page.locator("#library li:has-text('Roots (Launcher Version)')").count() == 1)
        listen_after = page.evaluate("JSON.parse(localStorage.getItem('vanasync.settings.v1')||'{}').listen")
        check("mode not changed by the new song", listen_before == listen_after, (listen_before, listen_after))
        page.screenshot(path=str(SHOTS / "9-launcher-collection.png"), full_page=True)
        # album in Playlist mode, station in Radio (unticked)
        page.click("[data-listen=playlist]")
        options = page.locator("#active-list option").all_inner_texts()
        check("album offered in Playlist", any("Launcher Collection" in o for o in options), options)
        page.select_option("#active-list", "set:L001"); time.sleep(0.5)
        check("album plays its three songs", page.locator("#playlist li").count() == 3)
        page.click("[data-listen=radio]"); time.sleep(0.3)
        box = page.locator("#radio-albums label:has-text('Launcher Collection') input")
        check("Radio station offered, not ticked", box.count() == 1 and not box.is_checked())
        check("no new HUD settings", page.locator("#hud-section input").count() == 9, page.locator("#hud-section input").count())
        check("no page errors", not errors, errors)
        browser.close()
finally:
    srv.terminate()
print(f"{sum(ok for _, ok in results)}/{len(results)} passed")
