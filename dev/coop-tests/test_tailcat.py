"""Tests for Tailcat co-op integration (tailcat_tunnel.py + launcher_coop.py)."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if KIT not in sys.path:
    sys.path.insert(0, KIT)

import tailcat_tunnel as tc
import launcher_coop as co

SAMPLE_TC_ADDR = "tcomFwWCCcjS5nKNqAod034nWoJZW0LZqDhhC8U_dKdnDRYQ8uNGFpGQEu"


class TestTailcatCoop(unittest.TestCase):
    def test_tailcat_address_and_invite_roundtrip(self):
        self.assertTrue(tc.is_tailcat_address(SAMPLE_TC_ADDR))
        self.assertTrue(co.valid_address(SAMPLE_TC_ADDR))
        self.assertEqual(co.address_kind(SAMPLE_TC_ADDR), "tailcat")
        self.assertTrue(co.is_local_address(SAMPLE_TC_ADDR))

        secret = "0123456789abcdef0123456789abcdef"
        code = co.make_invite(SAMPLE_TC_ADDR, 54100, secret, "VanaHome")
        parsed = co.read_invite(code)
        self.assertEqual(parsed["address"], SAMPLE_TC_ADDR)
        self.assertEqual(parsed["port"], 54100)
        self.assertEqual(parsed["secret"], secret)
        self.assertEqual(parsed["world"], "VanaHome")

    def test_settings_migrates_tailscale_to_tailcat(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, co.SETTINGS_FILE), "w", encoding="utf-8") as fh:
                json.dump({"enabled": True, "mode": "tailscale"}, fh)
            loaded = co.load_settings(tmp)
            self.assertEqual(loaded["mode"], "tailcat")

    def test_firewall_open_noop_for_tailcat(self):
        ok, msg = co.firewall_open("C:\\fake", 54100, "tailcat")
        self.assertTrue(ok)
        self.assertIn("Tailcat", msg)

    def test_write_visit_boot_uses_loopback_for_tailcat(self):
        with tempfile.TemporaryDirectory() as tmp:
            boot_dir = os.path.join(tmp, "config", "boot")
            os.makedirs(boot_dir, exist_ok=True)
            with open(os.path.join(boot_dir, "base.ini"), "w", encoding="utf-8") as fh:
                fh.write("[ashita.boot]\ncommand = --server 127.0.0.1 --user a --pass b\n")
            host = {
                "address": SAMPLE_TC_ADDR,
                "port": 54100,
                "login": "v12345678901",
                "gkey": "a" * 64,
            }
            with mock.patch.object(tc, "ensure_visitor_tunnel", return_value=("127.0.0.1", 54100)) as m_tun:
                boot_name = co.write_visit_boot(tmp, "base.ini", host)
            m_tun.assert_called_once_with(SAMPLE_TC_ADDR, 54100)
            written = open(os.path.join(boot_dir, boot_name), encoding="utf-8").read()
            self.assertIn("--server 127.0.0.1", written)
            self.assertNotIn(SAMPLE_TC_ADDR, written)

    def test_local_tailcat_binary_detection(self):
        exe = co.tailcat_program(KIT)
        if os.path.isfile(r"G:\llama\tailcat-sunshine\tailcat-sunshine.exe"):
            self.assertEqual(exe, r"G:\llama\tailcat-sunshine\tailcat-sunshine.exe")
            self.assertTrue(tc.supports_udp(exe))
            self.assertEqual(co.tailcat_state(KIT), "ready")


if __name__ == "__main__":
    unittest.main()
