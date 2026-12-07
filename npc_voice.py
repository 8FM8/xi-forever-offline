"""Audience-scoped local TTS (Qwen3-TTS) + Co-op Tailcat Voice Relay for XI: Forever Offline.

Uses an OpenAI-compatible TTS server (e.g. G:\\Qwen3-TTS-Openai-Fastapi on http://127.0.0.1:8880)
to voice ONLY direct NPC replies (party chat with squad mates and direct /tells with bots — never
random ambient town chatter).

Co-op privacy & scoping:
  - Every generated WAV clip is tagged with its exact `audience` (character names who should hear it).
  - The host plays clips addressed to the local player via stdlib `winsound`.
  - A tiny HTTP relay (default port 54101, tunneled over Tailcat) serves `GET /voice/next?player=<name>&after=<seq>`
    returning ONLY clips where `<name>` is in `audience` (204 No Content otherwise).

Standard library only. Silently no-ops if TTS is disabled or the TTS server is not running.
"""
from __future__ import annotations

import ctypes
import hashlib
import http.server
import io
import json
import os
import queue
import re
import struct
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import wave

DEFAULT_TTS_URL = "http://127.0.0.1:8880"
VOICE_RELAY_PORT = 54101
PROXIMITY_MAX_YALMS = 25.0
FEMALE_VOICES = ("Vivian", "Sophia", "Isabella", "Lily")
MALE_VOICES = ("Ryan", "Evan")
ALL_VOICES = FEMALE_VOICES + MALE_VOICES
_PLAY_COUNTER = 0
_PLAY_LOCK = threading.Lock()

# Authentic FFXI race vocal traits (base timbre, pitch/cadence, base speed).
RACE_VOICE_TRAITS = {
    "hume m": ("natural, balanced male voice", 1.00),
    "hume f": ("natural, clear female voice", 1.00),
    "elvaan m": ("poised, resonant, slightly formal baritone male voice", 0.97),
    "elvaan f": ("poised, refined, articulate alto female voice", 0.98),
    "tarutaru m": ("bright, high-pitched, nimble young male voice", 1.07),
    "tarutaru f": ("bright, high-pitched, lively young female voice", 1.08),
    "mithra": ("warm, agile, slightly raspy playful female voice", 1.03),
    "galka": ("deep, booming, gravelly bass male voice", 0.93),
}

# FFXI face indices (0-15 -> Faces 1A..8B): pair index 0..7 captures canonical age & demeanor.
FACE_TIMBRE = {
    0: "youthful and earnest",
    1: "friendly and bright",
    2: "weathered and bold",
    3: "mature, slightly gruff veteran",
    4: "cheerful and expressive",
    5: "composed and worldly",
    6: "cool, calm, slightly aloof",
    7: "seasoned, sharp-witted elder",
}

SIZE_TIMBRE = {
    0: ("lighter, higher-pitched", 0.03),
    1: ("mid-range", 0.00),
    2: ("deeper, fuller chest resonance", -0.03),
}

