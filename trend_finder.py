"""Trend collection, research notes and the permanent topic memory (history.json)."""
import html
import json
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from difflib import SequenceMatcher

import requests

import config

STOPWORDS = set(
    "a an the of to in on for and or is are was were be why how what when who which with from "
    "that this these those it its we you your our their can could would will does do did not no "
    "about into than then there really actually just new may might has have had".split()
)


# ------------------------------------------------------------------ history
def load_history() -> dict:
    if not config.HISTORY_FILE.exists():
        return {"videos": []}
    # A corrupt history must stop the run: silently starting over would cause repeats.
    data = json.loads(config.HISTORY_FILE.read_text(encoding="utf-8"))
    if not isinstance(data.get("videos"), list):
        raise ValueError("history.json is malformed: expected a 'videos' list")
    return data


def add_to_history(history: dict, record: dict) -> None:
    record["date"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    history["videos"].append(record)
    tmp = config.HISTORY_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(history, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(config.HISTORY_FILE)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:90]


def _stem(word: str) -> str:
    for suffix in ("ing", "ies", "es", "ed", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def keywords(text: str) -> set:
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS and len(w) > 2}


def duplicate_of(topic: dict, history: dict):
    """Return the title of a past video that this topic overlaps with, else None.

    Lexical check over ALL past videos. script_engine adds a semantic (LLM) check on top.
    """
    slug = slugify(topic["title"])
    subject = keywords(topic.get("core_subject", ""))
    words = keywords(f"{topic['title']} {topic.get('angle', '')}")
    for old in history["videos"]:
        if slug == old.get("slug"):
            return old["title"]
        if SequenceMatcher(None, topic["title"].lower(), old["title"].lower()).ratio() > 0.74:
            return old["title"]
        old_subject = keywords(old.get("core_subject", ""))
        if subject and old_subject and len(subject & old_subject) / len(subject | old_subject) >= 0.6:
            return old["title"]
        old_words = keywords(f"{old['title']} {old.get('angle', '')}")
        if words and old_words and len(words & old_words) / len(words | old_words) >= 0.42:
            return old["title"]
    return None


# ------------------------------------------------------------------ feeds
def _get(url: str, params=None, tries: int = 2):
    for attempt in range(tries):
        try:
            r = requests.get(url, params=params, timeout=15, headers={"User-Agent": config.USER_AGENT})
            r.raise_for_status()
            return r
        except requests.RequestException as exc:
            if attempt == tries - 1:
                print(f"  [feed skipped] {url[:80]} ({type(exc).__name__})")
            else:
                time.sleep(2)
    return None


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(text or ""))).strip()


def _parse_feed(url: str) -> list:
    response = _get(url)
    if response is None:
        return []
    try:
        root = ET.fromstring(response.content)
    except ET.ParseError:
        print(f"  [feed skipped] {url[:80]} (not XML)")
        return []
    items = []
    for node in root.iter():
        if node.tag.split("}")[-1] not in ("item", "entry"):
            continue
        fields = {}
        for child in node:
            name = child.tag.split("}")[-1]
            if name == "link":
                fields.setdefault("link", child.get("href") or (child.text or ""))
            elif name in ("title", "description", "summary"):
                fields[name] = _clean(child.text or "")
        if fields.get("title"):
            items.append({
                "title": fields["title"][:200],
                "summary": (fields.get("description") or fields.get("summary") or "")[:300],
                "link": fields.get("link", "").strip(),
            })
        if len(items) >= 8:
            break
    return items


def fetch_trends(limit: int = 45) -> list:
    with ThreadPoolExecutor(max_workers=6) as pool:
        batches = list(pool.map(_parse_feed, config.FEEDS))
    merged, seen = [], set()
    # Interleave so one noisy feed cannot dominate the candidate list.
    for i in range(8):
        for batch in batches:
            if i < len(batch):
                key = slugify(batch[i]["title"])[:50]
                if key not in seen:
                    seen.add(key)
                    merged.append(batch[i])
    print(f"Collected {len(merged)} trend items from {sum(bool(b) for b in batches)}/{len(config.FEEDS)} feeds")
    return merged[:limit]


# ------------------------------------------------------------------ research
def research(queries: list, max_chars: int = 9000) -> tuple:
    """Fetch Wikipedia introductions to ground the script. Returns (notes, source_urls)."""
    api = "https://en.wikipedia.org/w/api.php"
    notes, urls, seen = [], [], set()
    for query in queries[:5]:
        found = _get(api, {"action": "query", "list": "search", "srsearch": query,
                           "srlimit": 2, "format": "json"})
        if found is None:
            continue
        try:
            titles = [hit["title"] for hit in found.json()["query"]["search"]]
        except (ValueError, KeyError):
            continue
        for title in titles:
            if title in seen:
                continue
            seen.add(title)
            page = _get(api, {"action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1,
                              "titles": title, "format": "json", "redirects": 1})
            if page is None:
                continue
            try:
                extract = next(iter(page.json()["query"]["pages"].values())).get("extract", "")
            except (ValueError, KeyError, StopIteration):
                continue
            if extract:
                notes.append(f"## {title}\n{extract[:1800]}")
                urls.append("https://en.wikipedia.org/wiki/" + title.replace(" ", "_"))
    return "\n\n".join(notes)[:max_chars], urls
