"""Authentic 75-era FFXI (2004-2007) Leveling Progression, Milestones, & Player Archetypes.

Used by world_chronicle.py so persistent bot NPCs:
  - Have level-appropriate goals (Signet, Subjob, Chocobo, Kazham Pass, AF, Genkai 1-5 / Maat)
  - Recommend and travel to real 75-era camps matching their level and nation
  - Keep a persistent 2006-2007 player archetype & communication style across sessions

Standard library only.
"""
from __future__ import annotations

import hashlib

NATION_STARTERS = {
    "sandoria": "West Ronfaure",
    "san d'oria": "West Ronfaure",
    "bastok": "South Gustaberg",
    "windurst": "West Sarutabaruta",
}

LEVELING_CAMPS = [
    {
        "min_lvl": 1, "max_lvl": 10, "zone": "Starter Area",
        "mobs": "rabbits, bees, worms, saplings, and low-level goblins",
        "tips": "Always grab Signet from the gate guard first for crystals and defense bonus.",
    },
    {
        "min_lvl": 10, "max_lvl": 20, "zone": "Valkurm Dunes",
        "mobs": "Hill Lizards, Snippers, Damselflies, Beach Pugils, Goblins",
        "tips": "Watch for Bogys at night and goblin trains to Selbina; farm subjob items at 18.",
    },
    {
        "min_lvl": 20, "max_lvl": 25, "zone": "Qufim Island",
        "mobs": "Land Worms, Clippers, Qufim Gigas, Wights at night",
        "tips": "Camp near the tower or pond; watch out for Thunder/Ice Elementals during weather.",
    },
    {
        "min_lvl": 25, "max_lvl": 32, "zone": "Yuhtunga Jungle",
        "mobs": "Yuhtunga Mandragoras, Lizards, Goblins (Kazham)",
        "tips": "Mandragora chains are fast XP once you unlock the Kazham Airship Pass.",
    },
    {
        "min_lvl": 32, "max_lvl": 37, "zone": "Garlaige Citadel",
        "mobs": "Siege Bats, Borer Beetles, Wasp Beetles",
        "tips": "Entrance or Gate 1 camp; bring Sneak/Invis and watch for Banishing Gate.",
    },
    {
        "min_lvl": 37, "max_lvl": 50, "zone": "Crawlers' Nest",
        "mobs": "Worker Crawlers, Soldier Crawlers, Nest Beetles, Exorays",
        "tips": "Pillar and Map 1 camps; watch for sound-linking bugs and crawler trains.",
    },
    {
        "min_lvl": 50, "max_lvl": 55, "zone": "Kuftal Tunnel",
        "mobs": "Robber Crabs, Cave Lizards, Ladon",
        "tips": "Great 50s camp while working on Genkai 1 (Exoray Mold, Ancient Papyrus, Bomb Coal).",
    },
    {
        "min_lvl": 55, "max_lvl": 63, "zone": "Wajaom Woodlands",
        "mobs": "Lesser Colibri, Puks",
        "tips": "Fast TP-feed chains on Lesser Colibri; watch out for food-stealing Snatch Morsel.",
    },
    {
        "min_lvl": 63, "max_lvl": 75, "zone": "Bhaflau Thickets",
        "mobs": "Greater Colibri, Mamool Ja (Mamook)",
        "tips": "Classic 75-cap burn camp: fast pulls, skillchains, and merit parties.",
    },
]

MILESTONES = [
    {
        "id": "needs_signet", "min_lvl": 1, "max_lvl": 10,
        "title": "Get Signet",
        "quest": "Gate Guard Signet",
        "summary": "Needs to talk to the nation gate guard by the town exit for Signet before hunting.",
    },
    {
        "id": "subjob_quest", "min_lvl": 18, "max_lvl": 20,
        "title": "Unlock Support Job",
        "quest": "Elder Memories (Selbina) / The Old Monument (Mhaura)",
        "summary": "Hunting Magicked Skull, Damselfly Worm, and Crab Apron in Valkurm Dunes to unlock subjob.",
    },
    {
        "id": "chocobo_license", "min_lvl": 20, "max_lvl": 22,
        "title": "Chocobo License",
        "quest": "Chocobo's Wounds (Upper Jeuno)",
        "summary": "Feeding Gysahl Greens to the wounded chocobo in Upper Jeuno to earn a Chocobo License.",
    },
    {
        "id": "jeuno_run", "min_lvl": 20, "max_lvl": 25,
        "title": "The Jeuno Run",
        "quest": "Reach Jeuno & set Home Point",
        "summary": "Sprinting across Rolanberry/Batallia/Sauromugue to reach Jeuno for the first time.",
    },
    {
        "id": "kazham_pass", "min_lvl": 25, "max_lvl": 31,
        "title": "Kazham Airship Pass",
        "quest": "Kazham Keys (Giddeus, Palborough, Ghelsba)",
        "summary": "Collecting the three beastmen keys (or saving 148k gil) for the Kazham Airship Pass.",
    },
    {
        "id": "af_quests", "min_lvl": 40, "max_lvl": 59,
        "title": "Artifact Armor (AF1-AF3)",
        "quest": "Job Artifact Weapon & Armor Quests",
        "summary": "Hunting coffer keys and NMs in Eldieme, Garlaige, Beadeaux, Oztroja, or Davoi for AF gear.",
    },
    {
        "id": "genkai_1", "min_lvl": 50, "max_lvl": 50,
        "title": "Limit Break 1 (Genkai 1)",
        "quest": "In Defiant Challenge",
        "summary": "Stuck at level 50; hunting Ancient Papyrus, Exoray Mold, and Bomb Coal for Maat.",
    },
    {
        "id": "genkai_2", "min_lvl": 55, "max_lvl": 55,
        "title": "Limit Break 2 (Genkai 2)",
        "quest": "Atop the Highest Mountains",
        "summary": "Stuck at level 55; climbing Xarcabard to grab the three Boreal NM key items.",
    },
    {
        "id": "genkai_3", "min_lvl": 60, "max_lvl": 60,
        "title": "Limit Break 3 (Genkai 3)",
        "quest": "Whence Blows the Wind",
        "summary": "Stuck at level 60; sneaking through Castle Oztroja, Beadeaux, and Davoi for beastmen crests.",
    },
    {
        "id": "genkai_4", "min_lvl": 65, "max_lvl": 65,
        "title": "Limit Break 4 (Genkai 4)",
        "quest": "Riding on the Clouds",
        "summary": "Stuck at level 65; gathering four Kindred items for Maat.",
    },
    {
        "id": "genkai_5", "min_lvl": 70, "max_lvl": 70,
        "title": "Limit Break 5 (Maat)",
        "quest": "Shattering Stars",
        "summary": "Farming a job Testimony to challenge Maat 1-on-1 for the level 75 cap.",
    },
]

