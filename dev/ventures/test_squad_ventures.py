"""squad_ventures.lua with a stand-in game (python3 dev/ventures/test_squad_ventures.py; needs lupa)."""
import os
import tempfile
import time
import unittest

from lupa import LuaRuntime

HERE = os.path.dirname(os.path.abspath(__file__))


class SquadVentures(unittest.TestCase):
    def setUp(self):
        self.kit = tempfile.mkdtemp() + "/"
        os.makedirs(self.kit + "ventures")
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute("""
            package.preload['modules/custom/lua/kit_paths'] = function() return { kit = KIT } end
            xi = { objType = { TRUST = 2 } }
            said, gil, levels, dismissed = {}, 0, {}, {}
            function AddSquadExp(id, job, gain, cap)
                levels[id] = (levels[id] or 0) + gain
                if gain >= 3000 then return { gained = 1, level = 21 } end
                return { gained = 0, level = 20 }
            end
            trust = { getObjType = function() return 2 end, getLocalVar = function(_, k) return 11 end }
            player = {
                getName = function() return 'Hurami' end, getID = function() return 1 end,
                addGil = function(_, n) gil = gil + n end,
                getPartyWithTrusts = function() return { trust } end,
            }
            squad = { { id = 11, slot = 1, name = 'Ayame', mjob = 1 }, { id = 12, slot = 2, name = 'Naji', mjob = 3 } }
            function say(p, text) said[#said + 1] = text end
            function dismiss(m) dismissed[#dismissed + 1] = m end
        """.replace("KIT", repr(self.kit)))
        self.V = self.lua.execute("return dofile(%r)" % os.path.join(HERE, "squad_ventures.lua"))

    def write(self, name, text):
        with open(self.kit + "ventures/" + name, "w") as f:
            f.write(text)

    def said(self):
        t = self.lua.eval("said")
        return [t[i] for i in range(1, len(t) + 1)]

    def test_away_blocks_calling_and_sends_home(self):
        self.write("away.txt", f"Hurami|1|{int(time.time()) + 5400}|Qufim Island (the shore)\n")
        line = self.V.away(self.lua.eval("player"), self.lua.eval("squad[1]"))
        self.assertIn("Ayame is away on a venture at Qufim Island", line)
        self.assertIn("1h 3", line)
        self.assertIn("the Ventures button in the Squads menu", line)
        self.assertNotIn("/venture", line, "the add-on is not loaded until that button is clicked: the command alone does nothing")
        self.assertLess(len(line), 200)
        self.assertIsNone(self.V.away(self.lua.eval("player"), self.lua.eval("squad[2]")))
        self.V.look(self.lua.eval("player"), self.lua.eval("squad"), self.lua.eval("dismiss"), self.lua.eval("say"))
        self.assertEqual(len(self.lua.eval("dismissed")), 1)
        self.assertIn("heads off on a venture", self.said()[0])

    def test_takes_in_once(self):
        self.write("in.txt", "v1|Hurami|120|Qufim Island|1:6000,2:6000\nv2|Someone|5|X|1:10\n")
        for _ in range(2):
            self.V.look(self.lua.eval("player"), self.lua.eval("squad"), self.lua.eval("dismiss"), self.lua.eval("say"))
        self.assertEqual(self.lua.eval("gil"), 120)
        self.assertEqual(self.lua.eval("levels[11]"), 6000)
        self.assertEqual(self.lua.eval("levels[12]"), 6000)
        text = " ".join(self.said())
        self.assertIn("Ayame and Naji are back from Qufim Island!", text)
        self.assertIn("reaches level 21", text)
        self.assertIn("6,000 exp", text)
        with open(self.kit + "ventures/out.txt") as f:
            self.assertEqual(f.read(), "v1|ok\n")

    def test_already_done_in_out_file(self):
        self.write("out.txt", "v1|ok\n")
        self.write("in.txt", "v1|Hurami|120|Qufim Island|1:6000\n")
        V = self.lua.execute("return dofile(%r)" % os.path.join(HERE, "squad_ventures.lua"))
        V.look(self.lua.eval("player"), self.lua.eval("squad"), self.lua.eval("dismiss"), self.lua.eval("say"))
        self.assertEqual(self.lua.eval("gil"), 0)


    # ---- (2026-12-03) hooks for whatever else a venture brings home
    def add_hook(self):
        self.lua.globals().V_ = self.V
        self.lua.execute("""
            calls = {}
            V_.homeHooks.test = function(p, venture, tell)
                calls[#calls + 1] = { id = venture.id, camp = venture.camp, hours = venture.hours, mates = venture.mates }
                tell(p, 'hook says hello')
            end
        """)

    def calls(self):
        t = self.lua.eval("calls")
        return [dict(t[i]) for i in range(1, len(t) + 1)]

    def look(self):
        self.V.look(self.lua.eval("player"), self.lua.eval("squad"), self.lua.eval("dismiss"), self.lua.eval("say"))

    def test_hook_gets_the_hours_the_launcher_wrote(self):
        self.add_hook()
        self.write("in.txt", "v1|Hurami|0|Qufim Island|1:0,2:0|43200\n")            # two mates already 75: no exp, 12 hours
        self.look()
        self.look()
        calls = self.calls()
        self.assertEqual(len(calls), 1, "once a venture")
        self.assertEqual((calls[0]["id"], calls[0]["camp"], calls[0]["mates"]), ("v1", "Qufim Island", 2))
        self.assertAlmostEqual(calls[0]["hours"], 12.0)
        self.assertIn("hook says hello", self.said())
        self.assertEqual(self.lua.eval("levels[11]"), None, "the sixth field is not taken for exp")

    def test_hook_hours_from_the_exp_without_the_sixth_field(self):
        self.add_hook()
        self.write("in.txt", "v1|Hurami|120|Qufim Island|1:6000,2:0\n")                # an older launcher or hub: 2 hours by the exp
        self.look()
        self.assertAlmostEqual(self.calls()[0]["hours"], 2.0)

    def test_hook_no_time_known_is_zero_hours(self):
        self.add_hook()
        self.write("in.txt", "v1|Hurami|0|Qufim Island|1:0\n")
        self.look()
        self.assertEqual(self.calls()[0]["hours"], 0)

    def test_a_failing_hook_never_stops_the_hand_in(self):
        self.lua.globals().V_ = self.V
        self.lua.execute("V_.homeHooks.broken = function() error('boom') end")
        self.write("in.txt", "v1|Hurami|120|Qufim Island|1:6000|7200\n")
        self.look()
        self.assertEqual(self.lua.eval("gil"), 120)
        with open(self.kit + "ventures/out.txt") as f:
            self.assertEqual(f.read(), "v1|ok\n")

    def test_no_hook_for_someone_elses_venture_or_unknown_mates(self):
        self.add_hook()
        self.write("in.txt", "v2|Someone|5|X|1:10|3600\nv3|Hurami|5|X|9:10|3600\n")   # another character; a slot that is gone
        self.look()
        self.assertEqual(self.calls(), [])

if __name__ == "__main__":
    unittest.main(verbosity=1)
