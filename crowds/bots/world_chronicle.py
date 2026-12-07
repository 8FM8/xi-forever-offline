"""Dwarf-Fortress-style World Chronicle & Goal-Driven Interaction Harness for FFXI Bot Players.

Maintains a shared SQLite database (<bots>/chat_memory/world_history.db) of:
  - Permanent life events per bot (mentors, wipes, hunts, trades, advice received)
  - Persistent relationship graph (affinity, role: mentor/friend/party_buddy/rival)
  - Active goals/needs (needs_signet, looking_for_camp, looking_for_party, needs_ah)

Matches player /say, /tell, and party replies against a structured FFXI interaction database
to emit real gameplay actions (bots_actions_out.txt: ACTION<TAB>bot<TAB>action<TAB>arg<TAB>by)
and ground the bot's LLM replies in real shared history.

Standard library only (sqlite3).
"""
from __future__ import annotations

from contextlib import contextmanager
import os
import re
import sqlite3
import time

try:
    import ffxi_knowledge as kb
except Exception:
    kb = None
try:
    import sys as _sys
    _kit = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if _kit not in _sys.path:
        _sys.path.insert(0, _kit)
    import ffxi_wiki_rag as wiki_rag
except Exception:
    wiki_rag = None

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.join(HERE, "chat_memory", "world_history.db")

CAMP_ZONES = (
    "valkurm", "dunes", "qufim", "ronfaure", "gustaberg", "sarutabaruta",
    "jugner", "la theine", "konschtat", "tahrongi", "buburimu",
    "crawlers nest", "garlaige", "yuhtunga", "yhoator", "bibiki",
)

# Structured FFXI behavioral interaction database:
# (id, goal_name, trigger_regex, lua_action, affinity_delta, role_upgrade, summary_template)
INTERACTIONS = [
    {
        "id": "signet",
        "goal": "needs_signet",
        "pattern": re.compile(r"\b(signet|gate\s+guard|guard\s+by\s+the\s+(?:gate|exit)|conquest\s+guard|talk\s+to\s+the\s+guard)\b", re.I),
        "lua_action": "get_signet",
        "affinity": 25,
        "role": "mentor",
        "memory": "{other} showed me where to get Signet",
        "prompt_hint": "You just learned where to get Signet from {other} and are heading to the gate guard to get Signet before going out to hunt.",
    },
    {
        "id": "camp",
        "goal": "looking_for_camp",
        "pattern": re.compile(r"\b(" + "|".join(re.escape(z) for z in CAMP_ZONES) + r")\b", re.I),
        "lua_action": "go_hunt",
        "affinity": 15,
        "role": "friend",
        "memory": "{other} recommended hunting in {arg}",
        "prompt_hint": "You are taking {other}'s advice and heading to {arg} to hunt monsters.",
    },
    {
        "id": "party",
        "goal": "looking_for_party",
        "pattern": re.compile(r"\b(join\s+(?:my|our)\s+(?:party|pt)|want\s+a\s+(?:party|pt)|come\s+(?:exp|hunt|level)\s+with\s+(?:me|us)|send(?:ing)?\s+(?:you\s+)?(?:an?\s+)?inv(?:ite)?)\b", re.I),
        "lua_action": "invite_ready",
        "affinity": 20,
        "role": "party_buddy",
        "memory": "{other} invited me to party up",
        "prompt_hint": "{other} just asked you to party up; you are excited to group with them.",
    },
    {
        "id": "auction_house",
        "goal": "needs_ah",
        "pattern": re.compile(r"\b(auction\s+house|\bah\b|sell\s+it\s+on\s+ah|check\s+(?:the\s+)?ah)\b", re.I),
        "lua_action": "visit_ah",
        "affinity": 10,
        "role": "friend",
        "memory": "{other} pointed me to the Auction House",
        "prompt_hint": "You are heading to the Auction House based on {other}'s tip.",
    },
    {
        "id": "subjob_help",
        "goal": "subjob_quest",
        "pattern": re.compile(r"\b(subjob|sub\s*job|selbina|mhaura|magicked\s+skull|damselfly\s+worm|crab\s+apron|elder\s+memories)\b", re.I),
        "lua_action": "go_quest",
        "affinity": 25,
        "role": "mentor",
        "memory": "{other} helped me with my subjob quest ({arg})",
        "prompt_hint": "{other} just gave you advice on unlocking your subjob; you are stoked to farm the items in Valkurm.",
    },
    {
        "id": "chocobo_help",
        "goal": "chocobo_license",
        "pattern": re.compile(r"\b(chocobo|gysahl\s+greens?|upper\s+jeuno|brutus)\b", re.I),
        "lua_action": "go_quest",
        "affinity": 20,
        "role": "mentor",
        "memory": "{other} helped me with the Chocobo License ({arg})",
        "prompt_hint": "You are excited to finish Chocobo's Wounds in Upper Jeuno thanks to {other}.",
    },
    {
        "id": "genkai_help",
        "goal": "genkai_1",
        "pattern": re.compile(r"\b(maat|genkai|limit\s+break|lb\s*[1-5]|testimony|exoray\s+mold|ancient\s+papyrus|bomb\s+coal|boreal)\b", re.I),
        "lua_action": "go_quest",
        "affinity": 30,
        "role": "mentor",
        "memory": "{other} advised me on Limit Break / Maat ({arg})",
        "prompt_hint": "{other} just shared Limit Break / Maat advice; you are hyped to break your level cap.",
    },
    {
        "id": "af_help",
        "goal": "af_quests",
        "pattern": re.compile(r"\b(artifact\s+armor|\baf[1-3]?\b|coffer\s+key|eldieme|oztroja|beadeaux|davoi)\b", re.I),
        "lua_action": "go_quest",
        "affinity": 20,
        "role": "friend",
        "memory": "{other} talked Artifact Armor quests with me ({arg})",
        "prompt_hint": "You are planning your next Artifact Armor piece after talking with {other}.",
    },
]

