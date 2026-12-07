"""Unit tests for Track 1 (4K/High-DPI fix), Track 2 (Squad Tactics), and Track 3 (World Chronicle)."""
import json
import os
import sys
import tempfile
import unittest

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if KIT not in sys.path:
    sys.path.insert(0, KIT)
sys.path.insert(0, os.path.join(KIT, "squad-chat"))
sys.path.insert(0, os.path.join(KIT, "crowds", "bots"))

import launcher_core as core
import squad_tactics
import world_chronicle as wc


class TestTrack1FourKDpiFix(unittest.TestCase):
    def test_4k_syncs_menu_resolution_and_sets_dpi_compat(self):
        with tempfile.TemporaryDirectory() as tmp:
            ashita = os.path.join(tmp, "ashita")
            game = os.path.join(tmp, "ffxi")
            os.makedirs(ashita)
            os.makedirs(game)
            for p in (os.path.join(ashita, "Ashita-cli.exe"), os.path.join(game, "pol.exe")):
                open(p, "wb").write(b"MZ")
            written = []
            vals = dict(core.GRAPHICS_DEFAULTS, screen_w=3840, screen_h=2160, menu_w=1920, menu_h=1080)
            self.assertIn("4K", core.aspect_warning(vals))
            fixed, report = core.apply_4k_dpi_fix(
                vals, ashita_dir=ashita, game_dir=game, reg_writer=lambda p, v: written.append((p, v))
            )
            self.assertEqual((fixed["menu_w"], fixed["menu_h"]), (3840, 2160))
            self.assertTrue(report["matched_menu"])
            self.assertEqual(report["recommended_menu_scale"], 1.75)
            self.assertEqual(report["recommended_gambits_scale"], 160)
            self.assertEqual(len(written), 2)
            self.assertTrue(all(v == "~ HIGHDPIAWARE" for _, v in written))


