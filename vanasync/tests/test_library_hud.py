"""(0.4.0) Personal library removal and restore, and the in-game icon's bridge (J's Library and In-Game handoffs)."""
import http.client
import json
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402

MP3 = b"\xff\xfb\x90\x64" + bytes(412)
SNAP = {"v": 1, "engaged": False, "cutscene": False, "members": 1, "alliance": False, "zone": 230, "addon": "0.4.0"}


def free_udp_port():
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


class LibraryRemovalTest(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.TemporaryDirectory()
        self.addCleanup(self.data.cleanup)
        self.catalog = server.Catalog(Path(self.data.name))
        self.source = Path(self.data.name) / "my own song.mp3"
        self.source.write_bytes(MP3 + b"mine")

    def add(self, payload=None, name="my own song.mp3"):
        payload = payload or self.source.read_bytes()
        import io
        return self.catalog.add(name, len(payload), io.BytesIO(payload), mp3_only=True)

    def test_remove_hides_everywhere_keeps_the_record_and_never_touches_the_original(self):
        track_id, _, _ = self.add()
        before = self.source.read_bytes()
        self.catalog.set_removed(track_id, True)
        self.assertNotIn(track_id, self.catalog.list())                     # nothing plays or offers it
        entry = self.catalog.library({})[track_id]
        self.assertTrue(entry["removed"])                                    # the Removed tracks view still sees it
        self.assertTrue(entry["removedAt"].endswith("Z"))
        self.assertEqual(self.source.read_bytes(), before)                   # the player's own file is untouched
        self.assertIsNotNone(self.catalog.find(track_id))                    # VanaSync's copy is kept for Restore

    def test_restore_brings_it_back_and_survives_a_restart(self):
        track_id, _, _ = self.add()
        self.catalog.set_removed(track_id, True)
        again = server.Catalog(Path(self.data.name))                         # a restart
        self.assertNotIn(track_id, again.list())
        again.set_removed(track_id, False)
        self.assertIn(track_id, server.Catalog(Path(self.data.name)).list())
        self.assertNotIn("removed", again.library({})[track_id])

    def test_importing_the_same_song_again_restores_it_instead_of_a_duplicate(self):
        track_id, _, _ = self.add()
        self.catalog.set_removed(track_id, True)
        again_id, _, existed = self.add(name="renamed copy.mp3")
        self.assertEqual((again_id, existed), (track_id, True))
        self.assertIn(track_id, self.catalog.list())
        self.assertEqual(len(list((Path(self.data.name) / "tracks").iterdir())), 1)

    def test_a_different_song_with_the_same_name_is_its_own_track(self):
        first, _, _ = self.add()
        other, _, _ = self.add(MP3 + b"someone else", name="my own song.mp3")
        self.assertNotEqual(first, other)

    def test_bundled_and_unknown_tracks_cannot_be_removed(self):
        with self.assertRaises(ValueError):
            self.catalog.set_removed("0" * 32, True)
        import io
        bundled = b"bundled song"
        self.catalog.add("theme.mp3", len(bundled), io.BytesIO(bundled), track_id="b" * 32)
        with self.assertRaises(ValueError):
            self.catalog.set_removed("b" * 32, True)
        self.assertIn("b" * 32, self.catalog.list())


class HudBridgeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = tempfile.TemporaryDirectory()
        cls.game_port = free_udp_port()
        cls.srv = server.Server(0, Path(cls.data.name), bundled=False, game_port=cls.game_port)
        cls.port = cls.srv.server_port
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        cls.udp.settimeout(2)

    @classmethod
    def tearDownClass(cls):
        cls.udp.close()
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.data.cleanup()

    def tearDown(self):
        with self.srv.game.lock:
            self.srv.game.hud = None
            self.srv.game.commands = []
            self.srv.game.window_asked = None

    def http(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Host": f"127.0.0.1:{self.port}"}
        if body is not None:
            headers.update({"Origin": f"http://127.0.0.1:{self.port}", "X-VanaSync": "1",
                            "Content-Type": "application/json"})
            body = json.dumps(body).encode()
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        data = json.loads(response.read() or b"null")
        conn.close()
        return response.status, data

    def send(self, snap):
        self.udp.sendto(json.dumps(snap).encode(), ("127.0.0.1", self.game_port))
        return json.loads(self.udp.recvfrom(2048)[0])

    def test_player_report_reaches_the_icon_bounded_and_without_paths(self):
        report = {"mode": "radio", "label": "Radio", "paused": False, "playing": True, "started": True,
                  "title": "T" * 300, "artist": "JØ & NOX", "source": "Melodies of Forever", "context": "",
                  "combat": False, "track": 7, "volume": 250, "file": "C:\\Users\\me\\secret.mp3",
                  "settings": {"show": True, "toast": True, "toastSeconds": 99, "reset": 3, "evil": True}}
        self.assertEqual(self.http("POST", "/api/hud", report)[0], 200)
        hud = self.send(SNAP)["hud"]
        self.assertEqual((hud["mode"], hud["playing"], hud["track"], hud["volume"]), ("radio", True, 7, 100))
        self.assertEqual(len(hud["title"]), 80)
        self.assertNotIn("file", hud)
        self.assertNotIn("evil", hud["set"])
        self.assertEqual((hud["set"]["toastSeconds"], hud["set"]["reset"], hud["set"]["show"]), (10, 3, True))
        # the page stops reporting (window closed): the icon hears "no page", never the old track as live
        with self.srv.game.lock:
            self.srv.game.hud_at -= server.GameBridge.HUD_FRESH + 0.1
        self.assertEqual(self.send(SNAP)["hud"], {"page": False})

    def test_requests_are_acknowledged_once_checked_and_passed_to_the_page(self):
        reply = self.send({**SNAP, "req": [41, "next"]})
        self.assertEqual(reply["ack"], 41)
        self.send({**SNAP, "req": [41, "next"]})                             # the same request again: once only
        self.send({**SNAP, "req": [42, "vol:55"]})
        self.send({**SNAP, "req": [43, "rm -rf"]})                           # unknown: ignored, no ack
        self.send({**SNAP, "req": [44, "vol:300"]})                          # out of range: ignored
        commands = self.http("GET", "/api/game")[1]["commands"]
        self.assertEqual(commands, ["next", "vol:55"])
        self.assertEqual(self.http("GET", "/api/game")[1]["commands"], [])

    def test_window_requests_go_to_the_window_host_not_the_page(self):
        self.send({**SNAP, "req": [50, "toggle"]})
        self.assertEqual(self.srv.game.take_window(), "toggle")
        self.assertIsNone(self.srv.game.take_window())
        self.assertEqual(self.http("GET", "/api/game")[1]["commands"], [])

    def test_report_needs_the_local_origin(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/hud", body=b'{"mode":"sync"}',
                     headers={"Host": f"127.0.0.1:{self.port}", "Origin": "http://evil.example",
                              "X-VanaSync": "1", "Content-Type": "application/json"})
        self.assertEqual(conn.getresponse().status, 403)
        conn.close()


if __name__ == "__main__":
    unittest.main()