HEALER_JOBS = frozenset({"WHM", "RDM", "PLD", "SMN", "BRD"})
TELEPORT_SPELLS = {
    "holla": 36, "dem": 36, "mea": 36,
    "yhoat": 38, "altep": 38, "vahzl": 42,
}

# Affinity- and job-gated NPC tools the player can request in /tell, /say, or /p.
NPC_TOOLS = [
    {
        "id": "powerlevel_heal",
        "pattern": re.compile(r"\b(power\s*level|pl\s+me|heal\s+me\s+from\s+outside|cure\s+me\s+outside|outside\s+heal(?:s|ing)?|be\s+my\s+pl)\b", re.I),
        "lua_action": "powerlevel_heal",
        "jobs": HEALER_JOBS,
        "min_lvl": 15,
        "min_affinity": 15,
        "free_archetypes": ("helpful_mentor", "quiet_reliable"),
        "affinity_delta": 10,
        "memory": "Powerlevel-healed {other} from outside the party",
        "accept_hint": "You agreed to follow {other} outside their party and powerlevel-heal them (Cure/Regen/Protect/Shell/Haste). Tell them you're on your way!",
        "wrong_job_hint": "{other} asked for powerlevel heals, but your job ({job} Lv.{lvl}) isn't a healer/PL job. Joke about it naturally.",
        "low_affinity_hint": "{other} (a stranger, affinity {affinity}) asked you to powerlevel-heal them for free. Politely decline or say you're busy unless you know them better or they group up first.",
    },
    {
        "id": "emergency_raise",
        "pattern": re.compile(r"\b(raise\s+me|need\s+(?:a\s+)?raise|can\s+(?:you|anyone)\s+raise|dead\s+in\s+|tractor\s+and\s+raise|r[123]\s+pl[sz]?)\b", re.I),
        "lua_action": "emergency_raise",
        "jobs": frozenset({"WHM", "RDM", "PLD", "SMN"}),
        "min_lvl": 25,
        "min_affinity": 0,
        "free_archetypes": ("helpful_mentor", "dunes_survivor", "quiet_reliable", "late_night_grinder"),
        "affinity_delta": 20,
        "memory": "Ran out to cast Raise on {other}",
        "accept_hint": "You are dropping what you're doing to run over and cast Raise on {other}! Reassure them not to homepoint yet.",
        "wrong_job_hint": "{other} needs a Raise, but your job ({job} Lv.{lvl}) doesn't have Raise yet. Sympathize and suggest shouting for a WHM.",
        "low_affinity_hint": "{other} needs a Raise, and you're busy right now.",
    },
    {
        "id": "teleport_taxi",
        "pattern": re.compile(r"\b(?:tele(?:port)?[\s\-]*(holla|dem|mea|yhoat|altep|vahzl)|warp\s*2|warp\s*ii)\b", re.I),
        "lua_action": "teleport_taxi",
        "jobs": frozenset({"WHM", "BLM"}),
        "min_lvl": 36,
        "min_affinity": 0,
        "free_archetypes": ("helpful_mentor", "chill_crafter", "late_night_grinder"),
        "affinity_delta": 8,
        "memory": "Cast {arg} taxi for {other}",
        "accept_hint": "You agreed to cast {arg} for {other}. Tell them to toss an invite (and joke about a 1k gil tip if you barely know them, or free for friends).",
        "wrong_job_hint": "{other} asked for a teleport/warp ({arg}), but your job ({job} Lv.{lvl}) can't cast that.",
        "low_affinity_hint": "{other} asked for a teleport ({arg}); ask for a 1k-2k gil tip or say you're mid-camp.",
    },
    {
        "id": "follow_me",
        "pattern": re.compile(r"\b(follow\s+me|come\s+with\s+me|escort\s+me|walk\s+with\s+me)\b", re.I),
        "lua_action": "follow",
        "jobs": None,
        "min_lvl": 1,
        "min_affinity": 5,
        "free_archetypes": ("helpful_mentor", "eager_newbie", "lore_explorer", "quiet_reliable"),
        "affinity_delta": 5,
        "memory": "Followed and traveled with {other}",
        "accept_hint": "You are following {other} now! Let them know you're right behind them.",
        "wrong_job_hint": "",
        "low_affinity_hint": "{other} asked you to follow them, but you barely know them yet; ask where they're headed first.",
    },
    {
        "id": "stay_here",
        "pattern": re.compile(r"\b(stay\s+here|wait\s+here|stop\s+following|hold\s+position)\b", re.I),
        "lua_action": "stay",
        "jobs": None,
        "min_lvl": 1,
        "min_affinity": -100,
        "free_archetypes": (),
        "affinity_delta": 0,
        "memory": "Waited for {other}",
        "accept_hint": "You stopped following and are waiting right here for {other}.",
        "wrong_job_hint": "",
        "low_affinity_hint": "",
    },
    {
        "id": "craft_commission",
        "pattern": re.compile(r"\b(?:craft|synth|make)\s+(?:me\s+)?(?:some\s+|a\s+|an\s+)?([A-Za-z0-9'\- ]{2,32})", re.I),
        "lua_action": "craft_commission",
        "jobs": None,
        "min_lvl": 1,
        "min_affinity": 0,
        "free_archetypes": ("chill_crafter", "helpful_mentor"),
        "affinity_delta": 10,
        "memory": "Crafted {arg} for {other}",
        "accept_hint": "You agreed to try synthing {arg} for {other} (mention mats/crystal and hoping for an HQ proc!).",
        "wrong_job_hint": "",
        "low_affinity_hint": "{other} asked you to synth {arg}; tell them to bring the mats + crystal and a small tip.",
    },
    {
        "id": "trade_item",
        "pattern": re.compile(r"\b(?:trade|sell|spare|got\s+any)\s+(?:me\s+)?(?:some\s+|a\s+|an\s+)?(echo\s+drops?|sneak\s+oil|prism\s+powder|sole\s+sushi|meat\s+mithkabob|hi[\-\s]?potions?|ethers?|crystals?|gysahl\s+greens?)\b", re.I),
        "lua_action": "trade_item",
        "jobs": None,
        "min_lvl": 1,
        "min_affinity": 0,
        "free_archetypes": ("chill_crafter", "helpful_mentor", "dunes_survivor"),
        "affinity_delta": 8,
        "memory": "Traded {arg} with {other}",
        "accept_hint": "You have some {arg} to trade {other}; tell them to open a trade window!",
        "wrong_job_hint": "",
        "low_affinity_hint": "{other} wants {arg}; haggle a fair AH-ish price in character.",
    },
]


