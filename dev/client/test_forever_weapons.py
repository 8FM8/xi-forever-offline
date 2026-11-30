"""launcher_client.forever_weapons() on a stand-in game folder (2026-11-29): file tables made from the three packages'
manifests, the real era item files (Era-DATs ROM/118/108 and ROM/0/6). Nothing outside a temp folder is written.
  python dev/client/test_forever_weapons.py
"""
import hashlib, json, os, shutil, struct, sys, tempfile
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


def manifests():
    for sub in ("", "Ferrywake", "ForeverPole"):
        with open(os.path.join(KIT, "weapons", sub, "payload", "manifest.json"), encoding="utf-8") as h:
            yield sub, json.load(h)


def make_game(root):
    ms = list(manifests())
    top = max(max(r["fid"] for r in m["models"] + m["protected"] + m["items"]) for _s, m in ms) + 10
    vt, ft = bytearray(top), bytearray(2 * top)
    for _s, m in ms:
        for row in m["protected"] + m["items"]:
            rom, folder, name = row["path"].split("/")
            vt[row["fid"]] = 1
            struct.pack_into("<H", ft, row["fid"] * 2, int(folder) * 128 + int(name.split(".")[0]))
            p = os.path.join(root, rom, folder, name)
            if not os.path.exists(p):
                os.makedirs(os.path.dirname(p), exist_ok=True)
                src = os.path.join(KIT, "Era-DATs", row["path"])
                if os.path.exists(src) and "items" in str(row) or row["path"] in ("ROM/118/108.DAT", "ROM/0/6.DAT"):
                    shutil.copy(os.path.join(KIT, "Era-DATs", *row["path"].split("/")), p)
                else:
                    open(p, "wb").write(b"model")
    open(os.path.join(root, "VTABLE.DAT"), "wb").write(vt)
    open(os.path.join(root, "FTABLE.DAT"), "wb").write(ft)


def record(root, path, offset):
    return open(os.path.join(root, *path.split("/")), "rb").read()[offset:offset + 5120]


W = tempfile.mkdtemp()
g = os.path.join(W, "game")
make_game(g)
m = lc.forever_weapons(KIT, g)
c(m and "Stringcutter" in m and "Ferrywake" in m and "ForeverPole" in m and "not added" not in m, "all three added: %s" % m)
c(lc.forever_weapons(KIT, g) is None, "a second run does nothing")
for sub, man in manifests():
    for it in man["items"]:
        c(hashlib.sha256(record(g, it["path"], it["offset"])).hexdigest() == it["item"], "%s %d %s record in" % (sub or "first", it["id"], it["language"]))
    for row in man["models"]:
        c(os.path.exists(os.path.join(g, "ROM", "508", "%d.DAT" % row["n"])), "%s model %d" % (sub or "first", row["n"]))

# a game that already has ChatGPT's Everwake record: moved on to ForeverPole
g2 = os.path.join(W, "game2")
make_game(g2)
for sub, man in manifests():
    if sub != "ForeverPole":
        continue
    for it in man["items"]:
        p = os.path.join(g2, *it["path"].split("/"))
        d = bytearray(open(p, "rb").read())
        old = open(os.path.join(KIT, "weapons", sub, "payload", "items", "chatgpt", "%s-%d.item" % (it["language"], it["id"])), "rb").read()
        d[it["offset"]:it["offset"] + len(old)] = old
        open(p, "wb").write(d)
m2 = lc.forever_weapons(KIT, g2)
c(m2 and "ForeverPole" in m2 and "not added" not in m2, "an Everwake game file moves on: %s" % m2)
shutil.rmtree(W)
print("passed", ok, "failed", bad)
sys.exit(1 if bad else 0)
