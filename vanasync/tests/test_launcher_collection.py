"""(0.5.0) The Launcher Collection (J's Launcher Collection Integration handoff): the launcher's songs as one official
album, reconciled with the launcher's own folder. Runs on a stand-in launcher folder (never the real kit's)."""
import http.client
import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402

MP3 = b"\xff\xfb\x90\x64" + bytes(412)
NOTES = {"by": "JØ", "songs": {
    "default.mp3": "We Are Who We Choose",
    "plume_de_chocobo.mp3": {"title": "Plume de Chocobo (Les Ailes de l’Envol)", "by": "JØ and Nox"},
    "no_signal_all_vibes.mp3": "No Signal, All Vibes",
    "no_signal_all_vibes__until-2026-12-02.mp3": "No Signal, All Vibes",
    "windurst_theme.mp3": {"title": "", "by": ""}}}


def song(n):
    return MP3 + b"song-%d" % n


class LauncherCollectionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.press, self.data = root / "press", root / "data"
        self.press.mkdir()
        self.data.mkdir()
        (self.press / "music.json").write_text(json.dumps(NOTES, ensure_ascii=False), encoding="utf-8")
        (self.press / "plume.json").write_text(json.dumps({"name": "Plume de Chocobo", "sound": "plume_de_chocobo.mp3"}),
                                               encoding="utf-8")
        (self.press / "default.mp3").write_bytes(song(1))
        (self.press / "no_signal_all_vibes.mp3").write_bytes(song(2))
        (self.press / "no_signal_all_vibes__until-2026-12-02.mp3").write_bytes(song(2))   # the same recording twice
        (self.press / "windurst_theme.mp3").write_bytes(song(3))
        self.catalog = server.Catalog(self.data)
        # a track VanaSync already has: the launcher's Plume is the very same recording
        self.plume = song(4)
        self.original, _, _ = self.catalog.add("Plume de Chocobo.mp3", len(self.plume), io.BytesIO(self.plume),
                                               track_id="a81fc81a119fc68167cbd5a902bdd059")
        (self.press / "plume_de_chocobo.mp3").write_bytes(self.plume)
        self.shared = {self.original: {"set": "G005", "group": "gameplay", "no": 1, "title": "Plume de Chocobo (Mount Theme)",
                                       "artist": "J-NULL & NOX", "album": "Melodies of Forever", "role": "mount"}}

    def collection(self):
        return server.LauncherCollection(self.catalog, self.press)

    def launcher_tracks(self):
        return {k: v for k, v in self.catalog.library(self.shared).items() if v["origin"] == "launcher"}

    def test_every_launcher_song_is_accounted_for_once(self):
        result = self.collection().sync()
        self.assertEqual(result["problems"], [])
        tracks = self.launcher_tracks()
        files = sorted(f for t in tracks.values() for f in t["launcher"]["files"])
        self.assertEqual(files, sorted(p.name for p in self.press.glob("*.mp3")))
        self.assertEqual(len(tracks), 4)        # five files, the twice-shipped song once
        self.assertEqual({t["set"] for t in tracks.values()}, {"L001"})

    def test_overlapping_track_stays_and_the_launcher_copy_is_its_own(self):
        self.collection().sync()
        original = self.catalog.find(self.original)
        self.assertEqual(original.read_bytes(), self.plume)
        lib = self.catalog.library(self.shared)
        self.assertEqual(lib[self.original]["title"], "Plume de Chocobo (Mount Theme)")
        self.assertEqual(lib[self.original]["origin"], "bundled")
        copy = [k for k, v in self.launcher_tracks().items() if v["launcher"]["source"] == "plume_de_chocobo"][0]
        self.assertNotEqual(copy, self.original)
        self.assertEqual(self.catalog.find(copy).read_bytes(), self.plume)
        track = lib[copy]
        self.assertEqual(track["title"], "Plume de Chocobo (Les Ailes de l’Envol) (Launcher Version)")
        self.assertEqual(track["artist"], "JØ and Nox")
        self.assertEqual(track["launcher"]["themes"], ["Plume de Chocobo"])
        self.assertEqual(track["role"], "listening")

    def test_credits_come_from_the_launcher_and_nothing_is_invented(self):
        self.collection().sync()
        by_source = {v["launcher"]["source"]: v for v in self.launcher_tracks().values()}
        self.assertEqual(by_source["default"]["title"], "We Are Who We Choose (Launcher Version)")
        self.assertEqual(by_source["default"]["artist"], "JØ")
        self.assertEqual(by_source["windurst_theme"]["title"], "Windurst Theme (Launcher Version)")
        self.assertEqual(by_source["windurst_theme"]["artist"], "")      # music.json names nobody

    def test_repeated_refresh_and_restart_make_no_copies_and_no_second_label(self):
        first = self.collection()
        first.sync()
        ids = set(self.launcher_tracks())
        folders = len(list(self.catalog.tracks.iterdir()))
        for _ in range(3):
            self.assertEqual(first.sync(force=True)["added"], 0)
        again = self.collection()          # a restart: the mapping is read back from disk
        again.sync()
        self.assertEqual(set(self.launcher_tracks()), ids)
        self.assertEqual(len(list(self.catalog.tracks.iterdir())), folders)
        for track in self.launcher_tracks().values():
            self.assertEqual(track["title"].count("(Launcher Version)"), 1)
        self.assertEqual(server.launcher_title("Roots (Launcher Version)"), "Roots (Launcher Version)")

    def test_a_new_theme_arrives_by_itself(self):
        lc = self.collection()
        lc.sync()
        (self.press / "chronicle_roots.mp3").write_bytes(song(5))
        notes = dict(NOTES, songs=dict(NOTES["songs"], **{"chronicle_roots.mp3": "Roots"}))
        (self.press / "music.json").write_text(json.dumps(notes), encoding="utf-8")
        self.assertTrue(lc.check(now=time.monotonic() + 60))     # the folder changed: a refresh starts
        for _ in range(50):
            if any(t["launcher"]["source"] == "chronicle_roots" for t in self.launcher_tracks().values()):
                break
            time.sleep(0.05)
        roots = [t for t in self.launcher_tracks().values() if t["launcher"]["source"] == "chronicle_roots"]
        self.assertEqual([t["title"] for t in roots], ["Roots (Launcher Version)"])
        self.assertFalse(lc.check(now=time.monotonic() + 120))   # nothing changed since: no work

    def test_a_changed_theme_updates_only_its_launcher_copy(self):
        lc = self.collection()
        lc.sync()
        before = dict(self.launcher_tracks())
        (self.press / "default.mp3").write_bytes(song(6))
        result = lc.sync(force=True)
        self.assertEqual((result["added"], result["updated"]), (0, 1))
        after = self.launcher_tracks()
        self.assertEqual(set(after), set(before))
        changed = [k for k, v in after.items() if v["launcher"]["source"] == "default"][0]
        self.assertEqual(self.catalog.find(changed).read_bytes(), song(6))
        self.assertEqual(self.catalog.find(self.original).read_bytes(), self.plume)

    def test_two_different_recordings_under_one_name_stay_two(self):
        lc = self.collection()
        lc.sync()
        plain = [k for k, v in self.launcher_tracks().items() if v["launcher"]["source"] == "default"][0]
        (self.press / "default__until-2026-12-24.mp3").write_bytes(song(7))
        lc.sync(force=True)
        sources = sorted(v["launcher"]["source"] for v in self.launcher_tracks().values() if v["launcher"]["source"]
                         .startswith("default"))
        self.assertEqual(sources, ["default", "default#default__until-2026-12-24"])
        self.assertIn(plain, self.launcher_tracks())        # the plain one kept its entry

    def test_a_damaged_file_keeps_the_last_good_copy_and_recovers(self):
        lc = self.collection()
        lc.sync()
        track = [k for k, v in self.launcher_tracks().items() if v["launcher"]["source"] == "default"][0]
        (self.press / "default.mp3").write_bytes(b"<html>not a song</html>")
        result = lc.sync(force=True)
        self.assertEqual(result["problems"][0]["file"], "default.mp3")
        self.assertIn(track, self.catalog.list())
        self.assertEqual(self.catalog.find(track).read_bytes(), song(1))
        (self.press / "default.mp3").write_bytes(song(1))
        self.assertEqual(lc.sync(force=True)["problems"], [])
        self.assertIn(track, self.catalog.list())

    def test_an_interrupted_copy_keeps_the_last_catalog_and_tries_again(self):
        lc = self.collection()
        lc.sync()
        (self.press / "default.mp3").write_bytes(song(8))
        with mock.patch.object(server.LauncherCollection, "copy", side_effect=OSError("in use")):
            result = lc.sync(force=True)
        self.assertEqual(len(result["problems"]), 1)
        track = [k for k, v in self.launcher_tracks().items() if v["launcher"]["source"] == "default"][0]
        self.assertEqual(self.catalog.find(track).read_bytes(), song(1))      # the last copy still plays
        self.assertIsNone(lc.signature)                                       # so the next look tries again
        self.assertEqual(lc.sync()["updated"], 1)
        self.assertEqual(self.catalog.find(track).read_bytes(), song(8))

    def test_a_failed_refresh_keeps_everything(self):
        lc = self.collection()
        lc.sync()
        state = json.dumps(lc.state, sort_keys=True)
        with mock.patch.object(server.LauncherCollection, "notes", side_effect=RuntimeError("broken")):
            self.assertIn("error", lc.sync(force=True))
        self.assertEqual(json.dumps(lc.state, sort_keys=True), state)
        self.assertEqual(len(self.launcher_tracks()), 4)

    def test_a_song_that_leaves_the_launcher_is_kept_unavailable_and_comes_back(self):
        lc = self.collection()
        lc.sync()
        (self.press / "windurst_theme.mp3").rename(Path(self.tmp.name) / "elsewhere.mp3")
        self.assertEqual(lc.sync(force=True)["unavailable"], 1)
        gone = [k for k, v in self.launcher_tracks().items() if v["launcher"]["source"] == "windurst_theme"][0]
        self.assertTrue(self.launcher_tracks()[gone]["unavailable"])
        self.assertNotIn(gone, self.catalog.list())                    # not played
        self.assertIsNotNone(self.catalog.find(gone))                   # nothing deleted
        self.assertIn(self.original, self.catalog.list())               # the original is untouched
        (Path(self.tmp.name) / "elsewhere.mp3").rename(self.press / "windurst_theme.mp3")
        lc.sync(force=True)
        self.assertNotIn("unavailable", self.launcher_tracks()[gone])
        self.assertIn(gone, self.catalog.list())

    def test_only_the_launcher_folder_itself_is_read(self):
        (self.press / "private").mkdir()
        (self.press / "private" / "secret.mp3").write_bytes(song(9))
        (self.press / "notes.txt").write_text("x", encoding="utf-8")
        self.collection().sync()
        files = [f for t in self.launcher_tracks().values() for f in t["launcher"]["files"]]
        self.assertNotIn("secret.mp3", files)

    def test_launcher_songs_cannot_be_edited_or_removed_like_imports(self):
        self.collection().sync()
        track = next(iter(self.launcher_tracks()))
        for call in (lambda: self.catalog.set_removed(track, True), lambda: self.catalog.remove(track),
                     lambda: self.catalog.set_meta(track, {"title": "x"})):
            with self.assertRaises(ValueError):
                call()

    def test_no_launcher_folder_is_fine(self):
        lc = server.LauncherCollection(self.catalog, Path(self.tmp.name) / "missing")
        self.assertEqual(lc.sync().get("folder"), False)
        self.assertEqual(self.launcher_tracks(), {})


class LauncherHttpTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.press = Path(self.tmp.name) / "press"
        self.press.mkdir()
        (self.press / "music.json").write_text(json.dumps(NOTES), encoding="utf-8")
        (self.press / "default.mp3").write_bytes(song(1))
        data = Path(self.tmp.name) / "data"
        data.mkdir()
        self.srv = server.Server(0, data, bundled=False, game_port=0)
        self.srv.launcher = server.LauncherCollection(self.srv.catalog, self.press)
        self.srv.launcher.sync()
        import threading
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.port = self.srv.server_port

    def call(self, method, path, write=False):
        origin = f"http://127.0.0.1:{self.port}"
        headers = {"Host": f"127.0.0.1:{self.port}"}
        if write:
            headers.update({"Origin": origin, "X-VanaSync": "1", "Content-Length": "0"})
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, headers=headers)
        response = conn.getresponse()
        body = response.read()
        conn.close()
        return response.status, json.loads(body)

    def test_the_album_is_listed_once_with_its_songs(self):
        status, body = self.call("GET", "/api/library")
        self.assertEqual(status, 200)
        self.assertEqual([s["id"] for s in body["sets"] if s["id"] == "L001"], ["L001"])
        launcher = [t for t in body["tracks"].values() if t["origin"] == "launcher"]
        self.assertEqual([t["title"] for t in launcher], ["We Are Who We Choose (Launcher Version)"])
        self.assertEqual(body["launcher"]["available"], 1)
        _, tracks = self.call("GET", "/api/tracks")
        self.assertIn(next(k for k, t in body["tracks"].items() if t["origin"] == "launcher"), tracks)

    def test_manual_refresh_needs_the_page(self):
        status, _ = self.call("POST", "/api/launcher/refresh")
        self.assertEqual(status, 403)
        status, body = self.call("POST", "/api/launcher/refresh", write=True)
        self.assertEqual(status, 200)
        self.assertEqual(body["available"], 1)


if __name__ == "__main__":
    unittest.main()
