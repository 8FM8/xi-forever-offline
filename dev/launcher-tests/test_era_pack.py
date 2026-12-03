"""launcher_era_pack: the era game files follow the game's version (2026-12-03; Wolf, Hexblood, Syfin).

    python dev/launcher-tests/test_era_pack.py
The last class uses the real files: the kit's own Era-DATs, client-patches and launcher_client.homepoints(), and the
other set downloaded once into a folder named by XIFO_ERA_REAL (<folder>/new/ROM/..., <folder>/old/ROM/... for the five
files the launcher renumbers). Without that folder it is skipped."""
import json
import os
import shutil
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_era_pack as EP   # noqa: E402

OCT, NOV = (2026, 10, 5), (2026, 11, 2)


def entry(old, new):
    return {"old": [len(old), EP.blob_sha(old)], "new": [len(new), EP.blob_sha(new)]}


class Small(unittest.TestCase):
    """Three ordinary files and one the launcher renumbers, a few bytes each."""
    OLD = {"ROM/20/17.DAT": b"old home point", "ROM/24/40.DAT": b"old dialog", "ROM/175/35.DAT": b"old key items",
           "ROM/20/37.DAT": b"old numbers 0010"}
    NEW = {"ROM/20/17.DAT": b"new home point!", "ROM/24/40.DAT": b"new dialog!!", "ROM/175/35.DAT": b"new key items..",
           "ROM/20/37.DAT": b"new numbers 0009"}
    SHIFTED = b"old numbers 0009"                 # what launcher_era_shift makes of the old file

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.kit, self.game = os.path.join(self.root, "kit"), os.path.join(self.root, "game")
        os.makedirs(os.path.join(self.kit, "dat-backup"))
        self.manifest = {"repo": "phoenixffxi/Era-DATs",
                         "old": {"commit": "a" * 40, "game": "October 2026"},
                         "new": {"commit": "b" * 40, "game": "November 2026", "from_build": [2026, 10, 26]},
                         "launcher_changes": ["ROM/20/37.DAT"],
                         "files": {rel: entry(self.OLD[rel], self.NEW[rel]) for rel in self.OLD}}
        self.asked, self.said = [], []
        self.put(self.OLD)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def path(self, top, rel):
        return os.path.join(top, *rel.split("/"))

    def put(self, files, game_note=b""):
        for rel, data in files.items():
            for where, content in ((self.path(os.path.join(self.kit, "Era-DATs"), rel), data),
                                   (self.path(self.game, rel), data + game_note)):
                os.makedirs(os.path.dirname(where), exist_ok=True)
                with open(where, "wb") as handle:
                    handle.write(content)

    def read(self, top, rel):
        with open(self.path(top, rel), "rb") as handle:
            return handle.read()

    def kit_files(self):
        return {rel: self.read(os.path.join(self.kit, "Era-DATs"), rel) for rel in self.OLD}

    def game_files(self):
        return {rel: self.read(self.game, rel) for rel in self.OLD}

    def fetch(self, url):
        self.asked.append(url)
        commit, rel = url.split("/Era-DATs/", 1)[1].split("/", 1)
        return (self.NEW if commit == "b" * 40 else self.OLD)[rel]

    def run_it(self, build, fetch=None):
        return EP.apply(self.kit, self.game, log=self.said.append, fetch=fetch or self.fetch, build=build, manifest=self.manifest)

    def test_november_game_with_the_october_set_gets_the_november_set(self):
        self.put(self.OLD, game_note=b" + our patches")          # the game's copies carry the launcher's own changes
        note = self.run_it(NOV)
        self.assertEqual(self.kit_files(), self.NEW)
        self.assertEqual(self.game_files(), self.NEW)             # untouched era files; the steps after this one patch them again
        self.assertIn("4 file(s) replaced with the set for the November 2026 game version", note)
        self.assertIn("your game is the November 2026 version", self.said[0])
        self.assertEqual(len(self.asked), 4)
        self.assertTrue(all("/" + "b" * 40 + "/" in url for url in self.asked))
        self.assertFalse(os.path.exists(os.path.join(self.kit, "downloads", "era-pack", "b" * 12)))   # tidied
        self.asked.clear()
        self.assertIsNone(self.run_it(NOV))                       # second PLAY: quiet, nothing downloaded
        self.assertEqual(self.asked, [])

    def test_october_game_with_the_october_set_is_left_alone_even_renumbered(self):
        with open(self.path(os.path.join(self.kit, "Era-DATs"), "ROM/20/37.DAT"), "wb") as handle:
            handle.write(self.SHIFTED)                            # launcher_era_shift has been at it
        self.assertIsNone(self.run_it(OCT))
        self.assertEqual(self.asked, [])
        self.assertEqual(self.read(os.path.join(self.kit, "Era-DATs"), "ROM/20/37.DAT"), self.SHIFTED)

    def test_november_game_already_on_the_november_set(self):
        self.put(self.NEW)
        self.assertIsNone(self.run_it(NOV))
        self.assertEqual(self.asked, [])

    def test_november_game_whose_renumbered_file_is_still_the_october_one(self):
        self.put(self.NEW)
        with open(self.path(os.path.join(self.kit, "Era-DATs"), "ROM/20/37.DAT"), "wb") as handle:
            handle.write(self.SHIFTED)                            # the other three are right, this one is not
        self.run_it(NOV)
        self.assertEqual(self.kit_files(), self.NEW)
        self.assertEqual(len(self.asked), 1)

    def test_october_game_with_the_november_set_goes_back(self):
        self.put(self.NEW)
        note = self.run_it(OCT)
        self.assertEqual(self.kit_files(), self.OLD)
        self.assertEqual(self.game_files(), self.OLD)
        self.assertIn("October 2026 game version", note)

    def test_no_connection_changes_nothing_and_says_so(self):
        before = (self.kit_files(), self.game_files())

        def offline(url):
            raise OSError("no connection")

        note = self.run_it(NOV, fetch=offline)
        self.assertEqual((self.kit_files(), self.game_files()), before)
        self.assertIn("could not be downloaded (no connection)", note)
        self.assertIn("tried again at the next PLAY", note)
        self.assertFalse(os.path.exists(os.path.join(self.kit, EP.MARKER)))
        self.assertIn("4 file(s) replaced", self.run_it(NOV))     # the next PLAY, online again

    def test_one_bad_download_changes_nothing(self):
        before = (self.kit_files(), self.game_files())

        def one_bad(url):
            return b"an error page" if url.endswith("ROM/175/35.DAT") else self.fetch(url)

        note = self.run_it(NOV, fetch=one_bad)
        self.assertEqual((self.kit_files(), self.game_files()), before)
        self.assertIn("ROM/175/35.DAT did not arrive as listed", note)
        self.asked.clear()
        self.assertIn("4 file(s) replaced", self.run_it(NOV))
        self.assertEqual(len(self.asked), 2)                      # the two that arrived before the bad one were kept

    def test_a_kept_home_point_copy_is_replaced_too(self):
        keep = self.path(os.path.join(self.kit, "backups", "homepoint-events"), "ROM/20/17.DAT")
        os.makedirs(os.path.dirname(keep))
        with open(keep, "wb") as handle:
            handle.write(self.OLD["ROM/20/17.DAT"])
        self.run_it(NOV)
        with open(keep, "rb") as handle:
            self.assertEqual(handle.read(), self.NEW["ROM/20/17.DAT"])
        self.assertFalse(os.path.exists(self.path(os.path.join(self.kit, "backups", "homepoint-events"), "ROM/24/40.DAT")))

    def test_a_game_folder_that_cannot_be_written_changes_nothing(self):
        before = self.kit_files()
        real_copy = shutil.copyfile

        def refuse_game(source, place):
            if place.startswith(self.game):
                raise PermissionError(13, "Access is denied", place)
            return real_copy(source, place)

        shutil.copyfile = refuse_game
        try:
            with self.assertRaises(PermissionError):              # launcher_client.run_steps says "run as administrator once"
                self.run_it(NOV)
        finally:
            shutil.copyfile = real_copy
        self.assertEqual(self.kit_files(), before)
        left = [name for top in (self.kit, self.game) for _d, _s, names in os.walk(top) for name in names if name.endswith(EP.STAGED)]
        self.assertEqual(left, [])

    def test_no_era_install_or_unknown_game_version_does_nothing(self):
        self.assertIsNone(self.run_it(None))
        shutil.rmtree(os.path.join(self.kit, "dat-backup"))
        self.assertIsNone(self.run_it(NOV))
        self.assertEqual(self.asked, [])

    def test_a_file_touched_after_the_last_look_is_looked_at_again(self):
        self.run_it(NOV)
        place = self.path(os.path.join(self.kit, "Era-DATs"), "ROM/24/40.DAT")
        with open(place, "wb") as handle:
            handle.write(self.OLD["ROM/24/40.DAT"])               # a reinstall of the era pack put an old file back
        self.asked.clear()
        self.assertIn("1 file(s) replaced", self.run_it(NOV))
        self.assertEqual(self.kit_files(), self.NEW)

    def test_wanted_pack(self):
        self.assertEqual(EP.wanted_pack((2026, 10, 25), self.manifest), "old")
        self.assertEqual(EP.wanted_pack((2026, 10, 26), self.manifest), "new")
        self.assertEqual(EP.wanted_pack([2026, 12, 9], self.manifest), "new")
        self.assertIsNone(EP.wanted_pack(None, self.manifest))


