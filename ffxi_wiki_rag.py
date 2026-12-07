"""Offline 75-Era FFXI Wiki RAG & Structured Entity Store for XI: Forever Offline.

Stores ingested MediaWiki pages (Phoenix Wiki, FFXIclopedia, BG-Wiki) in SQLite with:
  - FTS5 BM25 full-text search (instant ~2ms, exact FFXI proper-noun matching, 0 VRAM)
  - Optional 0-VRAM semantic search & reranking via local llama.cpp CPU servers (:8081 / :8082)
  - Structured entity tables (quests, NMs, crafting recipes, NPCs) for rich, grounded bot interactions
  - Automatic 75-era filtering (excludes post-ToAU Abyssea/Adoulin/WotG/iLvl 119/Trusts)

Default DB lookup order:
  1. XIFO_WIKI_DB env var
  2. <kit>/data/ffxi_wiki.db
  3. E:\\databanks\\ffxi-wiki\\ffxi_wiki.db

Standard library only (sqlite3, urllib, struct, math, re, json).
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import math
import os
import re
import sqlite3
import struct
import urllib.request

DEFAULT_EMBED_URL = "http://127.0.0.1:8081"
DEFAULT_RERANK_URL = "http://127.0.0.1:8082"

POST_ERA_RE = re.compile(
    r"\b(abyssea|seekers\s+of\s+adoulin|adoulin|wings\s+of\s+the\s+goddess|item\s+level\s*1\d\d|ilvl\s*1\d\d|"
    r"geomancer|rune\s+fencer|ambuscade|escha|reisenjima|omen|odyssey|sortie|unity\s+concord|"
    r"records\s+of\s+eminence|job\s+points|master\s+levels?|trust\s+magic|cipher:)\b",
    re.I,
)


def default_db_path(kit: str | None = None) -> str:
    env_db = os.environ.get("XIFO_WIKI_DB", "").strip()
    if env_db:
        return env_db
    candidates = []
    if kit:
        candidates.append(os.path.join(kit, "data", "ffxi_wiki.db"))
    candidates.append(r"E:\databanks\ffxi-wiki\ffxi_wiki.db")
    for p in candidates:
        if os.path.isfile(p):
            return p
    return candidates[0]


def is_era_safe(title: str, text: str = "") -> bool:
    """True if the page belongs to the classic Lv. 75 era (original + Zilart + CoP + ToAU)."""
    if POST_ERA_RE.search(title or ""):
        return False
    # Check opening summary/categories for post-era expansion markers
    head = (text or "")[:1200]
    if re.search(r"\[\[Category:.*?(Abyssea|Adoulin|Wings of the Goddess|Seekers|Escha|Ambuscade|Omen|Odyssey|Sortie|Trust)", text or "", re.I):
        return False
    return not bool(POST_ERA_RE.search(head))


def clean_wikitext(raw: str) -> str:
    """Convert raw MediaWiki markup into clean plain text while preserving infobox key: value lines."""
    text = str(raw or "")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>", "", text, flags=re.S | re.I)
    text = re.sub(r"__[A-Z]+__", "", text)
    text = re.sub(r"\[\[(?:File|Image|Category):[^\]]*\]\]", "", text, flags=re.I)
    text = re.sub(r"\{\{Item\s+link\|[^{}]*?\|([^{}|]*)\}\}", r"\1", text, flags=re.I)
    text = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[\[([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", text)
    text = re.sub(r"<br\s*/?>", "; ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("'''", "").replace("''", "")
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line in ("}}", "{|", "|}", "|-") or re.fullmatch(r"\{\{[^|{}]*", line):
            continue
        heading = re.fullmatch(r"=+\s*(.*?)\s*=+", line)
        if heading:
            line = heading.group(1) + ":"
        elif line.startswith("|") and "=" in line:
            k, v = line[1:].split("=", 1)
            k, v = k.strip(), v.strip()
            if not v or k.lower().endswith("label"):
                continue
            line = f"{k}: {v}"
        line = re.sub(r"\{\{|\}\}", "", line)
        if line[:1] in "*#":
            line = re.sub(r"^[*#:;]+\s*", "- ", line)
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def parse_infobox(raw: str) -> dict[str, str]:
    """Extract key=value pairs from MediaWiki infobox/template fields."""
    fields: dict[str, str] = {}
    for line in str(raw or "").splitlines():
        m = re.match(r"^\s*\|\s*([A-Za-z0-9 _\-]{1,40})\s*=\s*(.+)$", line)
        if not m:
            continue
        key = m.group(1).strip().lower().replace(" ", "_")
        val = clean_wikitext(m.group(2)).replace("\n", "; ").strip()
        if val and key not in fields:
            fields[key] = val[:240]
    return fields


def extract_categories(raw: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"\[\[Category:([^\]|]+)", str(raw or ""), re.I)]


def classify_entity(title: str, raw: str, infobox: dict[str, str], categories: list[str]) -> dict | None:
    """Classify a wiki page into a structured FFXI entity (`quest`, `nm`, `recipe`, `npc`, `zone`) for bot hooks."""
    cats_low = " ".join(c.lower() for c in categories)
    raw_low = (raw or "")[:600].lower()
    zone = infobox.get("zone") or infobox.get("location") or infobox.get("area") or infobox.get("start_zone") or ""
    if "notorious monster" in cats_low or "infobox monster" in raw_low or "notorious_monster" in infobox or "drops" in infobox:
        return {
            "kind": "nm",
            "name": title,
            "zone": zone,
            "data": {
                "zone": zone,
                "drops": infobox.get("drops", ""),
                "spawn": infobox.get("spawn", infobox.get("spawns", "")),
                "placeholder": infobox.get("placeholder", ""),
                "level": infobox.get("level", ""),
            },
        }
    if "quest" in cats_low or "mission" in cats_low or "infobox quest" in raw_low or "quest_giver" in infobox or "start_npc" in infobox:
        return {
            "kind": "quest",
            "name": title,
            "zone": zone,
            "data": {
                "zone": zone,
                "giver": infobox.get("quest_giver") or infobox.get("start_npc") or infobox.get("start") or infobox.get("npc") or "",
                "reward": infobox.get("reward", ""),
                "items": infobox.get("items") or infobox.get("required_items") or "",
                "level": infobox.get("level") or infobox.get("min_level") or "",
            },
        }
    if "synthesis" in cats_low or "recipe" in cats_low or "crystal" in infobox or "ingredients" in infobox:
        return {
            "kind": "recipe",
            "name": title,
            "zone": "",
            "data": {
                "craft": infobox.get("craft") or infobox.get("guild") or "",
                "crystal": infobox.get("crystal", ""),
                "ingredients": infobox.get("ingredients", ""),
                "skill": infobox.get("skill") or infobox.get("cap") or "",
            },
        }
    if "npc" in cats_low or "infobox npc" in raw_low:
        return {
            "kind": "npc",
            "name": title,
            "zone": zone,
            "data": {
                "zone": zone,
                "race": infobox.get("race", ""),
                "role": infobox.get("title") or infobox.get("role") or "",
            },
        }
    return None


def _pack_vec(vec: list[float]) -> bytes:
    return struct.pack(f"<{len(vec)}f", *vec)


def _unpack_vec(blob: bytes) -> list[float]:
    n = len(blob) // 4
    return list(struct.unpack(f"<{n}f", blob)) if n else []


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return (dot / (na * nb)) if (na > 0 and nb > 0) else 0.0


def fetch_embedding(text: str, embed_url: str = DEFAULT_EMBED_URL, timeout: float = 3.0) -> list[float] | None:
    """Call local 0-VRAM CPU embedder (OpenAI-compatible /v1/embeddings). Returns None if unreachable."""
    try:
        req = urllib.request.Request(
            embed_url.rstrip("/") + "/v1/embeddings",
            data=json.dumps({"input": str(text)[:1500]}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        items = data.get("data") or []
        if items and isinstance(items[0].get("embedding"), list):
            return [float(x) for x in items[0]["embedding"]]
    except Exception:
        pass
    return None


class WikiDB:
    """SQLite FTS5 + Structured Entity + Optional CPU-Vector FFXI Wiki store."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=10.0)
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
                CREATE TABLE IF NOT EXISTS pages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL UNIQUE,
                    categories TEXT NOT NULL DEFAULT '',
                    infobox_json TEXT NOT NULL DEFAULT '{}',
                    summary TEXT NOT NULL DEFAULT '',
                    body TEXT NOT NULL DEFAULT ''
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
                    title, categories, body,
                    content='pages', content_rowid='id',
                    tokenize='porter unicode61'
                );

                CREATE TRIGGER IF NOT EXISTS pages_ai AFTER INSERT ON pages BEGIN
                    INSERT INTO pages_fts(rowid, title, categories, body)
                    VALUES (new.id, new.title, new.categories, new.body);
                END;
                CREATE TRIGGER IF NOT EXISTS pages_ad AFTER DELETE ON pages BEGIN
                    INSERT INTO pages_fts(pages_fts, rowid, title, categories, body)
                    VALUES ('delete', old.id, old.title, old.categories, old.body);
                END;
                CREATE TRIGGER IF NOT EXISTS pages_au AFTER UPDATE ON pages BEGIN
                    INSERT INTO pages_fts(pages_fts, rowid, title, categories, body)
                    VALUES ('delete', old.id, old.title, old.categories, old.body);
                    INSERT INTO pages_fts(rowid, title, categories, body)
                    VALUES (new.id, new.title, new.categories, new.body);
                END;

                CREATE TABLE IF NOT EXISTS entities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL,
                    name TEXT NOT NULL,
                    zone TEXT NOT NULL DEFAULT '',
                    data_json TEXT NOT NULL DEFAULT '{}',
                    UNIQUE(kind, name)
                );
                CREATE INDEX IF NOT EXISTS idx_entities_zone ON entities(zone, kind);
                CREATE INDEX IF NOT EXISTS idx_entities_kind ON entities(kind, name);

                CREATE TABLE IF NOT EXISTS embeddings (
                    page_id INTEGER PRIMARY KEY REFERENCES pages(id) ON DELETE CASCADE,
                    vec BLOB NOT NULL
                );
                """
            )

    def upsert_page(self, title: str, raw_wikitext: str, require_era_safe: bool = True) -> bool:
        """Clean, era-filter, index, and extract entities from one MediaWiki page. Returns True if stored."""
        title = str(title or "").strip()
        if not title or ":" in title.split("/", 1)[0]:
            # Skip MediaWiki namespaces like Talk:, User:, File:, Template:, Category:
            return False
        if require_era_safe and not is_era_safe(title, raw_wikitext):
            return False
        cats = extract_categories(raw_wikitext)
        infobox = parse_infobox(raw_wikitext)
        body = clean_wikitext(raw_wikitext)
        if len(body) < 20:
            return False
        summary = " ".join(body.splitlines()[:4])[:400]
        entity = classify_entity(title, raw_wikitext, infobox, cats)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pages (title, categories, infobox_json, summary, body)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(title) DO UPDATE SET
                    categories=excluded.categories,
                    infobox_json=excluded.infobox_json,
                    summary=excluded.summary,
                    body=excluded.body
                """,
                (title, ", ".join(cats), json.dumps(infobox), summary, body[:24000]),
            )
            if entity is not None:
                conn.execute(
                    """
                    INSERT INTO entities (kind, name, zone, data_json)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(kind, name) DO UPDATE SET
                        zone=excluded.zone,
                        data_json=excluded.data_json
                    """,
                    (entity["kind"], entity["name"], entity["zone"], json.dumps(entity["data"])),
                )
        return True

    def stats(self) -> dict:
        with self._connect() as conn:
            pages = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
            embeds = conn.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0]
            ents = {
                r["kind"]: r["n"]
                for r in conn.execute("SELECT kind, COUNT(*) AS n FROM entities GROUP BY kind").fetchall()
            }
        return {"pages": pages, "embeddings": embeds, "entities": ents}

    def search(self, query: str, limit: int = 3, embed_url: str | None = None) -> list[dict]:
        """Hybrid FTS5 BM25 (AND-first, then OR fallback + title/coverage boost + optional CPU cosine fusion)."""
        tokens = re.findall(r"[A-Za-z0-9']{2,}", str(query or ""))
        if not tokens:
            return []
        stop = {"the", "and", "for", "with", "how", "what", "where", "who", "when", "does", "can", "you", "get", "from", "are", "this", "that", "about", "into", "your", "have"}
        terms = [t for t in tokens if t.lower() not in stop] or tokens
        clean_terms = [t.replace('"', "") for t in terms[:10]]
        sql = """
            SELECT p.id, p.title, p.categories, p.summary, p.body,
                   bm25(pages_fts, 10.0, 2.0, 1.0) AS rank,
                   e.vec AS vec
            FROM pages_fts
            JOIN pages p ON p.id = pages_fts.rowid
            LEFT JOIN embeddings e ON e.page_id = p.id
            WHERE pages_fts MATCH ?
            ORDER BY rank
            LIMIT ?
        """
        rows = []
        with self._connect() as conn:
            if len(clean_terms) >= 2:
                and_query = " AND ".join(f'"{t}"' for t in clean_terms[:6])
                rows = conn.execute(sql, (and_query, max(limit * 4, 12))).fetchall()
            if len(rows) < limit:
                or_query = " OR ".join(f'"{t}"' for t in clean_terms)
                seen_ids = {r["id"] for r in rows}
                for r in conn.execute(sql, (or_query, max(limit * 4, 12))).fetchall():
                    if r["id"] not in seen_ids:
                        rows.append(r)
                        seen_ids.add(r["id"])
        if not rows:
            return []
        q_vec = fetch_embedding(query, embed_url=embed_url) if (embed_url and any(r["vec"] for r in rows)) else None
        q_low = str(query or "").strip().lower()
        scored = []
        for idx, r in enumerate(rows):
            bm25_score = 1.0 / (1.0 + idx * 0.25)
            tlow = r["title"].lower()
            blow = (r["summary"] or "").lower()
            title_hits = sum(1 for t in clean_terms if t.lower() in tlow)
            body_hits = sum(1 for t in clean_terms if t.lower() in blow)
            exact_bonus = 2.0 if tlow == q_low else (1.0 if q_low in tlow else 0.0)
            score = bm25_score + exact_bonus + title_hits * 0.65 + body_hits * 0.15
            if q_vec and r["vec"]:
                score += _cosine(q_vec, _unpack_vec(r["vec"])) * 1.2
            scored.append((score, dict(r)))
        scored.sort(key=lambda x: -x[0])
        return [item for _, item in scored[:limit]]

    def zone_hooks(self, zone: str, limit: int = 3) -> dict:
        """Return real 75-era NMs, quests, and NPCs located in `zone` (skipping ???/EFFECTER/Banner noise)."""
        z = str(zone or "").strip()
        if not z:
            return {"nms": [], "quests": [], "npcs": []}
        like = f"%{z}%"
        noise_re = re.compile(r"^(\?\?\?|!|effecter|beastmen'?s?\s+banner|home\s+point|survival\s+guide|qm\d*)\b", re.I)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT kind, name, zone, data_json FROM entities WHERE zone LIKE ? LIMIT ?",
                (like, max(limit * 16, 40)),
            ).fetchall()
        out = {"nms": [], "quests": [], "npcs": []}
        for r in rows:
            if noise_re.search(r["name"] or ""):
                continue
            data = json.loads(r["data_json"] or "{}")
            entry = {"name": r["name"], "zone": r["zone"], **data}
            if r["kind"] == "nm" and len(out["nms"]) < limit:
                out["nms"].append(entry)
            elif r["kind"] == "quest" and len(out["quests"]) < limit:
                out["quests"].append(entry)
            elif r["kind"] == "npc" and len(out["npcs"]) < limit:
                out["npcs"].append(entry)
        return out

    def recipe_for(self, item_name: str) -> dict | None:
        """Look up a real crafting recipe (crystal + ingredients) for crafter bot commissions."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT name, data_json FROM entities WHERE kind = 'recipe' AND name LIKE ? LIMIT 1",
                (f"%{str(item_name or '').strip()}%",),
            ).fetchone()
        if not row:
            return None
        return {"name": row["name"], **json.loads(row["data_json"] or "{}")}


_DB_CACHE: dict[str, WikiDB] = {}


def open_db(kit: str | None = None, db_path: str | None = None) -> WikiDB | None:
    path = db_path or default_db_path(kit)
    if not path or not os.path.isfile(path):
        return None
    abs_p = os.path.abspath(path)
    if abs_p not in _DB_CACHE:
        _DB_CACHE[abs_p] = WikiDB(abs_p)
    return _DB_CACHE[abs_p]


def lookup_context(query: str, kit: str | None = None, db_path: str | None = None,
                   max_chars: int = 1200, embed_url: str | None = None) -> tuple[str, str] | None:
    """Return (top_title, compact_facts) from the local offline FFXI wiki DB, or None if unavailable."""
    db = open_db(kit=kit, db_path=db_path)
    if db is None:
        return None
    hits = db.search(query, limit=2, embed_url=embed_url)
    if not hits:
        return None
    top_title = hits[0]["title"]
    parts = []
    used = 0
    for h in hits:
        snippet = f"[{h['title']}] {h['body'][:700]}".strip()
        if used + len(snippet) > max_chars and parts:
            break
        parts.append(snippet)
        used += len(snippet) + 2
    return top_title, "\n\n".join(parts)[:max_chars]


def zone_prompt_hooks(zone: str, kit: str | None = None, db_path: str | None = None) -> str:
    """Format local zone NMs and quests from ffxi_wiki.db into a one-line bot prompt hook."""
    db = open_db(kit=kit, db_path=db_path)
    if db is None or not zone:
        return ""
    hooks = db.zone_hooks(zone, limit=2)
    bits = []
    if hooks["nms"]:
        nm_strs = [f"{n['name']}" + (f" (drops: {n['drops']})" if n.get("drops") else "") for n in hooks["nms"]]
        bits.append("Local NMs here: " + "; ".join(nm_strs))
    if hooks["quests"]:
        q_strs = [f"{q['name']}" + (f" (from {q['giver']})" if q.get("giver") else "") for q in hooks["quests"]]
        bits.append("Local quests: " + "; ".join(q_strs))
    return (" ".join(bits) + ".\n") if bits else ""