CIPHER_VOICES = {
    "shantotto": ("Isabella", "sharp, theatrical, haughty high-pitched Tarutaru archmage female voice with crisp mischievous cadence", 1.06),
    "zeid": ("Ryan", "deep, brooding, intense dark knight male voice with slow deliberate cadence", 0.93),
    "ayame": ("Sophia", "disciplined, confident, clear samurai female voice", 1.00),
    "lion": ("Vivian", "energetic, daring, warm rogue female voice", 1.04),
    "trion": ("Evan", "noble, commanding, heroic Elvaan prince male voice", 0.97),
    "kupipi": ("Lily", "sweet, chirpy, enthusiastic high-pitched Tarutaru healer female voice", 1.08),
    "prishe": ("Vivian", "fiery, brash, loud tomboyish Elvaan fighter female voice", 1.06),
    "ulmia": ("Sophia", "gentle, melodic, soft-spoken Elvaan bard female voice", 0.97),
    "tenzen": ("Ryan", "honorable, steady, measured Far Eastern samurai male voice", 0.96),
    "maat": ("Ryan", "raspy, booming, jovial elderly martial arts master male voice", 0.94),
    "nanaa mihgo": ("Vivian", "sly, purring, playful Mithra thief female voice", 1.05),
    "cid": ("Ryan", "warm, hearty, gruff veteran engineer male voice with lively enthusiasm", 0.96),
    "aldo": ("Evan", "smooth, shrewd, calm leader male voice with quiet confidence", 0.98),
    "curilla": ("Sophia", "dignified, resolute, noble female knight commander voice", 0.98),
    "excenmille": ("Evan", "earnest, proud, young Elvaan knight male voice", 1.01),
    "volker": ("Ryan", "strong, dutiful, steady Bastokan captain male voice", 0.97),
    "cornelia": ("Lily", "gentle, compassionate, clear young female voice", 1.00),
    "wolfgang": ("Ryan", "stern, authoritative, clipped Jeuno guard captain male voice", 0.98),
    "naja salaheem": ("Isabella", "bossy, sharp, dramatic, greedy Mithra mercenary boss female voice", 1.05),
    "aphmau": ("Lily", "kind, regal, soft-spoken young empress female voice", 0.99),
    "gilgamesh": ("Ryan", "boisterous, gravelly, fearless pirate lord male voice", 0.95),
    "ajido-marujido": ("Evan", "intense, brilliant, impatient Tarutaru scholar male voice", 1.06),
    "star sibyl": ("Sophia", "serene, ethereal, mystical oracle female voice", 0.94),
    "brutus": ("Ryan", "kind, gentle, weathered older chocobo keeper male voice", 0.95),
    "isacio": ("Ryan", "gruff, seasoned older Selbina veteran male voice", 0.96),
    "vera": ("Isabella", "firm, knowledgeable, warm Mhaura mentor female voice", 0.99),
    "guddal": ("Evan", "brisk, pragmatic Jeuno airship dock official male voice", 1.01),
}

# Pattern-based role/species voice inference for all ~15,000 Vana'diel game NPCs.
NPC_ROLE_VOICES = [
    (re.compile(r"\bmoogle\b", re.I), ("Lily", "cute, bright, chirpy cheerful Moogle voice with bouncy cadence", 1.09)),
    (re.compile(r"\b(goblin|moblin|fablinix|bluffnix|twinkbrix)\b|nix$|brix$", re.I),
     ("Evan", "raspy, cackling, mischievous Goblin voice with quirky hurried cadence", 1.07)),
    (re.compile(r"\b(gate guard|guard|watch|sentinel|i\.m\.|t\.k\.|w\.w\.)\b", re.I),
     ("Ryan", "crisp, disciplined, formal nation guard voice", 0.99)),
    (re.compile(r"\b(guild|master|smith|alchemist|weaver|carpenter|chef)\b", re.I),
     ("Ryan", "experienced, proud artisan guildmaster voice", 0.97)),
    (re.compile(r"\b(merchant|vendor|shop|auction|banker|clerk|curio)\b", re.I),
     ("Sophia", "welcoming, polite, lively Vana'diel shopkeeper voice", 1.02)),
]

ARCHETYPE_VOICE_HINTS = {
    "dunes_survivor": "dry, slightly gravelly, battle-hardened tone",
    "eager_newbie": "enthusiastic, bright, curious tone",
    "minmax_parser": "crisp, matter-of-fact, brisk tone",
    "chill_crafter": "relaxed, warm, unhurried tone",
    "lore_explorer": "expressive, thoughtful storytelling tone",
    "late_night_grinder": "casual, slightly sleepy, laid-back tone",
    "dramatic_rp": "theatrical, playful, animated tone",
    "helpful_mentor": "kind, reassuring, steady tone",
    "unlucky_cursed": "amused, self-deprecating, lively tone",
    "quiet_reliable": "calm, understated, steady tone",
}


