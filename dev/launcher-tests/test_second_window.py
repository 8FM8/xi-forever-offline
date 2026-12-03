"""launcher_second_window: the dualbox window's size and mode on OPTIONS > Graphics (2026-12-03, Hasuko).

    python dev/launcher-tests/test_second_window.py
The last class needs tkinter and a screen (on Linux: xvfb-run -a python3 ...); without them it is skipped."""
import os
import shutil
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_core as core          # noqa: E402
import launcher_second_window as SW   # noqa: E402

MAIN = ("[ashita.launcher]\r\nname = xiforever\r\n\r\n[ashita.boot]\r\ncommand = --server 127.0.0.1 --user player1 --pass one\r\n"
        "script = xiforever.txt\r\n\r\n[ffxi.registry]\r\n0001 = 2560\r\n0002 = 1440\r\n0034 = 3\r\n0037 = 2560\r\n0038 = 1440\r\n")
SECOND = ("[ashita.launcher]\r\nname = xiforever\r\n\r\n[ashita.boot]\r\ncommand = --server 127.0.0.1 --user player2 --pass two\r\n"
          "script = dualbox.txt\r\n\r\n[ashita.window.startpos]\r\nx = -1\r\ny = -1\r\n\r\n[ffxi.registry]\r\n0000 = 0\r\n0001 = 1280\r\n"
          "0002 = 720   ; height\r\n0003 = 1024\r\n0004 = 1024\r\n0017 = 0\r\n0018 = 0\r\n0034 = 1\r\n0035 = 0\r\n0036 = 0\r\n0037 = 1280\r\n"
          "0038 = 720\r\n0040 = 0\r\n0042 = C:\\Games\\FFXI\r\n\r\n[ashita.polplugins]\r\nsandbox = 0\r\n")


def read(path):
    with open(path, "rb") as f:
        return f.read()


