"""The in-game Weather window without the game: runs the add-on's own Lua (addons-src/weather) under LuaJIT with the
Ventures window's stand-ins for Ashita and ImGui (dev/ventures/venture_window.py), records what it draws and can paint
it to a PNG with the add-on's own pictures:

    python dev/weather/weather_window.py out.png [--size 2] [--zone 104] [--live 14] [--click "Jugner Forest"]

Needs lupa (with LuaJIT), Pillow and numpy.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(KIT, "dev", "ventures"))
import venture_window as VW  # noqa: E402

ADDON = os.path.join(KIT, "addons-src", "weather")

EXTRA = r"""
local py = ...
-- what the Weather add-on asks of Ashita beyond what the Ventures window does
local party = AshitaCore:GetMemoryManager():GetParty()
party.GetMemberZone = function(self, i) return py.zone() end
local res = AshitaCore:GetResourceManager()
res.GetString = function(self, table, id) return 'Zone ' .. tostring(id) end
"""


class Py(VW.Py):
    def zone(self):
        return self.win.zone


class Window(VW.Window):
    """The Ventures stand-ins with weather.lua loaded instead."""

    def __init__(self, ashita, time=1_800_000_000.0, zone=104, width=620, font=13, **kw):
        from PIL import ImageFont
        self.zone = zone
        self.ashita, self.addon, self.time, self.started = ashita, ADDON, float(time), float(time) - 100.0
        self.me, self.me_id = "Hurami", 7
        self.font_path = next((f for f in VW.FONTS if os.path.exists(f)), None)
        self._fonts, self._images, self._ImageFont = {}, {}, ImageFont
        probe = ImageFont.truetype(self.font_path, 100) if self.font_path else None
        self._ratio = (sum(probe.getmetrics()) / 100.0) if probe else 1.2
        self.textures = {}
        self.lua = VW.lupa.LuaRuntime(unpack_returned_tuples=True)
        py = Py(self)
        self.lua.eval("function(src, py) return assert(loadstring(src))(py) end")(VW.BOOT, py)
        self.lua.eval("function(src, py) return assert(loadstring(src))(py) end")(EXTRA, py)
        self.im = self.lua.globals().IM
        self.im.base = font
        self.im["global"] = kw.get("font_scale", 1.0)
        self.im.sized = True
        self.set_width(width)
        self.mod = self.lua.eval("function(p) return dofile(p) end")(os.path.join(ADDON, "weather.lua"))
        gfx = self.mod.gfx
        gfx.loadFile = self._load
        gfx.loadItem = lambda item_id: None
        gfx.MAX_LOADS = 10_000
        self.handlers = self.lua.globals().HANDLERS
        self.handlers["load"]()
        self.cmds, self.items, self.content = [], [], (0, 0)

    def packet(self, pid, data):
        e = self.lua.table_from({"id": pid, "data": data})          # (bytes: a Lua string byte for byte)
        self.handlers["packet_in"](e)

    def zone_in(self, zone, weather):
        data = bytearray(0x100)
        data[0x30:0x34] = int(zone).to_bytes(4, "little")
        data[0x68:0x6A] = int(weather).to_bytes(2, "little")
        self.packet(0x00A, bytes(data))

    def weather_change(self, weather):
        data = bytearray(0x10)
        data[0x08:0x0A] = int(weather).to_bytes(2, "little")
        self.packet(0x057, bytes(data))

    def press(self, label):
        """Click the thing whose text is exactly `label`."""
        for c in self.cmds:
            if c[0] == "text" and c[4] == label:
                return self.frame(click=(c[1] + 3, c[2] + 3))
        raise AssertionError(f"no text {label!r} in the window")

    def images(self):
        return [os.path.relpath(self.textures[c[1]], os.path.join(ADDON, "assets")).replace(os.sep, "/") for c in self.cmds if c[0] == "image"]


def main(argv):
    import tempfile
    out = argv[1] if len(argv) > 1 and not argv[1].startswith("--") else "weather.png"
    opt = lambda k, d: argv[argv.index(k) + 1] if k in argv else d
    w = Window(tempfile.mkdtemp(), zone=int(opt("--zone", 104)), width=int(opt("--width", 620)))
    if "--live" in argv:
        w.zone_in(int(opt("--zone", 104)), int(opt("--live", 14)))
    w.command("/weather size " + opt("--size", "2"))
    w.frame(advance=3.0)
    if "--click" in argv:
        w.frame(click=opt("--click", ""))
    w.frame(advance=1.5)
    w.paint().save(out)
    print("painted", out)


if __name__ == "__main__":
    main(sys.argv)
