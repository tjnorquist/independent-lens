"""Build separately curated interest editions; never grant a source access by configuration alone."""
import argparse
from datetime import datetime
from pathlib import Path
import re
import unicodedata

from update_feed import ROOT, atomic_json, load_json, update


def norm(text):
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(c)).casefold().replace("’", "'").split())


def matcher(rules):
    topics = {norm(x) for x in rules.get("topics", [])}
    authors = {norm(x) for x in rules.get("authors", [])}
    includes, excludes = ([re.compile(r"(?<!\w)" + re.escape(norm(x)) + r"(?!\w)") for x in rules.get(k, []) if norm(x)]
                          for k in ("include", "exclude"))

    def matches(article):
        if topics and norm(article.get("category", "")) not in topics:
            return False
        if authors and norm(article.get("author", "")) not in authors:
            return False
        text = norm(" ".join(str(article.get(k) or "") for k in ("title", "summary", "why", "author", "category", "format")))
        return (not includes or any(r.search(text) for r in includes)) and not any(r.search(text) for r in excludes)

    return matches


def run(root=ROOT, *, offline=False, now=None):
    cfg = load_json(root / "data/interest-feeds.json", {"feeds": []})
    source_cfg = load_json(root / "sources.json", {"sources": []})
    available = {s["id"]: s for s in source_cfg["sources"]}
    public = root / "public/data/interests"
    ledger = root / "data/interest-history"
    public.mkdir(parents=True, exist_ok=True)
    ledger.mkdir(parents=True, exist_ok=True)
    index = []
    seen = set()
    for entry in cfg["feeds"]:
        slug = entry.get("id", "")
        name = entry.get("name", "").strip()
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug == "index" or len(slug)>50 or slug in seen or not name or len(name)>80:
            raise ValueError("Interest feeds need a unique safe ID and a display name.")
        seen.add(slug)
        source_ids = entry.get("sourceIds", [])
        unknown = set(source_ids) - available.keys()
        if unknown:
            raise ValueError(f"Unknown source IDs for {slug}: {sorted(unknown)}")
        scoped = [available[i] for i in dict.fromkeys(source_ids)]
        output = public / f"{slug}.json"
        seed = root / "data/interest-editions" / f"{slug}.json"
        update(root, offline=offline, now=now, sources=scoped, seed_file=seed,
               ledger_file=ledger / f"{slug}.json", output_file=output, qualifies=matcher(entry),
               target=entry.get("target"), max_per_author=entry.get("maxPerAuthor", 2),
               max_per_source=entry.get("maxPerSource", 2), max_per_category=entry.get("maxPerCategory", 6), edition_id=slug)
        index.append({"id": slug, "name": name, "description": entry.get("description", "")})
    atomic_json(public / "index.json", {"feeds": index})
    # Retired feeds no longer publish their old data, but keep their private-to-the-build dedup ledgers.
    for file in public.glob("*.json"):
        if file.stem != "index" and file.stem not in seen:
            file.unlink()
    return index


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--now")
    opts = parser.parse_args()
    stamp = datetime.fromisoformat(opts.now.replace("Z", "+00:00")) if opts.now else None
    if stamp and stamp.tzinfo is None:
        parser.error("--now must include a timezone")
    print(f"Built {len(run(offline=opts.offline, now=stamp))} interest edition(s).")