class TheList(unittest.TestCase):
    def test_the_shipped_list(self):
        manifest = EP.load_manifest(KIT)
        self.assertEqual(len(manifest["files"]), 73)
        self.assertEqual(len(manifest["old"]["commit"]), 40)
        self.assertEqual(len(manifest["new"]["commit"]), 40)
        self.assertTrue(set(manifest["launcher_changes"]) <= set(manifest["files"]))
        import launcher_game
        self.assertEqual(tuple(manifest["new"]["from_build"]), launcher_game.TARGET_OFFSET_NOV)
        with open(os.path.join(KIT, "era_npc_shift.json"), encoding="utf-8") as handle:
            shift = json.load(handle)
        named = json.dumps(shift)
        for rel in manifest["launcher_changes"]:                  # the five files launcher_era_shift renumbers
            self.assertIn(rel, named)
        for versions in manifest["files"].values():
            self.assertNotEqual(versions["old"][1], versions["new"][1])


class RealFiles(unittest.TestCase):
    """The kit's real October set -> the real November set, then the launcher's own renumbering and Home Point steps."""

    def setUp(self):
        self.real = os.environ.get("XIFO_ERA_REAL", "")
        if not os.path.isdir(os.path.join(self.real, "new")) or not os.path.isdir(os.path.join(KIT, "Era-DATs")):
            self.skipTest("no real files here (XIFO_ERA_REAL)")
        self.manifest = EP.load_manifest(KIT)
        self.root = tempfile.mkdtemp()
        self.kit, self.game = os.path.join(self.root, "kit"), os.path.join(self.root, "game")
        os.makedirs(os.path.join(self.kit, "dat-backup"))
        shutil.copytree(os.path.join(KIT, "client-patches"), os.path.join(self.kit, "client-patches"))
        for name in ("era_npc_shift.json", "launcher_era_shift.py", "launcher_era_pack.py"):
            shutil.copy2(os.path.join(KIT, name), os.path.join(self.kit, name))
        for rel in self.manifest["files"]:
            source = os.path.join(KIT, "Era-DATs", *rel.split("/"))
            for top in (os.path.join(self.kit, "Era-DATs"), self.game):
                place = os.path.join(top, *rel.split("/"))
                os.makedirs(os.path.dirname(place), exist_ok=True)
                shutil.copy2(source, place)
        self.asked = []

    def tearDown(self):
        if getattr(self, "root", None):
            shutil.rmtree(self.root, ignore_errors=True)

    def fetch(self, url):
        self.asked.append(url)
        commit, rel = url.split("/Era-DATs/", 1)[1].split("/", 1)
        if commit == self.manifest["new"]["commit"]:
            source = os.path.join(self.real, "new", *rel.split("/"))
        else:
            source = os.path.join(self.real, "old", *rel.split("/"))
            if not os.path.isfile(source):
                source = os.path.join(KIT, "Era-DATs", *rel.split("/"))     # the kit's own copy is the untouched old file
        with open(source, "rb") as handle:
            return handle.read()

    def sha(self, top, rel):
        with open(os.path.join(top, *rel.split("/")), "rb") as handle:
            return EP.blob_sha(handle.read())

    def test_november_game_then_the_launchers_own_steps(self):
        import launcher_client
        import launcher_era_shift
        said = []
        # a PLAY before this fix: Home Points patched from the old set, the old files kept in backups/homepoint-events
        first = launcher_client.homepoints(self.kit, self.game, log=said.append)
        crystals = first.split("is back on ")[1].split(".")[0]      # "115 crystal(s) in 23 file(s)": the Home Point files among the 73
        self.assertNotIn("skipped", first)
        kept = os.path.join(self.kit, "backups", "homepoint-events")
        self.assertTrue(os.path.isdir(kept))

        note = EP.apply(self.kit, self.game, log=said.append, fetch=self.fetch, build=NOV)
        self.assertIn("73 file(s) replaced with the set for the November 2026 game version", note)
        era = os.path.join(self.kit, "Era-DATs")
        for rel, versions in self.manifest["files"].items():
            self.assertEqual(self.sha(era, rel), versions["new"][1], rel)
            self.assertEqual(self.sha(self.game, rel), versions["new"][1], rel)
            if os.path.isfile(os.path.join(kept, *rel.split("/"))):
                self.assertEqual(self.sha(kept, rel), versions["new"][1], "kept " + rel)

        # the renumbering finds nothing to do on the November set, in the kit and in the game
        self.assertEqual(launcher_era_shift.fix_folder(era, log=said.append), 0)
        self.assertEqual(launcher_era_shift.fix_folder(self.game, log=said.append), 0)
        # the Home Point window goes back on all 120 crystals of the new files, and a second look is quiet
        second = launcher_client.homepoints(self.kit, self.game, log=said.append)
        self.assertIn(crystals, second or "")                       # every crystal the old files had, on the new files
        self.assertNotIn("skipped", second)
        self.assertIsNone(launcher_client.homepoints(self.kit, self.game, log=said.append))
        # and the next PLAY downloads nothing
        self.asked.clear()
        self.assertIsNone(EP.apply(self.kit, self.game, log=said.append, fetch=self.fetch, build=NOV))
        self.assertEqual(self.asked, [])

    def test_october_game_is_left_alone_and_a_november_set_goes_back(self):
        self.assertIsNone(EP.apply(self.kit, self.game, log=lambda _l: None, fetch=self.fetch, build=OCT))
        self.assertEqual(self.asked, [])
        EP.apply(self.kit, self.game, log=lambda _l: None, fetch=self.fetch, build=NOV)
        self.asked.clear()
        note = EP.apply(self.kit, self.game, log=lambda _l: None, fetch=self.fetch, build=OCT)
        self.assertIn("73 file(s) replaced with the set for the October 2026 game version", note)
        era = os.path.join(self.kit, "Era-DATs")
        for rel, versions in self.manifest["files"].items():
            self.assertEqual(self.sha(era, rel), versions["old"][1], rel)


if __name__ == "__main__":
    unittest.main()