def build_voice_profile(
    speaker: str,
    race: str = "",
    face: int | None = None,
    size: int | None = None,
    job: str = "",
    level: int | None = None,
    archetype: str = "",
    mood: str = "",
    cipher: str = "",
) -> dict:
    """Design a tailored Qwen3-TTS voice profile (`voice`, `instruct`, `speed`) from an FFXI NPC's look & personality."""
    cipher_key = str(cipher or speaker or "").strip().lower()
    if cipher_key in CIPHER_VOICES:
        v, inst, spd = CIPHER_VOICES[cipher_key]
        if mood:
            inst = f"{inst}; currently feeling {mood}"
        return {"voice": v, "instruct": inst, "speed": spd}

    if not race:
        for pat, (rv, rinst, rspd) in NPC_ROLE_VOICES:
            if pat.search(str(speaker or "")):
                return {"voice": rv, "instruct": rinst, "speed": rspd}

    voice = pick_voice(speaker, race=race)
    race_key = str(race or "").strip().lower()
    base_desc, speed = RACE_VOICE_TRAITS.get(race_key, ("natural conversational voice", 1.0))

    parts = [base_desc]
    if face is not None:
        try:
            pair_idx = (int(face) // 2) % 8
            parts.append(FACE_TIMBRE[pair_idx])
        except (TypeError, ValueError):
            pass
    if size is not None:
        try:
            s_desc, s_delta = SIZE_TIMBRE.get(int(size), ("", 0.0))
            if s_desc:
                parts.append(s_desc)
            speed += s_delta
        except (TypeError, ValueError):
            pass
    if level is not None:
        try:
            lvl = int(level)
            if lvl >= 55:
                parts.append("seasoned veteran confidence")
            elif lvl <= 12:
                parts.append("fresh young adventurer energy")
        except (TypeError, ValueError):
            pass
    arch_hint = ARCHETYPE_VOICE_HINTS.get(str(archetype or "").strip().lower())
    if arch_hint:
        parts.append(arch_hint)
    if mood:
        parts.append(f"current mood: {mood}")
    if job:
        j = str(job).upper().split("/")[0].strip()
        if j in ("WAR", "PLD", "DRK", "MNK", "SAM"):
            parts.append("grounded frontline delivery")
        elif j in ("WHM", "BRD", "SMN"):
            parts.append("gentle, clear delivery")
        elif j in ("THF", "RNG", "NIN", "COR"):
            parts.append("quick, nimble delivery")

    speed = round(max(0.85, min(1.18, speed)), 2)
    return {"voice": voice, "instruct": ", ".join(parts), "speed": speed}


def proximity_gain(distance_yalms: float, max_yalms: float = PROXIMITY_MAX_YALMS) -> float:
    """Convert distance (in FFXI yalms) to audio gain in [0.0, 1.0]. > max_yalms returns 0.0."""
    try:
        d = float(distance_yalms)
    except (TypeError, ValueError):
        return 0.0
    if d < 0:
        d = 0.0
    if d > max_yalms:
        return 0.0
    return round(max(0.15, 1.0 - (d / max_yalms)), 3)


def parse_nearby_gains(nearby_str: str, direct_player: str = "", max_yalms: float = PROXIMITY_MAX_YALMS) -> dict[str, float]:
    """Parse Lua's `Name:dist|Name2:dist` proximity list into {player_lower: gain}.
    `direct_player` always receives full 1.0 gain."""
    gains: dict[str, float] = {}
    if direct_player and direct_player != "?":
        gains[str(direct_player).strip().lower()] = 1.0
    for token in str(nearby_str or "").split("|"):
        token = token.strip()
        if ":" not in token:
            continue
        name, raw_dist = token.rsplit(":", 1)
        key = name.strip().lower()
        if not key:
            continue
        g = proximity_gain(raw_dist, max_yalms=max_yalms)
        if g > 0.0:
            gains[key] = max(gains.get(key, 0.0), g)
    return gains


def scale_wav_pcm(wav_bytes: bytes, gain: float) -> bytes:
    """Scale 16-bit PCM WAV samples by `gain` (0.0..1.0) using stdlib wave+struct."""
    gain = max(0.0, min(1.0, float(gain)))
    if not wav_bytes or gain >= 0.995:
        return wav_bytes
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as src:
            params = src.getparams()
            if params.sampwidth != 2:
                return wav_bytes
            frames = src.readframes(params.nframes)
        count = len(frames) // 2
        if count == 0:
            return wav_bytes
        samples = struct.unpack(f"<{count}h", frames)
        scaled = [max(-32768, min(32767, int(s * gain))) for s in samples]
        out_buf = io.BytesIO()
        with wave.open(out_buf, "wb") as dst:
            dst.setparams(params)
            dst.writeframes(struct.pack(f"<{count}h", *scaled))
        return out_buf.getvalue()
    except Exception:
        return wav_bytes


def pick_voice(speaker: str, race: str = "", gender: str = "") -> str:
    """Deterministically assign a Qwen3-TTS voice to an NPC based on name + race/gender."""
    hint = f"{race} {gender}".lower()
    if any(k in hint for k in ("female", "mithra", "hume f", "elvaan f", "tarutaru f", "she/her")):
        pool = FEMALE_VOICES
    elif any(k in hint for k in ("male", "galka", "hume m", "elvaan m", "tarutaru m", "he/him")):
        pool = MALE_VOICES
    else:
        pool = ALL_VOICES
    digest = hashlib.sha256(str(speaker or "npc").lower().encode("utf-8")).digest()
    return pool[int.from_bytes(digest[:4], "big") % len(pool)]


def load_tts_config(kit: str | None = None) -> dict:
    """Read `tts` section from <kit>/squad-chat/config.json merged with defaults."""
    cfg = {
        "enabled": False,
        "url": DEFAULT_TTS_URL,
        "model": "qwen3-tts",
        "relay_port": VOICE_RELAY_PORT,
        "timeout": 15.0,
        "local_player": "",
    }
    if kit:
        try:
            with open(os.path.join(kit, "squad-chat", "config.json"), encoding="utf-8-sig") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict) and isinstance(raw.get("tts"), dict):
                cfg.update({k: v for k, v in raw["tts"].items() if k in cfg})
        except (OSError, ValueError):
            pass
    env_url = os.environ.get("XIFO_TTS_URL", "").strip()
    if env_url:
        cfg["url"] = env_url
    if os.environ.get("XIFO_TTS_ENABLED", "").strip().lower() in ("1", "true", "on", "yes"):
        cfg["enabled"] = True
    return cfg