class WorldChronicle:
    """SQLite-backed Dwarf-Fortress-style history, relationship, and goal store."""

    def __init__(self, db_path: str = DEFAULT_DB):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts INTEGER NOT NULL,
                    bot TEXT NOT NULL,
                    other TEXT NOT NULL DEFAULT '',
                    zone TEXT NOT NULL DEFAULT '',
                    event_type TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    sentiment INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_events_bot ON events(bot, ts DESC);
                CREATE INDEX IF NOT EXISTS idx_events_pair ON events(bot, other, ts DESC);

                CREATE TABLE IF NOT EXISTS relationships (
                    bot TEXT NOT NULL,
                    other TEXT NOT NULL,
                    affinity INTEGER NOT NULL DEFAULT 0,
                    role TEXT NOT NULL DEFAULT 'acquaintance',
                    interactions INTEGER NOT NULL DEFAULT 0,
                    updated_ts INTEGER NOT NULL,
                    PRIMARY KEY (bot, other)
                );

                CREATE TABLE IF NOT EXISTS goals (
                    bot TEXT NOT NULL,
                    goal TEXT NOT NULL,
                    target TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'open',
                    opened_ts INTEGER NOT NULL,
                    updated_ts INTEGER NOT NULL,
                    PRIMARY KEY (bot, goal)
                );

                CREATE TABLE IF NOT EXISTS bot_profiles (
                    bot TEXT PRIMARY KEY,
                    archetype_id TEXT NOT NULL,
                    created_ts INTEGER NOT NULL
                );
                """
            )

    def record_event(self, bot: str, event_type: str, detail: str, other: str = "",
                     zone: str = "", sentiment: int = 0, ts: int | None = None) -> None:
        now = int(time.time() if ts is None else ts)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO events (ts, bot, other, zone, event_type, detail, sentiment) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (now, str(bot), str(other), str(zone), str(event_type), str(detail)[:300], int(sentiment)),
            )

    def update_relationship(self, bot: str, other: str, delta: int = 0, role: str | None = None,
                            ts: int | None = None) -> dict:
        now = int(time.time() if ts is None else ts)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT affinity, role, interactions FROM relationships WHERE bot = ? AND other = ?",
                (bot, other),
            ).fetchone()
            if row is None:
                affinity = max(-100, min(100, int(delta)))
                cur_role = role or ("friend" if affinity >= 20 else "acquaintance")
                interactions = 1
                conn.execute(
                    "INSERT INTO relationships (bot, other, affinity, role, interactions, updated_ts) VALUES (?, ?, ?, ?, ?, ?)",
                    (bot, other, affinity, cur_role, interactions, now),
                )
            else:
                affinity = max(-100, min(100, int(row["affinity"]) + int(delta)))
                cur_role = role or row["role"]
                if cur_role == "acquaintance" and affinity >= 25:
                    cur_role = "friend"
                elif affinity <= -25:
                    cur_role = "rival"
                interactions = int(row["interactions"]) + 1
                conn.execute(
                    "UPDATE relationships SET affinity = ?, role = ?, interactions = ?, updated_ts = ? WHERE bot = ? AND other = ?",
                    (affinity, cur_role, interactions, now, bot, other),
                )
        return {"affinity": affinity, "role": cur_role, "interactions": interactions}

    def set_goal(self, bot: str, goal: str, target: str = "", status: str = "open", ts: int | None = None) -> None:
        now = int(time.time() if ts is None else ts)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO goals (bot, goal, target, status, opened_ts, updated_ts)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(bot, goal) DO UPDATE SET target=excluded.target, status=excluded.status, updated_ts=excluded.updated_ts
                """,
                (bot, goal, target, status, now, now),
            )

    def open_goals(self, bot: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT goal, target, opened_ts FROM goals WHERE bot = ? AND status = 'open' ORDER BY opened_ts DESC",
                (bot,),
            ).fetchall()
        return [dict(r) for r in rows]

    def history_for(self, bot: str, other: str = "", limit: int = 5) -> dict:
        with self._connect() as conn:
            rel = None
            if other:
                r = conn.execute(
                    "SELECT affinity, role, interactions FROM relationships WHERE bot = ? AND other = ?",
                    (bot, other),
                ).fetchone()
                rel = dict(r) if r else None
                shared = [
                    dict(x) for x in conn.execute(
                        "SELECT ts, zone, event_type, detail FROM events WHERE bot = ? AND other = ? ORDER BY ts DESC LIMIT ?",
                        (bot, other, limit),
                    ).fetchall()
                ]
            else:
                shared = []
            life = [
                dict(x) for x in conn.execute(
                    "SELECT ts, other, zone, event_type, detail FROM events WHERE bot = ? ORDER BY ts DESC LIMIT ?",
                    (bot, limit),
                ).fetchall()
            ]
        return {"relationship": rel, "shared": shared, "life": life}

    def match_tool_request(self, bot: str, other: str, text: str, info: dict | None = None) -> dict | None:
        """Check whether `text` asks the bot to perform a gated NPC tool (PL-heal, Raise, Tele, Follow, Craft, Trade).
        Returns {"id", "accepted", "lua_action", "arg", "prompt_hint", "relationship"} or None."""
        raw = str(text or "").strip()
        if not raw:
            return None
        info = info or {}
        job = str(info.get("job") or info.get("mjob") or "").upper().split("/")[0].strip()
        try:
            lvl = int(info.get("lvl") or info.get("level") or 1)
        except (TypeError, ValueError):
            lvl = 1
        zone = str(info.get("zone") or "")
        arch = self.get_or_create_archetype(bot) or {}
        arch_id = arch.get("id", "")
        hist = self.history_for(bot, other, limit=1)
        rel = hist["relationship"] or {"affinity": 0, "role": "stranger", "interactions": 0}
        affinity = int(rel.get("affinity", 0))

        for tool in NPC_TOOLS:
            m = tool["pattern"].search(raw)
            if not m:
                continue
            arg = (m.group(1) if m.lastindex and m.group(1) else m.group(0)).strip()
            if tool["id"] == "teleport_taxi":
                low_m = m.group(0).lower()
                if "warp" in low_m:
                    arg = "Warp II"
                    req_job, req_lvl = {"BLM"}, 40
                else:
                    crag = (m.group(1) or "dem").lower()
                    arg = "Teleport-" + crag.capitalize()
                    req_job, req_lvl = {"WHM"}, TELEPORT_SPELLS.get(crag, 36)
            else:
                req_job, req_lvl = tool["jobs"], tool["min_lvl"]

            if req_job is not None and (job not in req_job or lvl < req_lvl):
                return {
                    "id": tool["id"],
                    "accepted": False,
                    "lua_action": "",
                    "arg": arg,
                    "prompt_hint": tool["wrong_job_hint"].format(other=other, job=job or "?", lvl=lvl, arg=arg),
                    "relationship": rel,
                }
            if affinity < tool["min_affinity"] and arch_id not in tool["free_archetypes"]:
                return {
                    "id": tool["id"],
                    "accepted": False,
                    "lua_action": "",
                    "arg": arg,
                    "prompt_hint": tool["low_affinity_hint"].format(other=other, affinity=affinity, arg=arg),
                    "relationship": rel,
                }
            detail = tool["memory"].format(other=other, arg=arg)
            self.record_event(bot, tool["id"], detail, other=other, zone=zone, sentiment=tool["affinity_delta"])
            new_rel = self.update_relationship(bot, other, delta=tool["affinity_delta"])
            hint = tool["accept_hint"].format(other=other, arg=arg)
            if tool["id"] == "craft_commission" and wiki_rag is not None:
                db = wiki_rag.open_db(kit=_kit)
                rec = db.recipe_for(arg) if db is not None else None
                if rec and (rec.get("crystal") or rec.get("ingredients")):
                    hint += f" Real 75-era recipe for {rec['name']}: crystal={rec.get('crystal', '?')}, ingredients={rec.get('ingredients', '?')}."
            return {
                "id": tool["id"],
                "accepted": True,
                "lua_action": tool["lua_action"],
                "arg": arg,
                "detail": detail,
                "prompt_hint": hint,
                "relationship": new_rel,
            }
        return None

    def match_interaction(self, bot: str, other: str, text: str, info: dict | None = None) -> dict | None:
        """Check whether `text` from `other` fulfills a bot's goal or triggers a real FFXI interaction."""
        raw = str(text or "").strip()
        if not raw:
            return None
        info = info or {}
        zone = str(info.get("zone") or "")
        for rule in INTERACTIONS:
            m = rule["pattern"].search(raw)
            if not m:
                continue
            arg = m.group(1).strip() if m.lastindex else ""
            detail = rule["memory"].format(other=other, arg=arg)
            self.record_event(bot, rule["id"], detail, other=other, zone=zone, sentiment=rule["affinity"])
            rel = self.update_relationship(bot, other, delta=rule["affinity"], role=rule["role"])
            self.set_goal(bot, rule["goal"], target=arg, status="done")
            return {
                "id": rule["id"],
                "lua_action": rule["lua_action"],
                "arg": arg,
                "detail": detail,
                "prompt_hint": rule["prompt_hint"].format(other=other, arg=arg),
                "relationship": rel,
            }
        return None

    def get_or_create_archetype(self, bot: str) -> dict | None:
        if kb is None:
            return None
        with self._connect() as conn:
            row = conn.execute("SELECT archetype_id FROM bot_profiles WHERE bot = ?", (bot,)).fetchone()
            if row is not None:
                aid = row["archetype_id"]
                for a in kb.PLAYER_ARCHETYPES:
                    if a["id"] == aid:
                        return a
            chosen = kb.archetype_for_bot(bot)
            conn.execute(
                "INSERT OR REPLACE INTO bot_profiles (bot, archetype_id, created_ts) VALUES (?, ?, ?)",
                (bot, chosen["id"], int(time.time())),
            )
            return chosen

    def sync_progression_goals(self, bot: str, info: dict | None = None) -> tuple[dict | None, dict | None]:
        """Ensure the bot has its authentic 75-era milestone goal and camp for its current level."""
        if kb is None or not info:
            return None, None
        try:
            level = int(info.get("lvl") or info.get("level") or 1)
        except (TypeError, ValueError):
            level = 1
        nation = str(info.get("nation") or "")
        camp = kb.recommended_camp(level, nation)
        ms = kb.active_milestone(level)
        if ms is not None:
            with self._connect() as conn:
                existing = conn.execute(
                    "SELECT status FROM goals WHERE bot = ? AND goal = ?",
                    (bot, ms["id"]),
                ).fetchone()
            if existing is None:
                self.set_goal(bot, ms["id"], target=ms["title"], status="open")
        return camp, ms

    def prompt_block(self, bot: str, other: str, triggered: dict | None = None,
                     info: dict | None = None, question_text: str = "") -> str:
        """Build a concise chronicle block for the bot's LLM system prompt."""
        hist = self.history_for(bot, other, limit=4)
        parts = []
        arch = self.get_or_create_archetype(bot)
        if arch:
            parts.append(f"Your persistent player archetype: {arch['label']} ({arch['voice']}; {arch['habits']}).")
        camp, ms = self.sync_progression_goals(bot, info)
        if camp:
            parts.append(f"Level-appropriate 75-era camp for you: {camp['zone']} ({camp['mobs']}). {camp['tips']}")
        if ms:
            open_ids = {g["goal"] for g in self.open_goals(bot)}
            if ms["id"] in open_ids:
                parts.append(f"Current personal milestone goal: {ms['title']} ({ms['quest']}) - {ms['summary']}")
        if kb is not None and question_text:
            qa = kb.lookup_question(question_text, nation=str((info or {}).get("nation") or ""))
            if qa:
                parts.append(f"FFXI 75-era quest/camp facts you know for {other}'s question (answer naturally in your own voice): {qa}")
        if wiki_rag is not None:
            zone = str((info or {}).get("zone") or "")
            zh = wiki_rag.zone_prompt_hooks(zone, kit=_kit)
            if zh:
                parts.append(zh.strip())
            if question_text:
                hit = wiki_rag.lookup_context(question_text, kit=_kit, max_chars=900)
                if hit:
                    parts.append(f"Offline FFXI wiki notes for {other}'s question ({hit[0]}): {hit[1]}")
        rel = hist["relationship"]
        if rel:
            parts.append(f"Your history with {other}: {rel['role']} (affinity {rel['affinity']}, {rel['interactions']} exchanges).")
        if hist["shared"]:
            items = "; ".join(e["detail"] for e in hist["shared"][:3])
            parts.append(f"Shared memories with {other}: {items}.")
        if hist["life"] and not hist["shared"]:
            items = "; ".join(e["detail"] for e in hist["life"][:3])
            parts.append(f"Notable life events: {items}.")
        if triggered and triggered.get("prompt_hint"):
            parts.append(triggered["prompt_hint"])
        return ("\n".join(parts) + "\n") if parts else ""


