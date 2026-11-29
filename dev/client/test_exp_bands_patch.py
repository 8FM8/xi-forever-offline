"""launcher_client.exp_bands() on copies of the era armor file (2026-11-29). Nothing outside a temp folder is written.
  python dev/client/test_exp_bands_patch.py
"""
import os, shutil, struct, sys, tempfile
KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_client as lc  # noqa: E402

ORIG = os.path.join(KIT, "backups", "chariot-band-dat", "109.DAT.original")
OLD = os.path.join(KIT, "backups", "chariot-band-dat", "109.DAT.patched")
W = tempfile.mkdtemp()
kit = os.path.join(W, "kit")
os.makedirs(os.path.join(kit, "client-patches"))
for name in ("exp_bands.json", "forever_ring.json"):
    shutil.copy(os.path.join(KIT, "client-patches", name), os.path.join(kit, "client-patches"))
ok = bad = 0


def c(x, label):
    global ok, bad
    if x:
        ok += 1
    else:
        bad += 1
        print("FAIL", label)


def game(src, name):
    g = os.path.join(W, name)
    os.makedirs(os.path.join(g, "ROM", "118"))
    shutil.copy(src, os.path.join(g, "ROM", "118", "109.DAT"))
    return g


def rec(g, at):
    d = open(os.path.join(g, "ROM", "118", "109.DAT"), "rb").read()[at:at + 0x1400]
    r = bytes(((b >> 5) | (b << 3)) & 0xFF for b in d)
    return r[0x20], struct.unpack_from("<I", r, 0x24)[0], r[0x100:0x280].split(b"\0")[0].decode()


g1 = game(ORIG, "era")
c("now match" in (lc.exp_bands(kit, g1) or ""), "the era file is patched")
c(rec(g1, 28267520) == (3, 57600, "Experience point bonus: +100%\nMaximum duration: 240 min.\nMaximum bonus: 4000"), "Chariot")
c(rec(g1, 28272640) == (10, 900, "Experience point bonus: +50%\nMaximum duration: 180 min.\nMaximum bonus: 1000"), "Empress")
c(rec(g1, 28277760) == (5, 3600, "Experience point bonus: +75%\nMaximum duration: 150 min.\nMaximum bonus: 2250"), "Emperor")
c(lc.exp_bands(kit, g1) is None, "a second run does nothing")
a, b = open(ORIG, "rb").read(), open(os.path.join(g1, "ROM", "118", "109.DAT"), "rb").read()
recs = (28267520, 28272640, 28277760)
c(all(any(r <= i < r + 0x1400 for r in recs) for i in range(len(a)) if a[i] != b[i]), "only the three records change")
if os.path.exists(OLD):
    g2 = game(OLD, "oldpatch")
    c("now match" in (lc.exp_bands(kit, g2) or ""), "a file with the old Chariot-only patch moves on")
    c(open(os.path.join(g2, "ROM", "118", "109.DAT"), "rb").read() == b, "and ends up the same")
g3 = game(ORIG, "other")
p3 = os.path.join(g3, "ROM", "118", "109.DAT")
d = bytearray(open(p3, "rb").read())
d[28272640 + 0x20] ^= 0x55
open(p3, "wb").write(d)
c("not the expected" in (lc.exp_bands(kit, g3) or ""), "a different file is left alone")
# the Forever Ring (item 15840), on top of the bands
g5 = game(ORIG, "ring")
c("now match" in (lc.exp_bands(kit, g5) or ""), "bands first")
c("Forever Ring" in (lc.forever_ring(kit, g5) or ""), "then the Forever Ring")
c(lc.forever_ring(kit, g5) is None, "a second run does nothing")
d5 = open(os.path.join(g5, "ROM", "118", "109.DAT"), "rb").read()
r = bytes(((x >> 5) | (x << 3)) & 0xFF for x in d5[28672000:28672000 + 0x1400])
o = bytes(((x >> 5) | (x << 3)) & 0xFF for x in a[28672000:28672000 + 0x1400])


def text(rec, i):
    off = 0x30 + struct.unpack_from("<I", rec, 0x34 + i * 8)[0] + 0x1C
    return rec[off:off + 0x180].split(b"\0")[0].decode()


c(struct.unpack_from("<I", r, 0)[0] == 15840 and r[0x20] == 3, "item 15840, 3 charges")
c([text(r, i) for i in (0, 2, 3)] == ["Forever Ring", "Forever ring", "Forever rings"], "its names")
c(text(r, 4) == "Experience point bonus: +67%\nMaximum duration: 24 hrs.\nMaximum bonus: 8000", "its description")
c(r[0x2BD:0x2BD + 1024] != o[0x2BD:0x2BD + 1024] and r[0x6BD:0x6BD + 1024] == o[0x6BD:0x6BD + 1024], "new colours, same picture")
c(all(28672000 <= i < 28672000 + 0x1400 or any(q <= i < q + 0x1400 for q in recs) for i in range(len(a)) if a[i] != d5[i]),
  "only the bands' and the ring's records change")
shutil.rmtree(W)
print("passed", ok, "failed", bad)
sys.exit(1 if bad else 0)
