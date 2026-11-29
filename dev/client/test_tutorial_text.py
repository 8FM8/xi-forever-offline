"""launcher_client.tutorial_text() on copies of the three towns' English text files (2026-11-29).
  python dev/client/test_tutorial_text.py
"""
import os, shutil, sys, tempfile
KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_client as lc  # noqa: E402

ok = bad = 0


def c(x, label):
    global ok, bad
    if x:
        ok += 1
    else:
        bad += 1
        print("FAIL", label)


W = tempfile.mkdtemp()
kit = os.path.join(W, "kit")
os.makedirs(os.path.join(kit, "client-patches"))
shutil.copy(os.path.join(KIT, "client-patches", "tutorial_text.json"), os.path.join(kit, "client-patches"))
for src, name in (("Era-DATs", "era"), ("dat-backup", "retail")):
    if not os.path.exists(os.path.join(KIT, src, "ROM", "25", "39.DAT")):
        continue
    g = os.path.join(W, name)
    os.makedirs(os.path.join(g, "ROM", "25"))
    for f in ("39", "44", "50"):
        shutil.copy(os.path.join(KIT, src, "ROM", "25", f + ".DAT"), os.path.join(g, "ROM", "25"))
    c("updated in 3" in (lc.tutorial_text(kit, g) or ""), name + ": the three towns are patched")
    c(lc.tutorial_text(kit, g) is None, name + ": a second run does nothing")
    for f in ("39", "44", "50"):
        a = open(os.path.join(KIT, src, "ROM", "25", f + ".DAT"), "rb").read()
        b = open(os.path.join(g, "ROM", "25", f + ".DAT"), "rb").read()
        text = bytes(x ^ 0x80 for x in b)
        c(len(a) == len(b) and a[:4] == b[:4], name + " " + f + ": same size")
        c(b"Forever Ring" in text and b"call a mate to your side" in text, name + " " + f + ": our lines are in")
        c(b"Call Forth an Alter Ego" not in text and b"Copper A.M.A.N. vouchers can be" not in text, name + " " + f + ": the old ones are out")
shutil.rmtree(W)
print("passed", ok, "failed", bad)
sys.exit(1 if bad else 0)
