"""(0.7.0) J's Single Playback & Notifications and Long-Session Stability handoffs: the host's side.
One page plays at a time (the lease), a deliberate "Play here", a crashed holder letting go, a silent page having no
say over the game's music, the in-game icon or the Now Playing file, the add-on listener surviving Windows' UDP
"connection reset", the goodbye a closing page sends, the recovery line for the add-on, and the HUD's "play" field and
"restart by itself" choice."""
import http.client
import json
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402

SNAP = {"v": 1, "engaged": False, "cutscene": False, "members": 1, "alliance": False, "zone": 100}
A, B = "page-aaaaaaaa", "page-bbbbbbbb"


class LeaseTest(unittest.TestCase):
    def test_first_page_holds_others_wait_take_moves_it_stale_lets_go(self):
        lease = server.Lease()
        self.assertEqual(lease.claim(A, now=10.0), {"mine": True, "wait": 0.0, "changed": True})
        self.assertEqual(lease.claim(B, now=10.5), {"mine": False})
        self.assertEqual(lease.claim(A, now=11.0)["mine"], True)
        # "Play here": B gets it now, but waits until A's next check has silenced A
        moved = lease.claim(B, take=True, now=11.2)
        self.assertEqual((moved["mine"], moved["wait"], moved["changed"]), (True, 1.5, True))
        self.assertEqual(lease.claim(A, now=11.9), {"mine": False})
        # B froze: after FRESH seconds without a check A may take it back without asking
        self.assertEqual(lease.claim(A, now=11.2 + server.Lease.FRESH + 0.1)["mine"], True)

    def test_two_pages_starting_together_get_one_holder(self):
        lease = server.Lease()
        answers = []
        threads = [threading.Thread(target=lambda p=p: answers.append(lease.claim(p)["mine"]))
                   for p in [f"page-{n:08d}" for n in range(16)]]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(answers.count(True), 1)

    def test_may_and_release(self):
        lease = server.Lease()
        self.assertTrue(lease.may(None, now=1.0))            # nobody holds it: an older page may
        lease.claim(A, now=1.0)
        self.assertTrue(lease.may(A, now=2.0))
        self.assertFalse(lease.may(B, now=2.0))
        self.assertFalse(lease.may(None, now=2.0))           # an older page cannot override a 0.7.0 holder
        self.assertFalse(lease.release(B))
        self.assertTrue(lease.release(A))
        self.assertTrue(lease.may(None, now=2.1))
        self.assertFalse(server.Lease.valid("../x"))
        self.assertTrue(server.Lease.valid(A))