def cache_key(speaker: str, text: str, voice: str, instruct: str = "", speed: float = 1.0) -> str:
    raw = f"{speaker.strip().lower()}|{voice}|{instruct}|{speed:.2f}|{text.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def synthesize_wav(text: str, voice: str, url: str = DEFAULT_TTS_URL,
                   model: str = "qwen3-tts", timeout: float = 15.0,
                   instruct: str | None = None, speed: float = 1.0,
                   cache_dir: str | None = None, speaker: str = "") -> bytes | None:
    """Call POST <url>/v1/audio/speech (with optional Qwen3-TTS `instruct`, `speed`, and disk cache)."""
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return None
    cache_path = None
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        cache_path = os.path.join(cache_dir, cache_key(speaker or voice, clean, voice, instruct or "", float(speed or 1.0)) + ".wav")
        if os.path.isfile(cache_path):
            try:
                with open(cache_path, "rb") as fh:
                    cached = fh.read()
                if cached:
                    return cached
            except OSError:
                pass
    endpoint = url.rstrip("/") + "/v1/audio/speech"
    payload = {
        "model": model,
        "input": clean[:240],
        "voice": voice,
        "response_format": "wav",
        "speed": round(max(0.25, min(4.0, float(speed or 1.0))), 2),
    }
    if instruct:
        payload["instruct"] = str(instruct)[:320]
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
            data = resp.read()
        if data and cache_path:
            try:
                with open(cache_path + ".part", "wb") as fh:
                    fh.write(data)
                os.replace(cache_path + ".part", cache_path)
            except OSError:
                pass
        return data if data else None
    except Exception:
        return None


