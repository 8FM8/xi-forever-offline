"""Natural-language Squad Tactics & Expanded Gambit Presets harness for XI: Forever Offline.

Bridges party chat directives (from squad_chat.py) into structured tactical orders:
  - Writes live orders to <squad-chat>/tactics_out.txt as tab-separated lines:
      CMD <TAB> <target|ALL> <TAB> <action> <TAB> <value>
  - Persists active per-mate tactical state in <squad-chat>/tactics_state.json so both
    in-game Lua/Ashita consumers and the LLM prompt stay in sync.

Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import time

GAMBIT_PRESETS = {
    "skillchain_closer": {
        "label": "Skillchain Closer",
        "summary": "Hold TP >= 1000 until leader opens a WS, then close the skillchain.",
        "rules": [
            {"when": "party_ws_opened_within_5s", "do": "weapon_skill_closer"},
            {"when": "self_tp >= 2500", "do": "weapon_skill_opener"},
            {"when": "target_hp <= 15", "do": "weapon_skill_finisher"},
        ],
    },
    "mp_saver_healer": {
        "label": "MP-Conserve Healer",
        "summary": "Prioritize Cure III/IV on <=55% HP, skip overhealing, rest whenever safe.",
        "rules": [
            {"when": "ally_hp <= 40", "do": "cure_high"},
            {"when": "ally_hp <= 60", "do": "cure_efficient"},
            {"when": "ally_status_critical", "do": "erase_or_na"},
            {"when": "self_mp <= 35", "do": "conserve_mp_no_nukes"},
        ],
    },
    "burst_mage": {
        "label": "Magic Burst Mage",
        "summary": "Hold nukes for skillchain windows, match element, conserve MP outside bursts.",
        "rules": [
            {"when": "skillchain_window_open", "do": "magic_burst_matching_element"},
            {"when": "target_casting_dangerous", "do": "stun"},
            {"when": "self_mp <= 30", "do": "aspir_or_rest"},
        ],
    },
    "defensive_tank": {
        "label": "Defensive Tank",
        "summary": "Hold hate with Provoke/Flash, prioritize Sentinel/Rampart/Utsusemi, save TP for emergencies.",
        "rules": [
            {"when": "ally_has_aggro", "do": "provoke_or_flash"},
            {"when": "self_hp <= 55", "do": "defensive_cooldown"},
            {"when": "self_shadows == 0", "do": "utsusemi"},
        ],
    },
    "aggressive_dd": {
        "label": "Aggressive DD",
        "summary": "Burn TP at 1000, stack offensive buffs (Berserk/Last Resort/Hasso), maximize DPS.",
        "rules": [
            {"when": "engaged and self_hp >= 65", "do": "offensive_buffs"},
            {"when": "self_tp >= 1000", "do": "weapon_skill_best"},
        ],
    },
    "duo_support": {
        "label": "Duo Support",
        "summary": "Keep Haste/Refresh/Protect/Shell up on leader, enfeeble (Slow/Para/Dia), spot-cure.",
        "rules": [
            {"when": "leader_hp <= 65", "do": "cure_leader"},
            {"when": "leader_missing_haste", "do": "haste_leader"},
            {"when": "target_missing_slow", "do": "slow"},
            {"when": "target_missing_dia", "do": "dia"},
        ],
    },
}

_PATTERNS = [
    ("hold_tp", "on", re.compile(
        r"\b(hold\s+tp|save\s+tp|hold\s+ws|save\s+ws|don'?t\s+ws|wait\s+for\s+(?:my\s+)?(?:ws|skillchain|sc))\b", re.I)),
    ("hold_tp", "off", re.compile(
        r"\b(use\s+tp|burn\s+tp|free\s+ws|open\s+ws|spend\s+tp|go\s+ahead\s+and\s+ws)\b", re.I)),
    ("conserve_mp", "on", re.compile(
        r"\b(save\s+mp|conserve\s+mp|watch\s+(?:your\s+)?mp|easy\s+on\s+(?:the\s+)?mp)\b", re.I)),
    ("conserve_mp", "off", re.compile(
        r"\b(burn\s+mp|nuke\s+freely|don'?t\s+worry\s+about\s+mp)\b", re.I)),
    ("stance", "defensive", re.compile(
        r"\b(play\s+(?:it\s+)?safe|defensive\s*(?:stance|mode)?|focus\s+(?:on\s+)?healing|turtle\s+up|keep\s+us\s+alive)\b", re.I)),
    ("stance", "aggressive", re.compile(
        r"\b(go\s+all\s+out|burn\s+it(?:\s+down)?|full\s+dps|aggressive\s*(?:stance|mode)?|nuke\s+hard)\b", re.I)),
    ("stance", "balanced", re.compile(
        r"\b(balanced\s*(?:stance|mode)?|normal\s+stance|back\s+to\s+normal)\b", re.I)),
    ("two_hour", "now", re.compile(
        r"\b(pop\s+2\s*h(?:ou)?r|use\s+2\s*h(?:ou)?r|pop\s+two\s*hour|use\s+two\s*hour)\b", re.I)),
]


def _match_preset(text: str) -> str | None:
    low = text.lower().replace("-", "_").replace(" ", "_")
    for key, info in GAMBIT_PRESETS.items():
        if key in low or info["label"].lower() in text.lower():
            return key
    return None


def parse_directive(text: str, roster: list[str] | tuple[str, ...] = ()) -> dict | None:
    """Parse a player's party chat line for a tactical squad directive.
    Returns {"target": <mate|"ALL">, "action": str, "value": str, "summary": str} or None."""
    raw = str(text or "").strip()
    if not raw:
        return None
    low = raw.lower()
    target = "ALL"
    for name in roster:
        if name and re.search(rf"\b{re.escape(name.lower())}\b", low):
            target = name
            break

    preset = _match_preset(raw)
    if preset and re.search(r"\b(gambit|preset|switch|use|set|load|mode)\b", low):
        info = GAMBIT_PRESETS[preset]
        return {
            "target": target,
            "action": "gambit_preset",
            "value": preset,
            "summary": f"switched to {info['label']} ({info['summary']})",
        }

    for action, value, pattern in _PATTERNS:
        if pattern.search(raw):
            return {
                "target": target,
                "action": action,
                "value": value,
                "summary": f"{action}={value}",
            }
    return None


def state_path(base_dir: str) -> str:
    return os.path.join(base_dir, "tactics_state.json")


def out_path(base_dir: str) -> str:
    return os.path.join(base_dir, "tactics_out.txt")


def load_state(base_dir: str) -> dict:
    try:
        with open(state_path(base_dir), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def apply_directive(base_dir: str, directive: dict, speaker: str = "") -> dict:
    """Persist the directive in tactics_state.json and append a CMD line to tactics_out.txt."""
    os.makedirs(base_dir, exist_ok=True)
    state = load_state(base_dir)
    target = directive["target"]
    entry = state.setdefault(target, {})
    entry[directive["action"]] = directive["value"]
    entry["updated_at"] = int(time.time())
    if speaker:
        entry["by"] = speaker
    tmp = state_path(base_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2)
    os.replace(tmp, state_path(base_dir))

    line = f"CMD\t{target}\t{directive['action']}\t{directive['value']}\n"
    with open(out_path(base_dir), "a", encoding="utf-8") as handle:
        handle.write(line)
    return entry


def prompt_context(base_dir: str, mate_name: str) -> str:
    """Short sentence for the mate's system prompt reflecting active tactical orders, or ''."""
    state = load_state(base_dir)
    merged = {}
    for bucket in ("ALL", mate_name):
        for k, v in (state.get(bucket) or {}).items():
            if k not in ("updated_at", "by"):
                merged[k] = v
    if not merged:
        return ""
    bits = [f"{k}={v}" for k, v in sorted(merged.items())]
    return "Active tactical orders from the party leader: " + ", ".join(bits) + "."