def emit_lua_action(server_dir: str | None, bot: str, action: str, arg: str = "", by_player: str = "") -> bool:
    """Append a structured ACTION line to <server>/modules/custom/lua/bots_actions_out.txt."""
    if not server_dir:
        return False
    lua_dir = os.path.join(server_dir, "modules", "custom", "lua")
    if not os.path.isdir(lua_dir):
        return False
    path = os.path.join(lua_dir, "bots_actions_out.txt")
    clean = lambda s: re.sub(r"[\t\r\n]+", " ", str(s or "")).strip()
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"ACTION\t{clean(bot)}\t{clean(action)}\t{clean(arg)}\t{clean(by_player)}\n")
        return True
    except OSError:
        return False


_DEFAULT_CHRONICLE: WorldChronicle | None = None


def default_chronicle() -> WorldChronicle:
    global _DEFAULT_CHRONICLE
    if _DEFAULT_CHRONICLE is None:
        _DEFAULT_CHRONICLE = WorldChronicle(DEFAULT_DB)
    return _DEFAULT_CHRONICLE


def process_player_message(bot: str, other: str, text: str, info: dict | None = None,
                           server_dir: str | None = None, chronicle: WorldChronicle | None = None) -> tuple[str, dict | None]:
    """Process one player message: check gated NPC tools first, then behavioral interactions, emit Lua action if accepted."""
    ch = chronicle or default_chronicle()
    triggered = ch.match_tool_request(bot, other, text, info=info)
    if triggered is not None:
        if triggered.get("accepted") and triggered.get("lua_action"):
            emit_lua_action(server_dir, bot, triggered["lua_action"], triggered["arg"], by_player=other)
        return ch.prompt_block(bot, other, triggered=triggered, info=info, question_text=text), triggered
    triggered = ch.match_interaction(bot, other, text, info=info)
    if triggered is not None:
        emit_lua_action(server_dir, bot, triggered["lua_action"], triggered["arg"], by_player=other)
    else:
        ch.update_relationship(bot, other, delta=1)
    return ch.prompt_block(bot, other, triggered=triggered, info=info, question_text=text), triggered
