#!/usr/bin/env python3
"""Ingest a 75-era FFXI MediaWiki (XML dump or live MediaWiki api.php) into ffxi_wiki.db.

Examples:
  # Import a downloaded MediaWiki XML dump (FFXIclopedia, BG-Wiki, Phoenix Wiki, etc.)
  python tools/ingest_ffxi_wiki.py --xml E:\\databanks\\ffxi-wiki\\dump.xml --db E:\\databanks\\ffxi-wiki\\ffxi_wiki.db

  # Crawl Phoenix Wiki politely via MediaWiki API (resumable, 75-era filtered)
  python tools/ingest_ffxi_wiki.py --api https://wiki.phoenix-xi.com/api.php --max-pages 5000

  # Optionally populate 0-VRAM CPU embeddings via llama.cpp embedder (:8081)
  python tools/ingest_ffxi_wiki.py --embed --embed-url http://127.0.0.1:8081

  # Inspect database counts
  python tools/ingest_ffxi_wiki.py --stats

Standard library only.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if KIT not in sys.path:
    sys.path.insert(0, KIT)

import ffxi_wiki_rag as rag


def ingest_xml(xml_path: str, db: rag.WikiDB, max_pages: int = 0, require_era_safe: bool = True) -> dict:
    """Stream-parse a MediaWiki XML dump (plain .xml or .xml.gz) into SQLite."""
    opener = gzip.open if xml_path.lower().endswith(".gz") else open
    seen = stored = skipped = 0
    started = time.time()
    with opener(xml_path, "rb") as fh:
        context = ET.iterparse(fh, events=("end",))
        for _event, elem in context:
            tag = elem.tag.rsplit("}", 1)[-1]
            if tag != "page":
                continue
            seen += 1
            title = ""
            text = ""
            ns = "0"
            for child in elem:
                ctag = child.tag.rsplit("}", 1)[-1]
                if ctag == "title":
                    title = child.text or ""
                elif ctag == "ns":
                    ns = (child.text or "0").strip()
                elif ctag == "revision":
                    for rchild in child:
                        if rchild.tag.rsplit("}", 1)[-1] == "text":
                            text = rchild.text or ""
                            break
            elem.clear()
            if ns != "0" or text.lstrip().lower().startswith("#redirect"):
                skipped += 1
                continue
            if db.upsert_page(title, text, require_era_safe=require_era_safe):
                stored += 1
            else:
                skipped += 1
            if seen % 1000 == 0:
                print(f"[ingest-xml] seen={seen} stored={stored} skipped={skipped} ({time.time() - started:.1f}s)", flush=True)
            if max_pages and stored >= max_pages:
                break
    return {"seen": seen, "stored": stored, "skipped": skipped}


def ingest_api(api_url: str, db: rag.WikiDB, max_pages: int = 0, delay: float = 0.25,
               require_era_safe: bool = True, start_from: str = "") -> dict:
    """Politely crawl a MediaWiki api.php (e.g. https://wiki.phoenix-xi.com/api.php) in batches of 50 with retries & resume."""
    seen = stored = skipped = 0
    apcontinue = start_from or None
    headers = {"User-Agent": "XI-Forever-Offline-WikiIngest/1.0"}

    def api_get(params: dict) -> dict:
        qs = urllib.parse.urlencode(params)
        req = urllib.request.Request(f"{api_url}?{qs}", headers=headers)
        last_err = None
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=25) as resp:
                    return json.loads(resp.read().decode("utf-8", "replace"))
            except Exception as exc:
                last_err = exc
                time.sleep(2.0 * (attempt + 1))
        raise last_err

    while True:
        list_params = {
            "action": "query", "list": "allpages", "apnamespace": 0,
            "apfilterredir": "nonredirects", "aplimit": 50, "format": "json",
        }
        if apcontinue:
            list_params["apfrom" if seen == 0 and start_from else "apcontinue"] = apcontinue
        listing = api_get(list_params)
        pages = (listing.get("query") or {}).get("allpages") or []
        if not pages:
            break
        titles = "|".join(p["title"] for p in pages if p.get("title"))
        time.sleep(delay)
        rev_data = api_get({
            "action": "query", "prop": "revisions", "rvprop": "content",
            "rvslots": "main", "titles": titles, "format": "json", "formatversion": 2,
        })
        for p in (rev_data.get("query") or {}).get("pages") or []:
            seen += 1
            title = p.get("title") or ""
            try:
                content = p["revisions"][0]["slots"]["main"]["content"]
            except (KeyError, IndexError, TypeError):
                skipped += 1
                continue
            if db.upsert_page(title, content, require_era_safe=require_era_safe):
                stored += 1
            else:
                skipped += 1
        last_title = pages[-1].get("title", "")
        print(f"[ingest-api] seen={seen} stored={stored} skipped={skipped} last={last_title!r}", flush=True)
        if max_pages and stored >= max_pages:
            break
        apcontinue = (listing.get("continue") or {}).get("apcontinue")
        if not apcontinue:
            break
        time.sleep(delay)
    return {"seen": seen, "stored": stored, "skipped": skipped}