def play_wav_bytes(wav_bytes: bytes, gain: float = 1.0, allow_overlap: bool = True) -> bool:
    """Play WAV bytes on Windows with proximity gain. Uses winmm MCI when `allow_overlap=True` so multiple
    NPCs can speak simultaneously, falling back cleanly to winsound."""
    if not wav_bytes or os.name != "nt":
        return False
    attenuated = scale_wav_pcm(wav_bytes, gain)
    if allow_overlap:
        try:
            return _play_wav_mci_async(attenuated)
        except Exception:
            pass
    try:
        import winsound
        winsound.PlaySound(attenuated, winsound.SND_MEMORY)
        return True
    except Exception:
        return False


def _play_wav_mci_async(wav_bytes: bytes) -> bool:
    """Play a WAV clip in a background thread via Windows winmm.dll MCI so overlapping voices mix natively."""
    global _PLAY_COUNTER
    with _PLAY_LOCK:
        _PLAY_COUNTER += 1
        alias = f"xifo_v{_PLAY_COUNTER}"
    fd, tmp_path = tempfile.mkstemp(prefix=f"{alias}_", suffix=".wav")
    with os.fdopen(fd, "wb") as fh:
        fh.write(wav_bytes)

    def _run():
        mci = ctypes.windll.winmm.mciSendStringW
        try:
            mci(f'open "{tmp_path}" type waveaudio alias {alias}', None, 0, None)
            mci(f"play {alias} wait", None, 0, None)
            mci(f"close {alias}", None, 0, None)
        except Exception:
            pass
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    threading.Thread(target=_run, daemon=True).start()
    return True


class VoiceRelay:
    """Tiny HTTP relay serving proximity-attenuated WAV clips to co-op visitors over Tailcat."""

    def __init__(self, port: int = VOICE_RELAY_PORT, max_clips: int = 32, on_speak=None):
        self.port = int(port)
        self.max_clips = max_clips
        self.on_speak = on_speak
        self._lock = threading.Lock()
        self._seq = 0
        self._clips: list[dict] = []
        self._httpd = None
        self._thread = None

    def publish(self, speaker: str, text: str, wav: bytes, audience: dict[str, float] | list[str] | set[str]) -> int:
        if isinstance(audience, dict):
            gains = {
                str(k).strip().lower(): max(0.0, min(1.0, float(v)))
                for k, v in audience.items()
                if str(k).strip() and float(v) > 0.0
            }
        else:
            gains = {str(a).strip().lower(): 1.0 for a in (audience or []) if str(a).strip()}
        if not gains or not wav:
            return 0
        with self._lock:
            self._seq += 1
            seq = self._seq
            self._clips.append({
                "seq": seq,
                "ts": time.time(),
                "speaker": str(speaker),
                "text": str(text)[:180],
                "audience": gains,
                "wav": wav,
            })
            if len(self._clips) > self.max_clips:
                self._clips = self._clips[-self.max_clips:]
            return seq

    def next_for(self, player: str, after: int = 0) -> dict | None:
        target = str(player or "").strip().lower()
        if not target:
            return None
        cutoff = time.time() - 45.0  # ignore stale clips older than 45s
        with self._lock:
            for clip in self._clips:
                if clip["seq"] > after and clip["ts"] >= cutoff and target in clip["audience"]:
                    out = dict(clip)
                    out["gain"] = clip["audience"][target]
                    return out
        return None

    def start(self, host: str = "127.0.0.1") -> int:
        if self._httpd is not None:
            return self.port
        relay = self

        class Handler(http.server.BaseHTTPRequestHandler):
            log_message = lambda *_a, **_k: None

            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != "/voice/next":
                    self.send_response(404)
                    self.end_headers()
                    return
                qs = urllib.parse.parse_qs(parsed.query)
                player = (qs.get("player") or [""])[0]
                try:
                    after = int((qs.get("after") or ["0"])[0])
                except ValueError:
                    after = 0
                clip = relay.next_for(player, after=after)
                if clip is None:
                    self.send_response(204)
                    self.end_headers()
                    return
                gain = float(clip.get("gain", 1.0))
                wav = scale_wav_pcm(clip["wav"], gain)
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(wav)))
                self.send_header("X-Voice-Seq", str(clip["seq"]))
                self.send_header("X-Voice-Speaker", clip["speaker"])
                self.send_header("X-Voice-Gain", f"{gain:.3f}")
                self.end_headers()
                self.wfile.write(wav)

            def do_POST(self):
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != "/voice/speak" or relay.on_speak is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0") or 0)
                    raw = self.rfile.read(min(length, 16384)).decode("utf-8", "replace")
                    data = json.loads(raw) if raw.strip() else {}
                except Exception:
                    self.send_response(400)
                    self.end_headers()
                    return
                if not isinstance(data, dict) or not str(data.get("text") or "").strip():
                    self.send_response(400)
                    self.end_headers()
                    return
                relay.on_speak(data)
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()

        self._httpd = http.server.ThreadingHTTPServer((host, self.port), Handler)
        self._httpd.daemon_threads = True
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.port

    def stop(self) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
        self._httpd = None
        self._thread = None