class Kit:
    """A stand-in Ashita folder with a main and a second boot file."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.ashita = os.path.join(self.root, "ashita")
        boot = os.path.join(self.ashita, "config", "boot")
        os.makedirs(boot)
        self.main, self.second = os.path.join(boot, "xiforever.ini"), os.path.join(boot, "xiforever2.ini")
        for path, text in ((self.main, MAIN), (self.second, SECOND)):
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        self.cfg = {"ashita_boot": "xiforever.ini", "ashita_boot2": "xiforever2.ini"}

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)


class Files(Kit, unittest.TestCase):
    def test_not_set_up_means_no_path(self):
        self.assertEqual(SW.boot_path(self.ashita, {"ashita_boot": "xiforever.ini", "ashita_boot2": "missing.ini"}), "")
        self.assertEqual(SW.boot_path("", self.cfg), "")
        os.remove(self.second)
        self.assertEqual(SW.boot_path(self.ashita, self.cfg), "")

    def test_path_from_config_or_setups_own_name(self):
        self.assertEqual(SW.boot_path(self.ashita, self.cfg), self.second)
        self.assertEqual(SW.boot_path(self.ashita, {"ashita_boot": "xiforever.ini"}), self.second)       # setup's default name
        self.assertEqual(SW.boot_path(None, dict(self.cfg, ashita_dir=self.ashita)), self.second)

    def test_reads_what_setup_made(self):
        self.assertEqual(SW.read(self.second, core), {"screen_w": 1280, "screen_h": 720, "menu_w": 1280, "menu_h": 720, "window_mode": 1})

    def test_only_the_five_lines_change(self):
        main_before = read(self.main)
        wanted = SW.parse(core, "1600", " 900 ", "1600", "900", "Windowed")
        self.assertTrue(SW.write(self.second, wanted, core))
        expected = SECOND.replace("0001 = 1280", "0001 = 1600").replace("0002 = 720   ; height", "0002 = 900   ; height") \
                         .replace("0037 = 1280", "0037 = 1600").replace("0038 = 720", "0038 = 900")
        self.assertEqual(read(self.second), expected.encode())          # every other byte as it was, CRLF kept
        self.assertEqual(read(self.main), main_before)                  # the main window's file is never touched
        self.assertEqual(read(self.second + ".before-graphics"), SECOND.encode())
        self.assertEqual(SW.read(self.second, core), wanted)

    def test_same_values_do_not_write_again(self):
        wanted = SW.parse(core, 1280, 720, 1280, 720, 1)
        stamp = os.stat(self.second).st_mtime_ns
        self.assertFalse(SW.write(self.second, wanted, core))
        self.assertEqual(os.stat(self.second).st_mtime_ns, stamp)
        self.assertFalse(os.path.exists(self.second + ".before-graphics"))

    def test_backup_is_made_once(self):
        SW.write(self.second, SW.parse(core, 1600, 900, 1600, 900, 1), core)
        SW.write(self.second, SW.parse(core, 1920, 1080, 1920, 1080, 1), core)
        self.assertEqual(read(self.second + ".before-graphics"), SECOND.encode())

    def test_borderless_starts_at_the_corner_and_back(self):
        SW.write(self.second, SW.parse(core, 1920, 1080, 1920, 1080, "Borderless window"), core)
        text = read(self.second).decode()
        self.assertIn("[ashita.window.startpos]\r\nx = 0\r\ny = 0\r\n", text)
        self.assertIn("0034 = 3", text)
        SW.write(self.second, SW.parse(core, 1920, 1080, 1920, 1080, "Windowed"), core)
        self.assertIn("[ashita.window.startpos]\r\nx = -1\r\ny = -1\r\n", read(self.second).decode())

    def test_missing_lines_are_added_inside_the_section_and_others_left(self):
        short = "[ffxi.registry]\n0001 = 800\n0003 = -1\n0018 = -1\n\n[ashita.polplugins]\nsandbox = 0\n"
        with open(self.second, "w", encoding="utf-8", newline="") as f:
            f.write(short)
        SW.write(self.second, SW.parse(core, 1600, 900, 800, 450, "Fullscreen"), core)
        self.assertEqual(read(self.second).decode(),
                         "[ffxi.registry]\n0001 = 1600\n0003 = -1\n0018 = -1\n0002 = 900\n0034 = 0\n0037 = 800\n0038 = 450\n\n"
                         "[ashita.polplugins]\nsandbox = 0\n")              # -1 (the game's own) lines are not filled in

    def test_no_registry_section_is_an_error_not_a_write(self):
        with open(self.second, "w", encoding="utf-8", newline="") as f:
            f.write("[ashita.boot]\nscript = dualbox.txt\n")
        before = read(self.second)
        with self.assertRaises(RuntimeError):
            SW.write(self.second, SW.parse(core, 1600, 900, 1600, 900, 1), core)
        self.assertEqual(read(self.second), before)

    def test_parse_refuses_what_is_not_a_whole_number_or_a_mode(self):
        for bad in ("", "abc", "12.5", None):
            with self.assertRaises(ValueError):
                SW.parse(core, bad, 900, 1600, 900, 1)
        for bad in ("Sideways", 2, 7):
            with self.assertRaises(ValueError):
                SW.parse(core, 1600, 900, 1600, 900, bad)

    def test_parse_keeps_sizes_inside_the_games_limits(self):
        got = SW.parse(core, 100, 99999, 10, 99999, 0)
        self.assertEqual(got, {"screen_w": 640, "screen_h": 4320, "menu_w": 320, "menu_h": 4320, "window_mode": 0})

    def test_saved_text_warns_when_the_menu_has_another_shape(self):
        same = SW.parse(core, 1600, 900, 800, 450, 1)
        self.assertEqual(SW.saved_text(same, core), "Saved: 1600 x 900, windowed.")
        self.assertIn("different shape", SW.saved_text(SW.parse(core, 1600, 900, 1024, 768, 1), core))

    def test_setups_own_command_and_the_row_agree(self):
        """python setup_dualbox.py window 1600 900 (the old way) and the row leave the same five values."""
        import setup_dualbox
        other = self.second + ".cli"
        shutil.copy2(self.second, other)
        cfg = dict(self.cfg, ashita_dir=self.ashita, ashita_boot2=os.path.basename(other))
        setup_dualbox.set_window(cfg, 1600, 900, "borderless", core)
        SW.write(self.second, SW.parse(core, 1600, 900, 1600, 900, 3), core)
        self.assertEqual(SW.read(other, core), SW.read(self.second, core))

    def test_before_start_saves_the_row_and_survives_no_row(self):
        calls = []

        class RowStandIn:
            def save(self):
                calls.append("saved")

        class Tab:
            second_row = RowStandIn()

        class App:
            graphics_tab = Tab()

        SW.before_start(App())
        self.assertEqual(calls, ["saved"])
        App.graphics_tab = None
        SW.before_start(App())                      # no Graphics page (no boot file): nothing to do, no error
        SW.before_start(object())


class RowOnThePage(Kit, unittest.TestCase):
    LOOK = {"bg": "#0a1118", "fg": "#e9f1f5", "dim": "#8aa0ad", "panel": "#101c28", "font": "TkDefaultFont"}

    def setUp(self):
        super().setUp()
        try:
            import tkinter as tk
            self.app = tk.Tk()
        except Exception as problem:                 # no tkinter, or no screen
            super().tearDown()
            self.skipTest(f"no Tk here ({problem})")
        self.app.cfg, self.app.ashita = dict(self.cfg), self.ashita
        self.page = tk.Frame(self.app)
        self.page.pack()

    def tearDown(self):
        self.app.destroy()
        super().tearDown()

    def row(self):
        row = SW.make_row(self.page, core, self.LOOK)
        row.pack()
        self.app.update()
        return row

    def test_shows_the_file_and_saves_a_change(self):
        row = self.row()
        self.assertEqual((row.v["screen_w"].get(), row.v["screen_h"].get(), row.window.get()), ("1280", "720", "Windowed"))
        self.assertEqual(row.status.get(), "")
        row.v["screen_w"].set("1600")
        row.v["screen_h"].set("900")
        self.assertTrue(row.save())
        self.assertEqual(SW.read(self.second, core)["screen_w"], 1600)
        self.assertEqual(row.status.get(), "Saved: 1600 x 900, windowed.")      # the menu (1280 x 720) has the same shape
        row.v["menu_w"].set("1024")
        row.v["menu_h"].set("768")
        row.save()
        self.assertIn("different shape", row.status.get())

    def test_match_screen_and_mode(self):
        row = self.row()
        row.v["screen_w"].set("1920")
        row.v["screen_h"].set("1200")
        row.match_menu()
        row.window.set("Borderless window")
        row.save()
        self.assertEqual(SW.read(self.second, core), {"screen_w": 1920, "screen_h": 1200, "menu_w": 1920, "menu_h": 1200, "window_mode": 3})
        self.assertEqual(row.status.get(), "Saved: 1920 x 1200, borderless window.")

    def test_typing_nonsense_changes_nothing(self):
        row = self.row()
        before = read(self.second)
        row.v["screen_w"].set("wide")
        self.assertFalse(row.save())
        self.assertEqual(read(self.second), before)
        self.assertIn("whole numbers", row.status.get())
        row.v["screen_w"].set("1280")
        self.assertFalse(row.save())                                 # back to what the file says: the notice goes away
        self.assertEqual(row.status.get(), "")

    def test_out_of_range_shows_what_was_saved(self):
        row = self.row()
        row.v["screen_w"].set("100")
        row.v["menu_w"].set("100")
        row.save()
        self.assertEqual((row.v["screen_w"].get(), row.v["menu_w"].get()), ("640", "320"))

    def test_not_set_up_is_said_and_the_boxes_are_off(self):
        os.remove(self.second)
        row = self.row()
        self.assertEqual(row.status.get(), SW.NOT_SET_UP)
        self.assertEqual(str(row.mode_box.cget("state")), "disabled")
        self.assertFalse(row.save())
        with open(self.second, "w", encoding="utf-8", newline="") as f:      # DUALBOX set it up while the launcher was open
            f.write(SECOND)
        row.load()
        self.assertEqual(row.status.get(), "")
        self.assertEqual(str(row.mode_box.cget("state")), "readonly")
        self.assertEqual(row.v["screen_w"].get(), "1280")


if __name__ == "__main__":
    unittest.main()
