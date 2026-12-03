"""Builds the XIFO skateboard mount DAT (dev side, run once; the kit only carries the result as a recipe + our own parts).

Base: the Levitus mount DAT (the player's own ROM/360/11.DAT), the one retail mount whose rider STANDS on a deck:
  kept from it   the directory, its three routines (coff/vdam/cdam), the skeleton with its rider attach points
                 (reference entries 48-55 on joint 1), the 'moun' block, 'info'
  changed in it  'moun': rider pose 5 (plain standing) -> 7 (the split stance; every race has it, retail uses it only
                 for Galka on the Buffalo); skeleton joints 3 and 4 moved onto the two axles (children of joint 2)
  ours           texture, board mesh (deck on joint 2, wheels on joints 3/4), motions chi0/wlk0/run0/mvb0/dam0/oll0,
                 routine 'olie'

Geometry rule: the board's deck top sits S above joint 1, exactly where the Levitus's standing surface is, so the rider
meets the deck the way retail riders meet the Levitus, whatever the client does with the per-race numbers.

    XI_TOOLS_SRC=<xi-tools>/src FFXI_DIR=<game> python3 build_skateboard.py <donor Levitus DAT> <out dir>
    then: skateboard_parts.bin -> mounts/skateboard/parts.bin, skateboard_recipe.json -> mounts/skateboard/recipe.json
"""
import hashlib, json, math, os, struct, sys

sys.path.insert(0, os.environ.get("XI_TOOLS_SRC", "xi-tools/src"))     # a checkout of github.com/vekien/xi-tools (commit d933826), used to write the mesh and texture parts
from xi.entity.anim import xi_export as X
from xi.entity.mesh.xi_import import (ImportVertex, ImportPrimitive, build_mesh_section, build_texture_section,
                                      invert_skin)
from xi.common.xi_section import encode_section_meta

# ----------------------------------------------------------------------------- numbers to tune after seeing it in game
S_DECK = 0.17          # deck top above joint 1 (Levitus standing surface: 0.15 at the centre, 0.21 at the rim)
H_DECK = 0.115         # deck top above the wheels' lowest point, before the client's per-race mount scale
GROUND_SINK = 0.010    # the wheels press this far into the ground (2026-12-03, Hurami: "a little floaty")
L, W, T = 0.72, 0.27, 0.022          # deck length, width, thickness (0.27: pose 7's feet are 0.30-0.36 apart sideways)
X_KICK, KICK_DEG = 0.20, 17.0        # where the nose/tail start to rise, and how steeply
X_TRUCK, Z_WHEEL = 0.19, 0.115
RIDER_POSE = 7         # 'moun' block, all eight races: 5 = plain standing, 7 = split stance
WHEEL_JOINTS = {1: 3, -1: 4}         # front axle, rear axle (skeleton joints re-homed onto them)
WHEEL_TURNS = {"run0": 4, "wlk0": 2, "mvb0": -2}      # whole turns per loop
R_WHEEL, W_WHEEL = 0.034, 0.036
OLLIE_HEIGHT = 0.55
BOARD_JOINT, RIDER_JOINT = 2, 1
TEX_NAME = "tim     xfsk8   "
TEX_ID, MESH_ID = "xfsk", "hh_b"
TEX_W, TEX_H = 256, 128


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ----------------------------------------------------------------------------- texture (ours, drawn here)
REGION = {            # pixel boxes in the atlas: x0, y0, x1, y1
    "grip":   (0, 0, 256, 44),
    "bottom": (0, 44, 256, 88),
    "plies":  (0, 88, 128, 96),
    "tread":  (0, 100, 64, 128),
    "face":   (64, 96, 96, 128),
    "metal":  (128, 96, 160, 128),
}


def uv(region, a, b, inset=0.5):
    """a, b in 0..1 across the region -> atlas uv (kept half a texel inside, so neighbours do not bleed)."""
    x0, y0, x1, y1 = REGION[region]
    return ((x0 + inset + a * (x1 - x0 - 2 * inset)) / TEX_W, (y0 + inset + b * (y1 - y0 - 2 * inset)) / TEX_H)