class TestTrack2SquadTactics(unittest.TestCase):
    def test_parse_natural_directives_and_presets(self):
        d1 = squad_tactics.parse_directive("Kael hold tp for my skillchain", ["Kael", "Lyra"])
        self.assertEqual(d1["target"], "Kael")
        self.assertEqual((d1["action"], d1["value"]), ("hold_tp", "on"))

        d2 = squad_tactics.parse_directive("everyone play defensive and focus healing", ["Kael", "Lyra"])
        self.assertEqual(d2["target"], "ALL")
        self.assertEqual((d2["action"], d2["value"]), ("stance", "defensive"))

        d3 = squad_tactics.parse_directive("Lyra switch to MP-Conserve Healer gambits", ["Kael", "Lyra"])
        self.assertEqual(d3["target"], "Lyra")
        self.assertEqual((d3["action"], d3["value"]), ("gambit_preset", "mp_saver_healer"))

    def test_apply_directive_persists_state_and_emits_cmd(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = squad_tactics.parse_directive("Kael hold tp", ["Kael"])
            squad_tactics.apply_directive(tmp, d, speaker="Hero")
            out = open(squad_tactics.out_path(tmp), encoding="utf-8").read()
            self.assertIn("CMD\tKael\thold_tp\ton", out)
            ctx = squad_tactics.prompt_context(tmp, "Kael")
            self.assertIn("hold_tp=on", ctx)


class TestTrack3WorldChronicle(unittest.TestCase):
    def test_signet_and_camp_interactions_persist_history_and_emit_actions(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = os.path.join(tmp, "world_history.db")
            server = os.path.join(tmp, "server")
            os.makedirs(os.path.join(server, "modules", "custom", "lua"))
            ch = wc.WorldChronicle(db)
            ch.set_goal("Aldric", "needs_signet", status="open")

            prompt, trig = wc.process_player_message(
                "Aldric", "Hero", "talk to the gate guard by the exit for signet!",
                info={"zone": "South San d'Oria"}, server_dir=server, chronicle=ch,
            )
            self.assertIsNotNone(trig)
            self.assertEqual(trig["lua_action"], "get_signet")
            self.assertEqual(trig["relationship"]["role"], "mentor")
            self.assertIn("mentor", prompt)
            self.assertIn("Signet", prompt)

            # Camp recommendation triggers go_hunt
            prompt2, trig2 = wc.process_player_message(
                "Aldric", "Hero", "try hunting in Valkurm once you hit 12",
                info={"zone": "South San d'Oria"}, server_dir=server, chronicle=ch,
            )
            self.assertEqual(trig2["lua_action"], "go_hunt")
            self.assertEqual(trig2["arg"].lower(), "valkurm")

            actions_file = os.path.join(server, "modules", "custom", "lua", "bots_actions_out.txt")
            lines = open(actions_file, encoding="utf-8").read().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertTrue(lines[0].startswith("ACTION\tAldric\tget_signet\t"))
            self.assertTrue(lines[1].startswith("ACTION\tAldric\tgo_hunt\tValkurm\tHero"))

            # Weeks later: history still recalls both events
            hist = ch.history_for("Aldric", "Hero")
            self.assertEqual(len(hist["shared"]), 2)
            self.assertGreaterEqual(hist["relationship"]["affinity"], 40)

    def test_ffxi_progression_archetype_and_milestones(self):
        import ffxi_knowledge as kb
        with tempfile.TemporaryDirectory() as tmp:
            ch = wc.WorldChronicle(os.path.join(tmp, "world_history.db"))
            a1 = ch.get_or_create_archetype("Aldric")
            a2 = ch.get_or_create_archetype("Aldric")
            self.assertEqual(a1["id"], a2["id"])

            # Lv 18 bot gets Valkurm Dunes + Subjob Quest milestone
            prompt18, _ = wc.process_player_message(
                "Aldric", "Hero", "hey how's leveling going?",
                info={"lvl": 18, "nation": "Bastok", "zone": "Valkurm Dunes"}, chronicle=ch,
            )
            self.assertIn("Valkurm Dunes", prompt18)
            self.assertIn("Unlock Support Job", prompt18)
            self.assertIn(a1["label"], prompt18)

            # Lv 70 bot gets Bhaflau Thickets + Maat (Genkai 5) milestone & reacts to Maat advice
            prompt70, trig = wc.process_player_message(
                "Aldric", "Hero", "bring hi-potions and sleep potions for Maat!",
                info={"lvl": 70, "nation": "Bastok", "zone": "Ru'Lude Gardens"}, chronicle=ch,
            )
            self.assertEqual(trig["id"], "genkai_help")
            self.assertEqual(kb.active_milestone(70)["id"], "genkai_5")
            self.assertIn("Bhaflau Thickets", prompt70)
            self.assertIn("Maat", prompt70)

            # Asking a bot about a quest or leveling camp injects exact 75-era facts offline
            q_subjob = kb.lookup_question("hey how do i unlock my subjob?")
            self.assertIn("Selbina", q_subjob)
            self.assertIn("Magicked Skull", q_subjob)
            q_camp = kb.lookup_question("where should i level at 35?")
            self.assertIn("Garlaige Citadel", q_camp)
            prompt_qa, _ = wc.process_player_message(
                "Aldric", "Hero", "how do I get a chocobo license?",
                info={"lvl": 25, "nation": "Bastok"}, chronicle=ch,
            )
            self.assertIn("Chocobo's Wounds", prompt_qa)
            self.assertIn("Gysahl Greens", prompt_qa)

    def test_affinity_and_job_gated_npc_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = os.path.join(tmp, "server")
            os.makedirs(os.path.join(server, "modules", "custom", "lua"))
            ch = wc.WorldChronicle(os.path.join(tmp, "world_history.db"))

            # WAR bot declines PL-heal (wrong job)
            p_war, t_war = wc.process_player_message(
                "Garrick", "Hero", "can you powerlevel heal me from outside the party?",
                info={"job": "WAR", "lvl": 50}, server_dir=server, chronicle=ch,
            )
            self.assertFalse(t_war["accepted"])
            self.assertIn("isn't a healer", p_war)

            # High-affinity WHM accepts PL-heal, Emergency Raise, and Teleport-Dem
            ch.update_relationship("Elowen", "Hero", delta=30, role="friend")
            _, t_pl = wc.process_player_message(
                "Elowen", "Hero", "hey can you pl me in Valkurm?",
                info={"job": "WHM", "lvl": 55}, server_dir=server, chronicle=ch,
            )
            self.assertTrue(t_pl["accepted"])
            self.assertEqual(t_pl["lua_action"], "powerlevel_heal")

            _, t_tele = wc.process_player_message(
                "Elowen", "Hero", "any chance of a tele dem?",
                info={"job": "WHM", "lvl": 55}, server_dir=server, chronicle=ch,
            )
            self.assertTrue(t_tele["accepted"])
            self.assertEqual(t_tele["lua_action"], "teleport_taxi")
            self.assertEqual(t_tele["arg"], "Teleport-Dem")

            _, t_craft = wc.process_player_message(
                "Elowen", "Hero", "could you craft me some Sole Sushi?",
                info={"job": "WHM", "lvl": 55}, server_dir=server, chronicle=ch,
            )
            self.assertTrue(t_craft["accepted"])
            self.assertEqual(t_craft["lua_action"], "craft_commission")

            actions_file = os.path.join(server, "modules", "custom", "lua", "bots_actions_out.txt")
            with open(actions_file, encoding="utf-8") as fh:
                lines = fh.read().splitlines()
            self.assertEqual(len(lines), 3)
            self.assertIn("ACTION\tElowen\tpowerlevel_heal\t", lines[0])
            self.assertIn("ACTION\tElowen\tteleport_taxi\tTeleport-Dem\tHero", lines[1])
            self.assertIn("ACTION\tElowen\tcraft_commission\t", lines[2])


class TestProximityVoiceRelay(unittest.TestCase):
    @staticmethod
    def _sample_wav(amplitude=10000):
        import io, struct, wave
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(struct.pack("<8h", *([amplitude, -amplitude] * 4)))
        return buf.getvalue()

    def test_proximity_gain_pcm_scaling_and_coop_relay_filtering(self):
        import io, struct, wave
        import npc_voice

        self.assertIn(npc_voice.pick_voice("Elowen", race="Mithra"), npc_voice.FEMALE_VOICES)
        self.assertIn(npc_voice.pick_voice("Garrick", race="Galka"), npc_voice.MALE_VOICES)

        gains = npc_voice.parse_nearby_gains("Friend:12.5|FarAway:40.0", direct_player="Hero")
        self.assertEqual(gains["hero"], 1.0)
        self.assertAlmostEqual(gains["friend"], 0.5, places=2)
        self.assertNotIn("faraway", gains)

        wav = self._sample_wav(10000)
        half_wav = npc_voice.scale_wav_pcm(wav, 0.5)
        with wave.open(io.BytesIO(half_wav), "rb") as w:
            s0 = struct.unpack("<h", w.readframes(1))[0]
        self.assertEqual(s0, 5000)

        relay = npc_voice.VoiceRelay(port=0)
        port = relay.start("127.0.0.1")
        try:
            relay.publish("Elowen", "Careful of Bogys!", wav, gains)
            got_friend = []
            rx_friend = npc_voice.VoiceReceiver("Friend", relay_url=f"http://127.0.0.1:{port}",
                                                play_fn=lambda b: got_friend.append(b))
            self.assertTrue(rx_friend.poll_once())
            self.assertEqual(len(got_friend), 1)
            with wave.open(io.BytesIO(got_friend[0]), "rb") as w:
                self.assertEqual(struct.unpack("<h", w.readframes(1))[0], 5000)

            # Out-of-range player hears nothing (204)
            got_far = []
            rx_far = npc_voice.VoiceReceiver("FarAway", relay_url=f"http://127.0.0.1:{port}",
                                             play_fn=lambda b: got_far.append(b))
            self.assertFalse(rx_far.poll_once())
            self.assertEqual(len(got_far), 0)
        finally:
            relay.stop()

    def test_appearance_driven_voice_design_and_instruct_payload(self):
        import http.server, threading
        import npc_voice

        galka = npc_voice.build_voice_profile(
            "Brog", race="Galka", face=6, size=2, job="WAR", level=65,
            archetype="dunes_survivor", mood="a bit grumpy",
        )
        self.assertIn(galka["voice"], npc_voice.MALE_VOICES)
        self.assertIn("booming", galka["instruct"])
        self.assertIn("deeper", galka["instruct"])
        self.assertLess(galka["speed"], 1.0)

        taru = npc_voice.build_voice_profile(
            "Pipi", race="Tarutaru F", face=2, size=0, job="BLM", level=10,
            archetype="eager_newbie", mood="cheerful",
        )
        self.assertIn(taru["voice"], npc_voice.FEMALE_VOICES)
        self.assertIn("high-pitched", taru["instruct"])
        self.assertGreater(taru["speed"], 1.05)

        shantotto = npc_voice.build_voice_profile("Shantotto", race="Tarutaru F")
        self.assertIn("archmage", shantotto["instruct"])

        seen = []
        wav = self._sample_wav(4000)

        class FakeTTS(http.server.BaseHTTPRequestHandler):
            log_message = lambda *a, **k: None
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0") or 0)
                seen.append(json.loads(self.rfile.read(length).decode("utf-8")))
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(wav)))
                self.end_headers()
                self.wfile.write(wav)

        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeTTS)
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            url = f"http://127.0.0.1:{httpd.server_address[1]}"
            got = npc_voice.synthesize_wav(
                "Watch for Bogys!", galka["voice"], url=url,
                instruct=galka["instruct"], speed=galka["speed"],
            )
            self.assertEqual(got, wav)
            self.assertEqual(seen[0]["instruct"], galka["instruct"])
            self.assertEqual(seen[0]["speed"], galka["speed"])
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