def populate_embeddings(db: rag.WikiDB, embed_url: str = rag.DEFAULT_EMBED_URL, batch_limit: int = 0) -> int:
    """Compute and store 0-VRAM CPU embeddings for pages missing vectors."""
    count = 0
    with db._connect() as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.title, p.summary FROM pages p
            LEFT JOIN embeddings e ON e.page_id = p.id
            WHERE e.page_id IS NULL
            ORDER BY p.id
            """ + (f" LIMIT {int(batch_limit)}" if batch_limit else "")
        ).fetchall()
    for r in rows:
        vec = rag.fetch_embedding(f"{r['title']}\n{r['summary']}", embed_url=embed_url)
        if not vec:
            print("[embed] embedder unreachable; stopping early.", flush=True)
            break
        with db._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO embeddings (page_id, vec) VALUES (?, ?)",
                (r["id"], rag._pack_vec(vec)),
            )
        count += 1
        if count % 250 == 0:
            print(f"[embed] embedded {count} pages...", flush=True)
    return count


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Ingest 75-era FFXI wiki into local offline SQLite RAG DB.")
    parser.add_argument("--db", default=rag.default_db_path(KIT), help="Path to SQLite ffxi_wiki.db")
    parser.add_argument("--xml", help="Path to MediaWiki XML dump (.xml or .xml.gz)")
    parser.add_argument("--api", help="MediaWiki api.php URL (e.g. https://wiki.phoenix-xi.com/api.php)")
    parser.add_argument("--max-pages", type=int, default=0, help="Stop after storing this many pages (0 = all)")
    parser.add_argument("--delay", type=float, default=0.25, help="Polite delay (seconds) between API batches")
    parser.add_argument("--resume", action="store_true", help="Resume API crawl from the last alphabetical title in DB")
    parser.add_argument("--resume-from", default="", help="Start API crawl from an explicit title (apfrom)")
    parser.add_argument("--all-eras", action="store_true", help="Do not filter out post-75-era expansion pages")
    parser.add_argument("--embed", action="store_true", help="Populate CPU embeddings via --embed-url")
    parser.add_argument("--embed-url", default=rag.DEFAULT_EMBED_URL, help="Local OpenAI-compatible embedder URL")
    parser.add_argument("--stats", action="store_true", help="Print DB stats and exit")
    args = parser.parse_args(argv)

    db = rag.WikiDB(args.db)
    if args.xml:
        res = ingest_xml(args.xml, db, max_pages=args.max_pages, require_era_safe=not args.all_eras)
        print("XML ingest:", res)
    if args.api:
        start_from = args.resume_from
        if args.resume and not start_from:
            with db._connect() as conn:
                row = conn.execute("SELECT title FROM pages ORDER BY title DESC LIMIT 1").fetchone()
            start_from = row["title"] if row else ""
            if start_from:
                print(f"[ingest-api] resuming from {start_from!r}...", flush=True)
        res = ingest_api(args.api, db, max_pages=args.max_pages, delay=args.delay,
                         require_era_safe=not args.all_eras, start_from=start_from)
        print("API ingest:", res)
    if args.embed:
        n = populate_embeddings(db, embed_url=args.embed_url, batch_limit=args.max_pages)
        print(f"Embedded {n} pages.")
    print("DB stats:", db.stats(), f"({args.db})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