class VoiceEngine:
    """Async TTS queue: synthesizes via Qwen3-TTS, publishes to co-op relay, and plays locally if addressed."""

    def __init__(self, kit: str | None = None, play_fn=None, synth_fn=None):
        self.kit = kit
        self.play_fn = play_fn or play_wav_bytes
        self.synth_fn = synth_fn or synthesize_wav
        self._q: queue.Queue = queue.Queue(maxsize=4)
        self._relay: VoiceRelay | None = None
        self._worker = threading.Thread(target=self._loop, daemon=True)
        self._worker.start()

    def ensure_relay(self, port: int = VOICE_RELAY_PORT) -> VoiceRelay | None:
        if self._relay is not None:
            return self._relay
        try:
            r = VoiceRelay(port=port, on_speak=self.handle_game_npc_request)
            r.start("127.0.0.1")
            self._relay = r
        except OSError:
            self._relay = None
        return self._relay

    def handle_game_npc_request(self, data: dict) -> bool:
        """Accept a game NPC / quest-giver / cutscene speech request from the Ashita npcvoice addon."""
        speaker = str(data.get("speaker") or "NPC").strip()
        text = str(data.get("text") or "").strip()
        player = str(data.get("player") or "").strip()
        nearby = str(data.get("nearby") or "").strip()
        aud = parse_nearby_gains(nearby, direct_player=player) if (nearby or player) else {"local": 1.0}
        local_play = data.get("local_play", True) is not False
        return self.speak(
            speaker, text, audience=aud,
            race=str(data.get("race") or ""),
            face=data.get("face"),
            size=data.get("size"),
            job=str(data.get("job") or ""),
            level=data.get("level"),
            cipher=speaker,
            local_play=local_play,
            use_cache=True,
        )

    def speak(self, speaker: str, text: str, audience: dict[str, float] | list[str] | set[str],
              race: str = "", gender: str = "", local_play: bool = True,
              face: int | None = None, size: int | None = None, job: str = "",
              level: int | None = None, archetype: str = "", mood: str = "", cipher: str = "",
              use_cache: bool = False) -> bool:
        cfg = load_tts_config(self.kit)
        if not cfg.get("enabled"):
            return False
        if isinstance(audience, dict):
            aud_map = {str(k).strip().lower(): float(v) for k, v in audience.items() if str(k).strip() and float(v) > 0}
        else:
            aud_map = {str(a).strip().lower(): 1.0 for a in (audience or ()) if str(a).strip()}
        profile = build_voice_profile(
            speaker, race=race, face=face, size=size, job=job,
            level=level, archetype=archetype, mood=mood, cipher=cipher,
        )
        item = {
            "speaker": speaker,
            "text": text,
            "audience": aud_map,
            "voice": profile["voice"],
            "instruct": profile["instruct"],
            "speed": profile["speed"],
            "cfg": cfg,
            "local_play": local_play,
            "use_cache": use_cache,
        }
        try:
            self._q.put_nowait(item)
            return True
        except queue.Full:
            return False  # drop cleanly when combat chat is busy

    def _loop(self) -> None:
        while True:
            item = self._q.get()
            try:
                cfg = item["cfg"]
                cdir = os.path.join(self.kit, "voice_cache") if (item.get("use_cache") and self.kit) else None
                kwargs = dict(
                    url=cfg["url"], model=cfg["model"], timeout=cfg["timeout"],
                    instruct=item.get("instruct"), speed=item.get("speed", 1.0),
                )
                if cdir is not None:
                    kwargs["cache_dir"] = cdir
                    kwargs["speaker"] = item["speaker"]
                wav = self.synth_fn(item["text"], item["voice"], **kwargs)
                if not wav:
                    continue
                aud_map = item["audience"]
                if aud_map:
                    relay = self.ensure_relay(int(cfg.get("relay_port") or VOICE_RELAY_PORT))
                    if relay is not None:
                        relay.publish(item["speaker"], item["text"], wav, aud_map)
                local_name = str(cfg.get("local_player") or "").strip().lower()
                if item["local_play"]:
                    gain = aud_map.get(local_name, 1.0 if not local_name else 0.0)
                    if gain > 0.0:
                        self.play_fn(scale_wav_pcm(wav, gain))
            except Exception:
                pass