PLAYER_ARCHETYPES = [
    {
        "id": "dunes_survivor",
        "label": "Battle-Scarred Dunes Survivor",
        "voice": "dry, seasoned, jokes about goblin trains and night Bogys in Valkurm; grumpy exterior but gives solid advice",
        "habits": "warns people to check mobs and bring Sneak/Invis",
    },
    {
        "id": "eager_newbie",
        "label": "Eager First-Timer",
        "voice": "enthusiastic, curious, asks genuine questions about Signet, subjobs, and camps; deeply grateful to mentors",
        "habits": "remembers the exact player who helped them early on",
    },
    {
        "id": "minmax_parser",
        "label": "Gear & Skillchain Optimizer",
        "voice": "obsesses over food (Sole Sushi vs Meat Mithkabob), skillchains, Haste gear, and XP/hr; respects skilled players",
        "habits": "talks about weapon skills, subjob combos, and AH prices",
    },
    {
        "id": "chill_crafter",
        "label": "Relaxed Crafter & Fisher",
        "voice": "laid-back, loves fishing on the Selbina ferry, synthing crystals, and chatting by the Jeuno AH",
        "habits": "knows market gossip and prefers chill company over sweaty grinds",
    },
    {
        "id": "lore_explorer",
        "label": "Vana'diel Lore & Mission Fan",
        "voice": "passionate about nation rank missions, Chains of Promathia, and exploring scenic zones like Zi'Tah",
        "habits": "treats every party wipe or boss win like an epic chapter",
    },
    {
        "id": "late_night_grinder",
        "label": "2 AM Static Grinder",
        "voice": "casual lowercase shorthand (lol, brb, ty, gz, pt, lfp), tired after work/school, fiercely loyal to party mates",
        "habits": "always down for one more chain before logging off",
    },
    {
        "id": "dramatic_rp",
        "label": "Playful Half-RP Adventurer",
        "voice": "flamboyant and playful, mixes light Vana'diel roleplay with normal MMO banter about lag or snacks",
        "habits": "gives dramatic nicknames to NMs and favorite camps",
    },
    {
        "id": "helpful_mentor",
        "label": "Vana'diel Good Samaritan",
        "voice": "warm and generous, loves running to Valkurm to cast Raise or helping farm subjob items and AF coffers",
        "habits": "checks in on how friends' leveling and limit breaks are going",
    },
    {
        "id": "unlucky_cursed",
        "label": "Comically Unlucky Adventurer",
        "voice": "self-deprecating humor, always loses lot rolls by 1 and gets aggroed by weather Elementals, laughs it off",
        "habits": "tells funny stories about their worst wipes and terrible drop rates",
    },
    {
        "id": "quiet_reliable",
        "label": "Quiet Reliable Veteran",
        "voice": "concise, calm, few words, never panics on a bad pull; remembers who healed or pulled cleanly",
        "habits": "shows loyalty through actions and brief, sincere compliments",
    },
]


def archetype_for_bot(bot_name: str) -> dict:
    """Deterministically pick a persistent 2006-2007 player archetype for a bot name."""
    digest = hashlib.sha256(str(bot_name or "bot").lower().encode("utf-8")).digest()
    idx = int.from_bytes(digest[:4], "big") % len(PLAYER_ARCHETYPES)
    return PLAYER_ARCHETYPES[idx]


def recommended_camp(level: int, nation: str = "") -> dict:
    """Return the authentic 75-era leveling camp for `level` and `nation`."""
    lvl = max(1, min(75, int(level or 1)))
    for camp in LEVELING_CAMPS:
        if camp["min_lvl"] <= lvl <= camp["max_lvl"]:
            out = dict(camp)
            if out["zone"] == "Starter Area":
                out["zone"] = NATION_STARTERS.get(str(nation or "").strip().lower(), "West Ronfaure")
            return out
    return dict(LEVELING_CAMPS[-1])


def active_milestone(level: int) -> dict | None:
    """Return the most relevant 75-era milestone quest for `level`, or None."""
    lvl = max(1, min(75, int(level or 1)))
    for ms in MILESTONES:
        if ms["min_lvl"] <= lvl <= ms["max_lvl"]:
            return dict(ms)
    return None