def draw_texture():
    from PIL import Image, ImageDraw, ImageFilter
    import random
    rnd = random.Random(508)
    img = Image.new("RGB", (TEX_W, TEX_H), (40, 40, 44))
    px = img.load()
    # grip tape: charcoal grain, a gold centre line pair and a crystal cut-out showing the wood
    x0, y0, x1, y1 = REGION["grip"]
    for y in range(y0, y1):
        for x in range(x0, x1):
            g = 34 + rnd.randint(-9, 9)
            px[x, y] = (g, g, g + 3)
    d = ImageDraw.Draw(img)
    cy = (y0 + y1) // 2
    d.line([(x0 + 70, cy - 9), (x1 - 70, cy - 9)], fill=(196, 160, 72), width=1)
    d.line([(x0 + 70, cy + 9), (x1 - 70, cy + 9)], fill=(196, 160, 72), width=1)
    for cx in (40, 216):                                 # two small crystals near nose and tail
        d.polygon([(cx, cy - 12), (cx + 8, cy), (cx, cy + 12), (cx - 8, cy)], fill=(150, 108, 210), outline=(226, 196, 110))
        d.line([(cx, cy - 12), (cx, cy + 12)], fill=(205, 180, 240))
    # bottom: maple with grain, a purple band edged in gold and a big crystal
    x0, y0, x1, y1 = REGION["bottom"]
    for y in range(y0, y1):
        for x in range(x0, x1):
            n = 8 * math.sin(x * 0.11 + 3 * math.sin(y * 0.6)) + rnd.randint(-5, 5)
            px[x, y] = (int(202 + n), int(162 + n * 0.8), int(104 + n * 0.5))
    cy = (y0 + y1) // 2
    d.rectangle([x0 + 44, cy - 13, x1 - 44, cy + 13], fill=(88, 52, 150))
    d.line([(x0 + 44, cy - 13), (x1 - 44, cy - 13)], fill=(226, 190, 96), width=2)
    d.line([(x0 + 44, cy + 12), (x1 - 44, cy + 12)], fill=(226, 190, 96), width=2)
    cx = 128
    d.polygon([(cx, cy - 19), (cx + 15, cy), (cx, cy + 19), (cx - 15, cy)], fill=(150, 205, 250), outline=(250, 250, 255))
    d.polygon([(cx, cy - 19), (cx + 15, cy), (cx, cy)], fill=(196, 230, 255))
    d.polygon([(cx, cy + 19), (cx - 15, cy), (cx, cy)], fill=(96, 150, 220))
    for k in range(-3, 4):                                # gold pips either side of the crystal
        if k:
            d.ellipse([cx + k * 22 - 2, cy - 2, cx + k * 22 + 2, cy + 2], fill=(236, 206, 120))
    # plies: the deck's edge, seven layers
    x0, y0, x1, y1 = REGION["plies"]
    cols = [(214, 178, 120), (120, 82, 50), (214, 178, 120), (104, 62, 150), (214, 178, 120), (120, 82, 50), (214, 178, 120), (190, 150, 96)]
    for y in range(y0, y1):
        for x in range(x0, x1):
            c = cols[y - y0]
            n = rnd.randint(-6, 6)
            px[x, y] = (c[0] + n, c[1] + n, c[2] + n)
    # wheel tread: amber urethane
    x0, y0, x1, y1 = REGION["tread"]
    for y in range(y0, y1):
        for x in range(x0, x1):
            n = rnd.randint(-6, 6) + (10 if (x // 8) % 2 == 0 else 0)
            px[x, y] = (224 + n // 2, 150 + n, 40 + n)
    # wheel face: amber ring, dark core, steel bearing
    x0, y0, x1, y1 = REGION["face"]
    d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=(226, 152, 42))
    d.ellipse([x0 + 2, y0 + 2, x1 - 3, y1 - 3], fill=(238, 170, 58))
    d.ellipse([x0 + 9, y0 + 9, x1 - 10, y1 - 10], fill=(70, 46, 110))
    d.ellipse([x0 + 12, y0 + 12, x1 - 13, y1 - 13], fill=(190, 192, 200))
    d.ellipse([x0 + 14, y0 + 14, x1 - 15, y1 - 15], fill=(90, 92, 100))
    # truck metal
    x0, y0, x1, y1 = REGION["metal"]
    for y in range(y0, y1):
        for x in range(x0, x1):
            g = 150 + int(40 * math.sin((x - x0) * 0.4)) + rnd.randint(-8, 8)
            px[x, y] = (g, g, g + 6)
    img = img.filter(ImageFilter.GaussianBlur(0.35))
    return img.convert("RGBA")


def dxt3_encode(img):
    """RGBA picture -> raw DXT3 blocks (the kit's own encoder, forever_beta_shirt.dxt3_encode, alpha kept full like
    the donor's texture). Per 4x4 block: 4-bit alpha, colour end points = brightest and darkest pixel, nearest index."""
    w, h = img.size
    px = img.tobytes()
    out = bytearray()
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            pts = []
            for y in range(by, by + 4):
                o = (y * w + bx) * 4
                pts += [px[o + i * 4:o + i * 4 + 4] for i in range(4)]
            alpha = 0
            for i, p in enumerate(pts):
                alpha |= (p[3] >> 4) << (4 * i)
            lum = [p[0] * 2 + p[1] * 5 + p[2] for p in pts]
            hi, lo = pts[lum.index(max(lum))], pts[lum.index(min(lum))]
            c0 = ((hi[0] >> 3) << 11) | ((hi[1] >> 2) << 5) | (hi[2] >> 3)
            c1 = ((lo[0] >> 3) << 11) | ((lo[1] >> 2) << 5) | (lo[2] >> 3)
            if c0 < c1:
                c0, c1 = c1, c0

            def rgb(c):
                r, g, b = (c >> 11) & 31, (c >> 5) & 63, c & 31
                return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))
            e0, e1 = rgb(c0), rgb(c1)
            pal = [e0, e1, tuple((2 * a + b) // 3 for a, b in zip(e0, e1)), tuple((a + 2 * b) // 3 for a, b in zip(e0, e1))]
            idx = 0
            if c0 != c1:
                for i, p in enumerate(pts):
                    best, bk = 1 << 30, 0
                    for k, q in enumerate(pal):
                        dd = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2
                        if dd < best:
                            best, bk = dd, k
                    idx |= bk << (2 * i)
            out += struct.pack("<QHHI", alpha, c0, c1, idx)
    return bytes(out)


# ----------------------------------------------------------------------------- board geometry (board space: x forward, y up, z right, origin = deck top centre)
class Mesh:
    def __init__(self):
        self.v, self.n, self.t, self.j, self.tris = [], [], [], [], []
        self.joint = None                                 # the joint new vertices go on (None = the board joint)

    def add(self, p, n, t):
        self.v.append(tuple(p)); self.n.append(tuple(n)); self.t.append(tuple(t)); self.j.append(self.joint)
        return len(self.v) - 1

    def quad(self, a, b, c, d):
        self.tris += [(a, b, c), (a, c, d)]


def norm(v):
    m = math.sqrt(sum(x * x for x in v)) or 1.0
    return tuple(x / m for x in v)


def deck_height(x):
    return math.tan(math.radians(KICK_DEG)) * max(0.0, abs(x) - X_KICK)


def stations():
    """x positions along the deck with the half width there: straight sides, rounded nose and tail."""
    r = W / 2 * 1.25
    xc = L / 2 - r
    out = []
    n_mid = 8
    for i in range(n_mid + 1):
        out.append((-xc + 2 * xc * i / n_mid, W / 2))
    for a in (22, 42, 60, 74):
        out.append((xc + r * math.sin(math.radians(a)), W / 2 * math.cos(math.radians(a))))
        out.insert(0, (-xc - r * math.sin(math.radians(a)), W / 2 * math.cos(math.radians(a))))
    return out


def build_board():
    m = Mesh()
    st = stations()
    cols = [-1.0, -0.5, 0.0, 0.5, 1.0]

    def point(x, hw, c, top):
        y = deck_height(x) + 0.006 * c * c - (0.0 if top else T)
        return (x, y, hw * c)

    grid = {True: [], False: []}
    for top in (True, False):
        for (x, hw) in st:
            row = []
            for c in cols:
                p = point(x, hw, c, top)
                slope = math.tan(math.radians(KICK_DEG)) * (1 if x > X_KICK else -1 if x < -X_KICK else 0)
                n = norm((-slope, 1.0, -0.012 * c * hw / (W / 2)))
                if not top:
                    n = (-n[0], -n[1], -n[2])
                t = uv("grip" if top else "bottom", (p[0] + L / 2) / L, 0.5 + p[2] / W)
                row.append(m.add(p, n, t))
            grid[top].append(row)
        g = grid[top]
        for i in range(len(st) - 1):
            for j in range(len(cols) - 1):
                a, b, c_, d = g[i][j], g[i + 1][j], g[i + 1][j + 1], g[i][j + 1]
                if top:
                    m.quad(a, d, c_, b)
                else:
                    m.quad(a, b, c_, d)
    # the edge: a strip round the outline, top edge to bottom edge
    ring = [(i, 4) for i in range(len(st))] + [(len(st) - 1, j) for j in (3, 2, 1)] + \
           [(i, 0) for i in range(len(st) - 1, -1, -1)] + [(0, j) for j in (1, 2, 3)]
    pts = [(m.v[grid[True][i][j]], m.v[grid[False][i][j]]) for i, j in ring]
    run = 0.0
    edge = []
    for k, (pt, pb) in enumerate(pts):
        prev, nxt = pts[k - 1][0], pts[(k + 1) % len(pts)][0]
        tan = (nxt[0] - prev[0], nxt[2] - prev[2])
        n = norm((-tan[1], 0.0, tan[0]))
        if k:
            run += math.dist((pt[0], pt[2]), (pts[k - 1][0][0], pts[k - 1][0][2]))
        u = run / 2.0
        edge.append((m.add(pt, n, uv("plies", min(u, 1.0), 0.0)), m.add(pb, n, uv("plies", min(u, 1.0), 1.0))))
    for k in range(len(edge)):
        a, b = edge[k], edge[(k + 1) % len(edge)]
        m.quad(a[0], b[0], b[1], a[1])

    def box(x0, x1, y0, y1, z0, z1, region="metal"):
        faces = [((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (0, 0, -1)),
                 ((x0, y0, z1), (x0, y1, z1), (x1, y1, z1), (x1, y0, z1), (0, 0, 1)),
                 ((x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1), (-1, 0, 0)),
                 ((x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0), (1, 0, 0)),
                 ((x0, y0, z0), (x0, y0, z1), (x1, y0, z1), (x1, y0, z0), (0, -1, 0)),
                 ((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1), (0, 1, 0))]
        for p0, p1, p2, p3, n in faces:
            ids = [m.add(p, n, uv(region, a, b)) for p, (a, b) in zip((p0, p1, p2, p3), ((0, 0), (1, 0), (1, 1), (0, 1)))]
            m.quad(*ids)

    yc = -H_DECK + R_WHEEL                               # wheel centre height
    for sx in (-1, 1):
        xt = sx * X_TRUCK
        box(xt - 0.036, xt + 0.036, -T - 0.012, -T, -0.032, 0.032)                 # baseplate
        box(xt - 0.017, xt + 0.017, yc - 0.004, -T - 0.012, -0.070, 0.070)         # hanger
        box(xt - 0.009, xt + 0.009, yc - 0.009, yc + 0.009, -Z_WHEEL, Z_WHEEL)     # axle
        m.joint = WHEEL_JOINTS[sx]                        # the wheels turn on their axle's joint
        for sz in (-1, 1):
            zc = sz * Z_WHEEL
            seg = 10
            z0, z1 = zc - W_WHEEL / 2, zc + W_WHEEL / 2
            ringa, ringb = [], []
            for k in range(seg + 1):
                a = 2 * math.pi * k / seg
                cx, cy = math.cos(a), math.sin(a)
                p = (xt + R_WHEEL * cx, yc + R_WHEEL * cy)
                n = (cx, cy, 0.0)
                ringa.append(m.add((p[0], p[1], z0), n, uv("tread", k / seg, 0.0)))
                ringb.append(m.add((p[0], p[1], z1), n, uv("tread", k / seg, 1.0)))
            for k in range(seg):
                m.quad(ringa[k], ringb[k], ringb[k + 1], ringa[k + 1])
            for z, nz in ((z0, -1.0), (z1, 1.0)):
                c = m.add((xt, yc, z), (0, 0, nz), uv("face", 0.5, 0.5))
                rim = [m.add((xt + R_WHEEL * math.cos(2 * math.pi * k / seg), yc + R_WHEEL * math.sin(2 * math.pi * k / seg), z),
                             (0, 0, nz), uv("face", 0.5 + 0.5 * math.cos(2 * math.pi * k / seg), 0.5 - 0.5 * math.sin(2 * math.pi * k / seg)))
                       for k in range(seg)]
                for k in range(seg):
                    m.tris.append((c, rim[k], rim[(k + 1) % seg]))
        m.joint = None
    return m


def axle_centre(sx):
    return (sx * X_TRUCK, -H_DECK + R_WHEEL, 0.0)


def to_ffxi(p):
    """board space -> the mount's model space, relative to the board joint (y down in FFXI)."""
    return (p[0], -(p[1] + S_DECK), p[2])


def mesh_section(board, joints):
    gs = X.compute_global_transforms(joints)
    base = gs[BOARD_JOINT]
    verts = []
    for p, n, j in zip(board.v, board.n, board.j):
        j = BOARD_JOINT if j is None else j
        wp = to_ffxi(p)
        world = (base.translation[0] + wp[0], base.translation[1] + wp[1], base.translation[2] + wp[2])
        lp, ln = invert_skin(world, (n[0], -n[1], n[2]), gs[j])
        verts.append(ImportVertex(p0=lp, p1=lp, n0=ln, n1=ln, w0=1.0, w1=0.0, j0=j, j1=j))
    prim = ImportPrimitive(texture_name=TEX_NAME, triangles=list(board.tris), uvs={i: t for i, t in enumerate(board.t)})
    return build_mesh_section(MESH_ID, verts, [prim], len(joints), double_sided=True)


# ----------------------------------------------------------------------------- motions
ABSENT = -0x80000000


def quat_axis(axis, deg):
    s, c = math.sin(math.radians(deg) / 2), math.cos(math.radians(deg) / 2)
    return (axis[0] * s, axis[1] * s, axis[2] * s, c)


def qmul(a, b):
    return X.quat_mul(a, b)


def motion_section(name, num_joints, frames, kfd, tracks):
    """A 0x2B section laid out like the donor's: one entry per joint in order; a joint without a track carries the
    'absent' rotation offsets. tracks = {joint: (rotations[f] xyzw, translations[f] xyz)} as deltas on the bind pose."""
    cursor = num_joints * 21
    pool, entries = bytearray(), bytearray()
    for j in range(num_joints):
        entries += struct.pack("<i", j)
        if j not in tracks:
            entries += struct.pack("<4i4f", ABSENT, ABSENT, ABSENT, ABSENT, 0.0, 0.0, 0.0, 1.0)
            entries += struct.pack("<3i3f", 0, 0, 0, 0.0, 0.0, 0.0) + struct.pack("<3i3f", 0, 0, 0, 1.0, 1.0, 1.0)
            continue
        rots, trans = tracks[j]
        for values, comps in ((rots, 4), (trans, 3)):
            offs, consts = [], []
            for c in range(comps):
                ch = [values[f][c] for f in range(frames)]
                consts.append(ch[0])
                if max(ch) - min(ch) < 1e-7:
                    offs.append(0)
                else:
                    offs.append(cursor); pool += struct.pack("<%df" % frames, *ch); cursor += frames
            entries += struct.pack("<%di%df" % (comps, comps), *offs, *consts)
        entries += struct.pack("<3i3f", 0, 0, 0, 1.0, 1.0, 1.0)
    body = struct.pack("<HHHf", 0, num_joints, frames, kfd) + bytes(entries) + bytes(pool)
    size = (16 + len(body) + 15) & ~15
    out = name.encode("ascii").ljust(4, b"\x00") + struct.pack("<I", encode_section_meta(size, 0x2B)) + b"\x00" * 8 + body
    return out + b"\x00" * (size - len(out))


def build_motions(joints, axes):
    """axes: the board joint's local axes for pitch (nose up positive), roll (lean right positive)."""
    pitch_axis, roll_axis = axes
    rest_y = S_DECK - H_DECK + GROUND_SINK                # joint 1 this far BELOW the ground plane (y down positive)
    bind_y = joints[RIDER_JOINT].translation[1]
    nj = len(joints)

    def clip(name, frames, kfd, height, pitch, roll):
        rots = [qmul(quat_axis(pitch_axis, pitch(f)), quat_axis(roll_axis, roll(f))) for f in range(frames)]
        # the board turns about its centre, so lift the centre just enough that the low wheels stay on the ground
        lift = [max(height(f), X_TRUCK * math.sin(math.radians(abs(pitch(f))))) + Z_WHEEL * math.sin(math.radians(abs(roll(f))))
                for f in range(frames)]
        trans1 = [(0.0, rest_y - lift[f] - bind_y, 0.0) for f in range(frames)]
        ident = [(0.0, 0.0, 0.0, 1.0)] * frames
        zero = [(0.0, 0.0, 0.0)] * frames
        tracks = {RIDER_JOINT: (ident, trans1), BOARD_JOINT: (rots, zero)}
        turns = WHEEL_TURNS.get(name, 0)
        if turns:
            # rolling forward = the top of the wheel goes forward = the nose-down way round the axle
            spin = [quat_axis(pitch_axis, -360.0 * turns * f / (frames - 1)) for f in range(frames)]
            for wheel_joint in WHEEL_JOINTS.values():
                tracks[wheel_joint] = (spin, zero)
        return motion_section(name, nj, frames, kfd, tracks)

    def wave(amp, cycles=1, n=16):
        return lambda f: amp * math.sin(2 * math.pi * cycles * f / n)

    flat = lambda f: 0.0
    out = {}
    out["chi0"] = clip("chi0", 17, 0.25, flat, flat, wave(1.2))
    out["wlk0"] = clip("wlk0", 17, 0.25, flat, flat, wave(2.5))
    out["mvb0"] = clip("mvb0", 17, 0.25, flat, flat, wave(2.5))
    out["run0"] = clip("run0", 17, 0.25, flat, wave(0.8, 2), wave(4.0))
    dam = [0.0, 5.0, -3.5, 2.0, -1.0, 0.4, 0.0, 0.0, 0.0]
    out["dam0"] = clip("dam0", 9, 0.5, flat, flat, lambda f: dam[f])
    # ollie: 13 keys, half a key per game frame = 24 frames
    pitch = [0, 11, 24, 20, 11, 3, 0, -3, -5, -5, -3, 0, 0]
    def h(f):
        s = min(1.0, max(0.0, (f - 1) / 10.0))
        return OLLIE_HEIGHT * 4 * s * (1 - s)
    out["oll0"] = clip("oll0", 13, 0.5, h, lambda f: float(pitch[f]), flat)
    return out


def routine_section(tag, clip, dur, trans_in, trans_out, loops):
    """A 0x07 routine that only plays one clip: the donor's own layout (header, block 1, marker, play, end, block 3)."""
    ref = clip[:3].encode("ascii") + b"?"
    play = struct.pack("<BBHHH4sIffHHHH8x", 0x05, 0x0A, 0, 0, dur, ref, 0, 1.0, 1.0, trans_in, 0, trans_out, loops)
    assert len(play) == 40
    body = b"\x00" * 16 + struct.pack("<4I", 0x40, 0x50, 0x90, 0) + b"\x00" * 16
    body += b"\x00\x01" + b"\x00" * 14
    body += b"\x01\x02" + b"\x00" * 6 + play + b"\x00\x02" + b"\x00" * 6 + b"\x00" * 8
    body += b"\x00\x01" + b"\x00" * 14
    size = 16 + len(body)
    assert size == 0xA0, size
    return tag.encode("ascii").ljust(4, b"\x00") + struct.pack("<I", encode_section_meta(size, 0x07)) + b"\x00" * 8 + body


# ----------------------------------------------------------------------------- assembly
def build(donor):
    secs = X.parse_sections(donor)
    by = {}
    for s in secs:
        by.setdefault((s.name.rstrip("\x00 "), s.type_code), donor[s.start:s.start + s.size])
    skel = next(s for s in secs if s.type_code == 0x29)
    joints = X.parse_skeleton(donor, skel)
    refs = X.parse_skeleton_references(donor, skel)
    assert all(refs[i].joint_index == RIDER_JOINT for i in range(48, 56)), "the donor's rider points moved"
    g = X.compute_global_transforms(joints)
    assert g[BOARD_JOINT].translation == g[RIDER_JOINT].translation, "board joint is not on the rider joint"
    assert all(abs(c) < 1e-6 for c in joints[BOARD_JOINT].rotation[:3]), "board joint is not plain"

    # changes to the donor's own parts, as (offset in the part, new bytes): the installer makes the same ones
    patches = {}
    moun = bytearray(by[("moun", 0x45)])
    assert moun[24:32] == b"\x05" * 8, "the donor's rider pose is not the standing one"
    patches[("moun", 0x45)] = [(24, bytes([RIDER_POSE]) * 8)]
    skel_patch = []
    for sx, wj in WHEEL_JOINTS.items():
        assert all(abs(c) < 1e-6 for c in joints[wj].rotation[:3]), "wheel joint is not plain"
        assert not any(r.joint_index == wj for r in refs[48:56])
        c = to_ffxi(axle_centre(sx))                      # relative to the board joint, model axes
        local = invert_skin(c, (0, 1, 0), X.JointGlobal(g[BOARD_JOINT].rotation, (0.0, 0.0, 0.0)))[0]
        rec = 16 + 4 + wj * 30                            # the joint's record in the skeleton part
        skel_patch.append((rec, bytes([BOARD_JOINT])))                         # its parent: the board joint
        skel_patch.append((rec + 18, struct.pack("<3f", *local)))               # its place: the axle
    patches[(skel.name.rstrip("\x00 "), 0x29)] = skel_patch
    for key, plist in patches.items():
        blob = bytearray(by[key])
        for off, new in plist:
            blob[off:off + len(new)] = new
        by[key] = bytes(blob)
    donor_now = donor[:skel.start] + by[(skel.name.rstrip("\x00 "), 0x29)] + donor[skel.start + skel.size:]
    joints = X.parse_skeleton(donor_now, skel)
    g = X.compute_global_transforms(joints)
    for sx, wj in WHEEL_JOINTS.items():
        want = to_ffxi(axle_centre(sx))
        got = tuple(g[wj].translation[i] - g[BOARD_JOINT].translation[i] for i in range(3))
        assert max(abs(a - b) for a, b in zip(want, got)) < 1e-5, (wj, want, got)

    # which local axes of the board joint are pitch and roll: found by trying them, so the signs cannot be guessed wrong
    def world_of(local_axis, deg, v):
        q = X.quat_normalize(X.quat_mul(g[RIDER_JOINT].rotation, quat_axis(local_axis, deg)))
        return X.rotate_vec3(q, invert_skin((v[0], v[1], v[2]), (0, 1, 0), X.JointGlobal(g[BOARD_JOINT].rotation, (0, 0, 0)))[0])
    pitch_axis = roll_axis = None
    for axis in ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)):
        nose = world_of(axis, 20, (1.0, 0.0, 0.0))        # nose after 20 degrees: up means y negative
        right = world_of(axis, 20, (0.0, 0.0, 1.0))       # right edge after 20 degrees: down means y positive
        if nose[1] < -0.3 and abs(right[1]) < 1e-6:
            pitch_axis = axis
        if right[1] > 0.3 and abs(nose[1]) < 1e-6:
            roll_axis = axis
    assert pitch_axis and roll_axis, (pitch_axis, roll_axis)

    board = build_board()
    img = draw_texture()
    dxt = dxt3_encode(img)
    tex = build_texture_section(TEX_ID, TEX_NAME, TEX_W, TEX_H, dxt, False)
    mesh = mesh_section(board, joints)
    motions = build_motions(joints, (pitch_axis, roll_axis))
    olli = routine_section("olie", "oll0", 48, 3, 6, 1)   # not "oll?": the play command finds its clip by that pattern

    order = [("donor", "moun", 0x01), ("donor", "coff", 0x07), ("donor", "vdam", 0x07), ("donor", "cdam", 0x07),
             ("ours", "olie", olli), ("ours", TEX_ID, tex), ("donor", skel.name.rstrip("\x00 "), 0x29), ("ours", MESH_ID, mesh)]
    order += [("ours", n, motions[n]) for n in ("dam0", "chi0", "mvb0", "run0", "wlk0", "oll0")]
    order += [("donor", "moun", 0x45), ("donor", "info", 0x45), ("donor", "end", 0x00)]
    out, recipe, ours = bytearray(), [], bytearray()
    original = {}
    for s in secs:
        original.setdefault((s.name.rstrip("\x00 "), s.type_code), donor[s.start:s.start + s.size])
    for kind, name, x in order:
        if kind == "donor":
            blob = by[(name, x)]
            row = {"from": "donor", "name": name, "type": x, "size": len(blob), "sha256": sha(original[(name, x)])}
            if (name, x) in patches:
                row["patch"] = [[off, new.hex()] for off, new in patches[(name, x)]]
                row["patched_sha256"] = sha(blob)
            recipe.append(row)
        else:
            blob = x
            recipe.append({"from": "ours", "name": name, "offset": len(ours), "size": len(blob), "sha256": sha(blob)})
            ours += blob
        out += blob
    return bytes(out), recipe, bytes(ours), img, board


if __name__ == "__main__":
    donor_path, out_dir = sys.argv[1], sys.argv[2]
    donor = open(donor_path, "rb").read()
    dat, recipe, ours, img, board = build(donor)
    os.makedirs(out_dir, exist_ok=True)
    open(os.path.join(out_dir, "skateboard.DAT"), "wb").write(dat)
    open(os.path.join(out_dir, "skateboard_parts.bin"), "wb").write(ours)
    img.save(os.path.join(out_dir, "skateboard_texture.png"))
    manifest = {"donor": {"path": "ROM/360/11.DAT", "sha256": sha(donor), "size": len(donor)},
                "result": {"sha256": sha(dat), "size": len(dat)}, "parts": {"sha256": sha(ours), "size": len(ours)},
                "sections": recipe}
    json.dump(manifest, open(os.path.join(out_dir, "skateboard_recipe.json"), "w"), indent=1)
    print("built %d bytes, parts %d bytes, %d vertices, %d triangles" % (len(dat), len(ours), len(board.v), len(board.tris)))