class VoiceReceiver:
    """Visitor-side background poller: plays ONLY clips addressed to `player_name` from the Tailcat relay."""

    def __init__(self, player_name: str, relay_url: str = f"http://127.0.0.1:{VOICE_RELAY_PORT}", play_fn=None):
        self.player_name = str(player_name or "").strip()
        self.relay_url = relay_url.rstrip("/")
        self.play_fn = play_fn or play_wav_bytes
        self._stop = threading.Event()
        self._seq = 0
        self._thread = None

    def start(self) -> None:
        if self._thread is not None or not self.player_name:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread = None

    def poll_once(self, timeout: float = 3.0) -> bool:
        qs = urllib.parse.urlencode({"player": self.player_name, "after": self._seq})
        url = f"{self.relay_url}/voice/next?{qs}"
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                if resp.status == 204:
                    return False
                seq_hdr = resp.headers.get("X-Voice-Seq")
                if seq_hdr and seq_hdr.isdigit():
                    self._seq = int(seq_hdr)
                wav = resp.read()
            if wav:
                self.play_fn(wav)
                return True
        except Exception:
            pass
        return False

    def _loop(self) -> None:
        while not self._stop.is_set():
            got = self.poll_once()
            if not got:
                self._stop.wait(0.6)


_ENGINES: dict[str, VoiceEngine] = {}


def engine_for(kit: str) -> VoiceEngine:
    key = os.path.abspath(kit)
    if key not in _ENGINES:
        eng = VoiceEngine(kit=key)
        cfg = load_tts_config(key)
        if cfg.get("enabled"):
            eng.ensure_relay(int(cfg.get("relay_port") or VOICE_RELAY_PORT))
        _ENGINES[key] = eng
    return _ENGINES[key]


if __name__ == "__main__":
    kit_dir = os.path.dirname(os.path.abspath(__file__))
    cfg = load_tts_config(kit_dir)
    eng = engine_for(kit_dir)
    relay = eng.ensure_relay(int(cfg.get("relay_port") or VOICE_RELAY_PORT))
    port = relay.port if relay else cfg.get("relay_port")
    print(f"[npc_voice] listening on http://127.0.0.1:{port} -> Qwen3-TTS at {cfg['url']} (Ctrl+C to stop)", flush=True)
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        if relay:
            relay.stop()
