"""launcher_setup: MariaDB when mariadb.org's mirror won't answer (2026-11-30, Laoshi: "[WinError 10060] A connection
attempt failed" on step 4). A package already in downloads/mariadb is used, the archive server is the second try, and
the message says where to put a hand-downloaded zip.  Run from the kit:  python dev/launcher-tests/test_mariadb_fallback.py"""
import os
import sys
import tarfile
import tempfile
import unittest
import zipfile

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_setup as setup      # noqa: E402


class Fallback(unittest.TestCase):
    def test_local_zip_is_found_and_junk_is_not(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(setup.local_mariadb_package(folder, linux=False))
            junk = os.path.join(folder, "mariadb-11.4.9-winx64.zip")
            open(junk, "wb").write(b"not a zip")
            self.assertIsNone(setup.local_mariadb_package(folder, linux=False))
            good = os.path.join(folder, "mariadb-11.4.8-winx64.zip")
            with zipfile.ZipFile(good, "w") as z:
                z.writestr("mariadb-11.4.8-winx64/bin/mariadbd.exe", b"x")
            open(good + ".part", "wb").close()
            self.assertEqual(setup.local_mariadb_package(folder, linux=False), good)

    def test_local_tarball_on_linux(self):
        with tempfile.TemporaryDirectory() as folder:
            good = os.path.join(folder, "mariadb-11.4.8-linux-systemd-x86_64.tar.gz")
            with tarfile.open(good, "w:gz"):
                pass
            self.assertEqual(setup.local_mariadb_package(folder, linux=True), good)
            self.assertIsNone(setup.local_mariadb_package(folder, linux=False))

    def test_archive_url(self):
        win = {"version": "11.4.8", "name": "mariadb-11.4.8-winx64.zip"}
        self.assertEqual(setup.mariadb_archive_url(win, linux=False),
                         "https://archive.mariadb.org/mariadb-11.4.8/winx64-packages/mariadb-11.4.8-winx64.zip")
        lin = {"version": "11.4.8", "name": "mariadb-11.4.8-linux-systemd-x86_64.tar.gz"}
        self.assertIn("/bintar-linux-systemd-x86_64/", setup.mariadb_archive_url(lin, linux=True))

    def test_message_names_the_folder(self):
        text = setup.mariadb_by_hand(r"C:\FFXISOLO\downloads\mariadb", OSError("WinError 10060"))
        self.assertIn(r"C:\FFXISOLO\downloads\mariadb", text)
        self.assertIn("10060", text)
        self.assertIn(setup.MARIADB_SERIES, text)


if __name__ == "__main__":
    unittest.main()