class HostTest(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.TemporaryDirectory()
        self.addCleanup(self.data.cleanup)
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        self.game_port = probe.getsockname()[1]
        probe.close()
        self.srv = server.Server(0, Path(self.data.name), bundled=False, game_port=self.game_port)
        self.port = self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.settimeout(2)

    def tearDown(self):
        self.udp.close()
        self.srv.shutdown()
        self.srv.server_close()

    def post(self, path, body):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", path, body=json.dumps(body).encode(), headers={
            "Host": f"127.0.0.1:{self.port}", "Origin": f"http://127.0.0.1:{self.port}", "X-VanaSync": "1",
            "Content-Type": "application/json"})
        response = conn.getresponse()
        data = json.loads(response.read() or b"null")
        conn.close()
        return response.status, data

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}"})
        response = conn.getresponse()
        body = json.loads(response.read())
        conn.close()
        return body

    def send(self, extra=None):
        self.udp.sendto(json.dumps({**SNAP, **(extra or {})}).encode(), ("127.0.0.1", self.game_port))
        return json.loads(self.udp.recvfrom(4096)[0])

    def test_only_the_holder_may_fade_the_game_music(self):
        self.assertEqual(self.post("/api/claim", {"page": A})[1], {"mine": True, "wait": 0.0})
        self.assertEqual(self.post("/api/claim", {"page": B})[1], {"mine": False})
        self.assertEqual(self.post("/api/owner", {"own": True, "page": B})[1], {"ok": False, "mine": False})
        self.assertEqual(self.post("/api/owner", {"own": True})[1], {"ok": False, "mine": False})   # older page
        self.assertEqual(self.send(), {"own": False})
        self.assertEqual(self.post("/api/owner", {"own": True, "page": A})[1], {"ok": True})
        self.assertEqual(self.send(), {"own": True})
        # "Play here" in B: the game's music comes back at once, until B itself says it plays
        self.assertEqual(self.post("/api/claim", {"page": B, "take": True})[1], {"mine": True, "wait": 1.5})
        self.assertEqual(self.send(), {"own": False})
        self.assertEqual(self.post("/api/claim", {"page": A})[1], {"mine": False})

    def test_icon_requests_and_reports_belong_to_the_holder(self):
        self.post("/api/claim", {"page": A})
        self.post("/api/claim", {"page": B})
        self.srv.game.take_request("playpause", time.monotonic())
        self.assertEqual(self.get(f"/api/game?page={B}")["commands"], [])
        self.assertEqual(self.get("/api/game")["commands"], [])                  # an older page: nothing either
        self.assertEqual(self.get(f"/api/game?page={A}")["commands"], ["playpause"])
        self.assertEqual(self.post("/api/hud", {"page": B, "title": "Wrong"})[1], {"ok": False, "mine": False})
        self.assertEqual(self.post("/api/hud", {"page": A, "title": "Right", "play": "Playlist",
                                                "settings": {"autoRecover": False}})[1], {"ok": True})
        self.assertEqual(self.srv.game.hud["play"], "Playlist")
        self.assertFalse(self.srv.game.auto_recover())
        self.assertEqual(self.post("/api/nowplaying", {"page": B, "enabled": True, "text": "x"})[1],
                         {"ok": False, "mine": False})

    def test_recovery_is_on_until_the_player_says_otherwise(self):
        self.assertTrue(self.srv.game.auto_recover())
        self.post("/api/hud", {"title": "x", "settings": {}})          # an older page: the switch is absent = on
        self.assertTrue(self.srv.game.auto_recover())

    def test_goodbye_lets_go_and_marks_a_deliberate_close(self):
        self.post("/api/claim", {"page": A})
        self.post("/api/owner", {"own": True, "page": A})
        self.get(f"/api/game?page={A}")
        self.assertFalse(self.srv.game.closed_on_purpose())
        self.post("/api/bye", {"page": A, "reason": "close"})
        self.assertTrue(self.srv.game.closed_on_purpose())
        self.assertEqual(self.send(), {"own": False})                    # the game's music is back
        self.assertEqual(self.post("/api/claim", {"page": B})[1]["mine"], True)
        # a reload says goodbye too, then asks again: not a close
        with self.srv.game.lock:
            self.srv.game.bye_at -= 5
        self.get(f"/api/game?page={B}")
        self.assertFalse(self.srv.game.closed_on_purpose())

    def test_recovery_line_reaches_the_addon_with_a_number(self):
        self.srv.game.notify("recovered")
        self.assertEqual(self.send()["note"], [1, "recovered"])
        self.srv.game.notify("failed")
        self.assertEqual(self.send()["note"], [2, "failed"])
        with self.srv.game.lock:
            self.srv.game.note_at -= server.GameBridge.NOTE_FRESH + 1
        self.assertNotIn("note", self.send())

    def test_listener_survives_connection_reset(self):
        """Windows: a reply to an add-on that just closed makes the next receive fail with WSAECONNRESET."""
        real = self.srv.game.sock
        calls = {"n": 0}

        class Flaky:
            def __init__(self, sock):
                self.sock = sock

            def recvfrom(self, size):
                calls["n"] += 1
                if calls["n"] <= 3:
                    raise ConnectionResetError(10054, "An existing connection was forcibly closed")
                return self.sock.recvfrom(size)

            def __getattr__(self, name):
                return getattr(self.sock, name)

        # swap the socket under the running listener, then talk to it
        self.srv.game.sock = Flaky(real)
        time.sleep(0.7)                       # the listener's current wait (0.5 s) ends and the flaky socket is used
        self.assertEqual(self.send(), {"own": False})
        self.assertGreaterEqual(calls["n"], 3)
        self.assertTrue(self.srv.game.alive())
        self.srv.game.sock = real

    def test_a_stopped_listener_is_started_again(self):
        self.srv.game.closing = True          # make the current listener end as if it had stopped
        self.srv.game.thread.join(timeout=2)
        self.assertFalse(self.srv.game.alive())
        self.srv.game.closing = False
        self.assertTrue(self.srv.game.ensure())
        self.assertEqual(self.send(), {"own": False})


if __name__ == "__main__":
    unittest.main()
