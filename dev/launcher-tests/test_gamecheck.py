"""launcher_gamecheck: the "Check game files..." button (2026-12-03, Syfin). No window, no download: stand-ins.

    python dev/launcher-tests/test_gamecheck.py"""
import os
import shutil
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_gamecheck as GC   # noqa: E402

MANIFEST = {"format": 1, "tag": "game-test", "files": [{"path": "ffxi/x"}], "bundles": [{"name": "a.zip", "size": 3 * 2**30}]}


class Button:
    def __init__(self):
        self.states = []

    def configure(self, state):
        self.states.append(state)


class Progress:
    def __init__(self):
        self.calls = []

    def start(self, _speed):
        self.calls.append("start")

    def stop(self):
        self.calls.append("stop")


class App:
    def __init__(self, cfg):
        self.cfg, self.running, self.said = cfg, False, []
        self.play_btn, self.progress, self.age_checked = Button(), Progress(), True

    def say(self, text):
        self.said.append(text)

    def after(self, _ms, call):
        call()


class Check(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.ffxi, self.viewer = os.path.join(self.root, "FINAL FANTASY XI"), os.path.join(self.root, "PlayOnlineViewer")
        os.makedirs(self.ffxi)
        os.makedirs(self.viewer)
        self.app = App({"ffxi_client_dir": self.ffxi, "pol_dir": self.viewer})
        self.asked, self.told, self.updates = [], [], []
        self.answer = True

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def go(self, fetch=None, update=None):
        def ask(text):
            self.asked.append(text)
            return self.answer

        def default_update(kit, ffxi, viewer, log, context, manifest):
            self.updates.append((kit, ffxi, viewer, manifest["tag"]))
            log("The game is up to date (3 files updated).")

        return GC.start(self.app, "KIT", ask=ask, notify=self.told.append, fetch_manifest=fetch or (lambda context, timeout: MANIFEST),
                        update=update or default_update, in_thread=False)

    def test_yes_checks_the_game_and_gives_play_back(self):
        self.assertTrue(self.go())
        self.assertEqual(self.updates, [("KIT", self.ffxi, self.viewer, "game-test")])
        self.assertIn("at most 3.0 GB", self.asked[0])
        self.assertEqual(self.app.said[-1], GC.DONE)
        self.assertEqual(self.app.play_btn.states, ["disabled", "normal"])
        self.assertEqual(self.app.progress.calls, ["start", "stop"])
        self.assertFalse(self.app.age_checked)                      # PLAY looks at the game's version again
        self.assertEqual(self.told, [])

    def test_no_does_nothing(self):
        self.answer = False
        self.assertFalse(self.go())
        self.assertEqual((self.updates, self.app.play_btn.states, self.app.said), ([], [], []))

    def test_not_while_the_game_runs(self):
        self.app.running = True
        self.assertFalse(self.go())
        self.assertEqual((self.told, self.asked, self.updates), ([GC.RUNNING], [], []))

    def test_no_game_folder(self):
        self.app.cfg["ffxi_client_dir"] = os.path.join(self.root, "gone")
        self.assertFalse(self.go())
        self.assertEqual((self.told, self.asked), ([GC.NO_FOLDER], []))

    def test_list_cannot_be_reached(self):
        def offline(context, timeout):
            raise OSError("no connection")

        self.assertFalse(self.go(fetch=offline))
        self.assertIn("could not be reached (no connection)", self.told[0])
        self.assertEqual(self.asked, [])

    def test_a_failed_check_says_so_and_gives_play_back(self):
        def broken(kit, ffxi, viewer, log, context, manifest):
            raise RuntimeError("gamefiles-01.zip didn't download correctly (it was removed). Try again.")

        self.assertTrue(self.go(update=broken))
        self.assertIn("Could not finish checking the game files: gamefiles-01.zip", self.app.said[-1])
        self.assertEqual(self.app.play_btn.states, ["disabled", "normal"])


if __name__ == "__main__":
    unittest.main()
