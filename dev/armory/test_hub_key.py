"""(2026-12-06) The hub key outlives a reinstall: a second install on the same PC takes back the first one's key, so its
names stay its own (Hurami had to free names by hand on the hub after reinstalls). Scratch folders never touch it."""
import os
import shutil
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_armory as LA  # noqa: E402


class HubKey(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.old = os.environ.get("XIFO_PROFILE_DIR")
        os.environ["XIFO_PROFILE_DIR"] = os.path.join(self.root, "profile")
        self.addCleanup(self.restore)

    def restore(self):
        if self.old is None:
            os.environ.pop("XIFO_PROFILE_DIR", None)
        else:
            os.environ["XIFO_PROFILE_DIR"] = self.old

    def install(self, name):
        kit = os.path.join(self.root, name)
        os.makedirs(kit)
        open(os.path.join(kit, "config.json"), "w").write("{}")
        return kit

    def test_reinstall_takes_the_key_back(self):
        first = LA.load(self.install("first"))["key"]
        self.assertTrue(os.path.isfile(LA.profile_key_path()))
        shutil.rmtree(os.path.join(self.root, "first"))                  # the old install is gone
        self.assertEqual(LA.load(self.install("second"))["key"], first)

    def test_an_existing_install_keeps_its_key_and_saves_a_copy(self):
        kit = self.install("old")
        data = LA.load(kit)
        key = data["key"]
        os.remove(LA.profile_key_path())                                  # an install from before this change
        self.assertEqual(LA.load(kit)["key"], key)
        self.assertEqual(open(LA.profile_key_path()).read(), key)

    def test_a_second_install_never_overwrites_the_copy(self):
        first = LA.load(self.install("a"))["key"]
        kit = self.install("b")
        LA.save({"key": "f" * 48}, kit)                                    # its own key from before
        self.assertEqual(LA.load(kit)["key"], "f" * 48)
        self.assertEqual(open(LA.profile_key_path()).read(), first)

    def test_scratch_folders_never_touch_the_profile(self):
        scratch = os.path.join(self.root, "scratch")
        os.makedirs(scratch)
        LA.load(scratch)
        self.assertFalse(os.path.exists(LA.profile_key_path()))

    def test_a_broken_copy_is_ignored(self):
        os.makedirs(os.path.dirname(LA.profile_key_path()))
        open(LA.profile_key_path(), "w").write("not a key")
        key = LA.load(self.install("c"))["key"]
        self.assertEqual(len(key), 48)
        self.assertNotEqual(key, "not a key")


if __name__ == "__main__":
    unittest.main()
