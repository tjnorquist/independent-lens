#!/usr/bin/env python3
"""Build the static Independent Lens feed. Standard-library Python, no accounts or keys."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
import ipaddress
import json
from pathlib import Path
import re
import sys
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
CENTRAL = ZoneInfo("America/Chicago")
UA = "IndependentLensBot/1.0 (+public link curation; reads robots.txt)"
AGE_LIMITS = {"original": 14, "journalism": 10, "timeless": 36500}
TARGET = {"original": 5, "journalism": 10, "timeless": 1}
MAX_PER_AUTHOR = 2
MAX_PER_SOURCE = 2
MAX_PER_CATEGORY = 6
EXTENSIONS = re.compile(r"\.(?:mp[34]|m4[av]|pdf|zip|png|jpe?g|wav|mov|webp)(?:$|\?)", re.I)
PAYWALL = re.compile(
    r"\b(?:subscribe|sign in|log in|register|create an account|become a (?:paid )?member)"
    r"(?: now| for free| to [\w .’'-]{1,70})?\s+to (?:continue|read|access|unlock)"
    r"|\b(?:this (?:article|post|content) is (?:for|only available to) (?:paid |premium )?(?:subscribers|members)"
    r"|read the full (?:article|post) with (?:a |your )?subscription|to keep reading,? (?:subscribe|sign in|log in)"
    r"|(?:subscriber|member)[ -]only (?:article|post|content)|for paid subscribers only"
    r"|(?:you have|you've) (?:reached|hit) your (?:free |monthly )?(?:article |reading )?limit)"
    , re.I)
ARTICLE_CLASS = re.compile(r"(?:^|\s)(?:entry-content|post-content|article-content|article-body|story-body|wp-block-post-content)(?:$|\s)", re.I)
RESTRICTED = re.compile(r"(?:^|[\s_-])(?:paywall|piano-paywall|regwall|subscription-wall|login-wall|metered-content)(?:$|[\s_-])", re.I)
STOP = frozenset("about across after almost already also among another around available back based been before being below between both called cannot come comes could did does doing done down during each even every first following from further gives going good great have having here high home house important into itself just know last later like list little long look made main make makes many might more most much must near need never next news nothing often once only open other over part people place point public read really right said same says see seems short show since some something still such take text than that their them then there these they thing things think this those though through time times today together under until upon used very want ways well went were what when where which while will with within words work would write year years your should article post authors writes author edition links source search notes read reading independent category current story article browser share subscribe newsletter contact support policy rights copyright sign first comments comment updated related press editor terms archives archive cookies privacy account resources website content source topics covers links published available follow forward pages skip".split())
LOCK = threading.Lock()
HOST_LOCKS = {}
ROBOTS = {}
LAST_REQUEST = {}


class Skip(Exception):
    """Expected reason a source or item is ineligible."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = build_opener(NoRedirect)


class ArticleHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.canonical = ""
        self.paragraphs = []
        self.article_paragraphs = []
        self.main_paragraphs = []
        self.title_text = ""
        self.h1 = ""
        self.page_text = []
        self.jsonld = []
        self.article = False
        self.stack = []
        self.buffers = {}
        self.restricted = set()
        self.hidden_restricted_text = []
        self.restricted_stack = []
        self.article_stack = []
        self.has_password = False

    def handle_starttag(self, name, attrs):
        attr = dict(attrs)
        name = name.lower()
        if name == "meta":
            key = attr.get("property") or attr.get("name")
            if key and attr.get("content"):
                self.meta[key.lower()] = attr["content"]
        if name == "link" and (attr.get("rel") or "").lower() == "canonical":
            self.canonical = attr.get("href") or ""
        if name == "input" and (attr.get("type") or "").lower() == "password":
            self.has_password = True
        if name in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
            return
        self.stack.append(name)
        if RESTRICTED.search((attr.get("id") or "") + " " + (attr.get("class") or "")):
            self.restricted_stack.append(len(self.stack))
            self.restricted.add(len(self.stack))
        if name == "article" or ARTICLE_CLASS.search((attr.get("class") or "") + " " + (attr.get("id") or "")):
            self.article = True
            self.article_stack.append(len(self.stack))
        if name in {"p", "h1", "title"} or (name == "script" and attr.get("type") == "application/ld+json"):
            self.buffers[name] = []

    def handle_startendtag(self, name, attrs):
        self.handle_starttag(name, attrs)
        self.handle_endtag(name)

    def handle_data(self, value):
        if "script" in self.stack:
            if "script" in self.buffers:
                self.buffers["script"].append(value)
            return
        if any(x in self.stack for x in ("style", "noscript", "template", "svg", "nav", "footer", "aside", "form")):
            return
        if not value.strip():
            return
        self.page_text.append(value)
        if self.restricted_stack:
            self.hidden_restricted_text.append(value)
        for name in ("p", "h1", "title"):
            if name in self.buffers:
                self.buffers[name].append(value)

    def handle_endtag(self, name):
        if name not in self.stack:
            return
        if name in self.buffers:
            value = clean(" ".join(self.buffers.pop(name)))
            if name == "p" and value:
                self.paragraphs.append(value)
                if self.article_stack:
                    self.article_paragraphs.append(value)
                elif "main" in self.stack:
                    self.main_paragraphs.append(value)
            elif name == "h1" and not self.h1:
                self.h1 = value
            elif name == "title":
                self.title_text = value
            elif name == "script":
                try:
                    self.jsonld.append(json.loads(value))
                except (json.JSONDecodeError, RecursionError):
                    pass
        idx = len(self.stack) - 1 - self.stack[::-1].index(name)
        del self.stack[idx:]
        self.restricted_stack = [dep for dep in self.restricted_stack if dep <= idx]
        self.article_stack = [dep for dep in self.article_stack if dep <= idx]


def clean(s):
    return re.sub(r"\s+", " ", unescape(str(s or ""))).strip()


def tokens(s):
    return re.findall(r"[\w’'-]+", s.casefold(), flags=re.UNICODE)


def safe_host(host):
    if not host or "." not in host or len(host) > 253:
        return False
    if not re.search(r"[a-z]", host.rsplit(".", 1)[-1]) or host.endswith((".local", ".internal", ".localhost", ".test", ".invalid", ".example", ".onion")):
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        return bool(re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", host))


def normalize_url(raw, keep_path=False):
    try:
        u = urlsplit(clean(raw))
        host = (u.hostname or "").lower().rstrip(".")
        if u.scheme.lower() != "https" or not safe_host(host) or u.username or u.password or u.port not in (443, None):
            return ""
        query = urlencode(sorted((k, v) for k, v in parse_qsl(u.query, keep_blank_values=True, max_num_fields=100)
                                if not k.casefold().startswith("utm_") and k.casefold() not in {"fbclid", "gclid", "ref", "adt_ei", "mc_cid", "mc_eid"}))
        return urlunsplit(("https", host, (u.path if keep_path else u.path.rstrip("/")) or "/", query, ""))
    except (ValueError, UnicodeError):
        return ""


def preferred_id(url):
    return sha256(url.encode()).hexdigest()[:24]


def host_allowed(url, hosts):
    host = urlsplit(url).hostname or ""
    return any(host == h or host.endswith("." + h) for h in hosts)


def hosts_for(source):
    data = [source.get(k) for k in ("website", "blog", "newsletter", "feed")]
    data = [urlsplit(normalize_url(x)).hostname for x in data if x]
    data += [str(h).lower() for h in source.get("allowedHosts", [])]
    return {h.removeprefix("www.") for h in data if safe_host(h)}


def raw_http(url, maximum=2_500_000, delay=0.45):
    host = urlsplit(url).hostname or ""
    with LOCK:
        lock = HOST_LOCKS.setdefault(host, threading.Lock())
    with lock:
        remaining = LAST_REQUEST.get(host, 0) - time.monotonic() + delay
        if remaining > 0:
            time.sleep(remaining)
        try:
            req = Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/html, text/plain;q=0.8, */*;q=0.1"})
            with OPENER.open(req, timeout=7) as response:
                if int(response.headers.get("Content-Length", 0) or 0) > maximum:
                    raise Skip("response too large")
                data = response.read(maximum + 1)
                if len(data) > maximum:
                    raise Skip("response too large")
                return response.status, response.headers, data
        except HTTPError as exc:
            return exc.code, exc.headers, b""
        except (TimeoutError, URLError, OSError, ValueError) as exc:
            raise Skip(f"request failed ({type(exc).__name__})") from exc
        finally:
            LAST_REQUEST[host] = time.monotonic()


def http(url, hosts, as_robots=False, maximum=2_500_000):
    url = normalize_url(url, keep_path=True)
    for _ in range(5):
        if not url or not host_allowed(url, hosts):
            raise Skip("unapproved domain or URL")
        root = f"https://{urlsplit(url).hostname}"
        delay = 0.45
        if not as_robots:
            robot = robots_for(root)
            if not robot.can_fetch(url):
                raise Skip("robots.txt disallows request")
            delay = max(delay, robot.delay)
            if delay > 10:
                raise Skip("robots.txt rate exceeds job window")
        status, headers, body = raw_http(url, maximum, delay)
        if status in {301, 302, 303, 307, 308}:
            url = normalize_url(urljoin(url, headers.get("Location", "")), keep_path=True)
            continue
        if as_robots and status in {404, 410}:
            return url, headers, b""
        if status != 200:
            raise Skip(f"HTTP {status}")
        charset = headers.get_content_charset() or "utf-8"
        try:
            return url, headers, body.decode(charset, errors="replace")
        except LookupError:
            return url, headers, body.decode("utf-8", errors="replace")
    raise Skip("too many redirects")


class Robots:
    """Small, conservative robots.txt parser with wildcard and end-anchor matching."""
    def __init__(self, body):
        groups = []
        agents, rules = [], []
        for line in str(body or "").splitlines():
            key, sep, value = line.split("#", 1)[0].partition(":")
            key, value = key.strip().casefold(), value.strip()
            if not sep:
                continue
            if key == "user-agent":
                if rules:
                    groups.append((agents, rules))
                    agents, rules = [], []
                if value:
                    agents.append(value.casefold())
            elif agents and key in {"allow", "disallow", "crawl-delay", "request-rate"}:
                rules.append((key, value))
        if agents:
            groups.append((agents, rules))
        scores = [max([len(a) for a in agents if a != "*" and a in "independentlensbot"] +
                      ([0] if "*" in agents else [-1])) for agents, _ in groups]
        match = max(scores, default=-1)
        self.rules, self.delay = [], 0.45
        for score, (_, rules) in zip(scores, groups):
            if score != match or score < 0:
                continue
            for key, val in rules:
                if key in {"allow", "disallow"} and val.startswith("/"):
                    # Use specificity excluding metacharacters; Allow wins an exact tie.
                    val = robots_path(val)
                    anchored = val.endswith("$")
                    if anchored:
                        val = val[:-1]
                    pattern = "^" + ".*".join(re.escape(part) for part in val.split("*"))
                    self.rules.append((re.compile(pattern + ("$" if anchored else "")),
                                       len(val.replace("*", "")), key == "allow"))
                elif key in {"crawl-delay", "request-rate"}:
                    try:
                        amount = float(val)
                    except ValueError:
                        try:
                            count, seconds = map(int, val.split("/"))
                            amount = seconds / count
                        except (ValueError, ZeroDivisionError):
                            continue
                    if amount >= 0:
                        self.delay = max(self.delay, amount)

    def can_fetch(self, url):
        u = urlsplit(url)
        path = robots_path((u.path or "/") + ("?" + u.query if u.query else ""))
        matches = [(specificity, allow) for rule, specificity, allow in self.rules if rule.search(path)]
        return bool(max(matches)[1]) if matches else True


def robots_path(path):
    # RFC 9309 compares percent escapes; unreserved encoded characters are equivalent.
    def decode(match):
        c = chr(int(match[0][1:], 16))
        return c if c.isascii() and (c.isalnum() or c in "-._~") else match[0].upper()
    return re.sub(r"%[0-9a-fA-F]{2}", decode,
                  "".join(c if c.isascii() else "".join(f"%{b:02X}" for b in c.encode()) for c in path))

def robots_for(root):
    with LOCK:
        cached = ROBOTS.get(root)
    if cached is not None:
        if isinstance(cached, Exception):
            raise cached
        return cached
    host = urlsplit(root).hostname
    try:
        _, _, body = http(root + "/robots.txt", {host.removeprefix("www.")}, as_robots=True, maximum=550_000)
        if body and "<html" in str(body)[:200].lower():
            raise Skip("robots.txt returned an HTML page")
        rp = Robots(body)
    except Skip as exc:
        with LOCK:
            ROBOTS[root] = exc
        raise
    with LOCK:
        ROBOTS[root] = rp
    return rp


def local_tag(node):
    return node.tag.split("}")[-1].casefold()


def child_text(node, *names):
    for name in names:
        for child in node:
            if local_tag(child) == name and clean(child.text):
                return child.text
    return ""


def feed_author(node):
    for child in node:
        tag = local_tag(child)
        if tag not in {"author", "creator"}:
            continue
        name = clean(child_text(child, "name") or child.text)
        # RSS "author" can be an email; publish only the visible name/byline.
        if "@" in name:
            m = re.search(r"\(([^@()]+)\)", name)
            name = clean(m[1]) if m else ""
        if name:
            return name[:120]
    return ""


def publication(s):
    if not clean(s):
        return ""
    for parser in (datetime.fromisoformat, parsedate_to_datetime):
        try:
            dt = parser(clean(s).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                return dt.date().isoformat()
            return dt.isoformat()
        except (TypeError, ValueError, AttributeError, OverflowError):
            pass
    return ""


def local_date(s):
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.astimezone(CENTRAL).date() if dt.tzinfo else dt.date()
    except (ValueError, AttributeError, TypeError, OverflowError):
        return None


def parse_feed(xml, feed_url):
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", xml, re.I):
        raise Skip("XML DTD/entities not accepted")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise Skip("feed is not RSS or Atom") from exc
    if local_tag(root) not in {"rss", "rdf", "feed"}:
        raise Skip("feed is not RSS or Atom")
    count = 0
    for item in root.iter():
        if local_tag(item) not in {"item", "entry"}:
            continue
        count += 1
        if count > 50:
            break
        if any(local_tag(c) == "enclosure" and (c.get("type") or "").startswith(("audio/", "video/")) for c in item):
            continue
        media = child_text(item, "episodetype", "duration")
        if media or child_text(item, "explicit") and not child_text(item, "description", "summary"):
            continue
        link = ""
        for child in item:
            if local_tag(child) == "link" and child.get("rel", "alternate") == "alternate":
                link = child.get("href") or child.text or ""
                if link:
                    break
        title = clean(child_text(item, "title"))
        stamp = publication(child_text(item, "pubdate", "published", "issued", "date"))
        original_url = normalize_url(urljoin(feed_url, link), keep_path=True)
        url = normalize_url(original_url)
        if not (title and stamp and link and url) or EXTENSIONS.search(url):
            continue
        guid = clean(child_text(item, "guid", "id"))
        image = ""
        for node in item.iter():
            tag = local_tag(node)
            if tag in {"thumbnail", "content", "enclosure"}:
                candidate = node.get("url") or node.get("href") or ""
                kind = (node.get("type") or node.get("medium") or "").casefold()
                if candidate and (kind.startswith("image") or tag == "thumbnail" or re.search(r"\.(?:jpe?g|png|webp)(?:\?|$)", candidate, re.I)):
                    image = normalize_url(urljoin(feed_url, candidate), keep_path=True)
                    if image:
                        break
        categories = [clean(c.text) for c in item if local_tag(c) in {"category", "subject"} and clean(c.text)][:6]
        yield {"title": title[:240], "url": url, "publishedAt": stamp,
               "description": child_text(item, "description", "summary", "encoded"), "guid": guid, "requestURL": original_url,
               "author": feed_author(item), "image": image, "categories": categories}


def json_dicts(node):
    if isinstance(node, dict):
        yield node
        for child in node.values():
            yield from json_dicts(child)
    elif isinstance(node, list):
        for child in node:
            yield from json_dicts(child)


def typed_article(node):
    types = node.get("@type", [])
    if isinstance(types, str):
        types = [types]
    return any(re.search(r"article$|blogposting$|reportagenewsarticle$|analysisnewsarticle$", str(typ), re.I)
               for typ in types if typ)


def check_html(html, expected_title):
    parser = ArticleHTML()
    try:
        parser.feed(html)
        parser.close()
    except (AssertionError, ValueError, RecursionError) as exc:
        raise Skip("article HTML could not be parsed") from exc
    try:
        nodes = [node for data in parser.jsonld for node in json_dicts(data)]
    except RecursionError as exc:
        raise Skip("article verification metadata too deep") from exc
    for node in nodes:
        if str(node.get("isAccessibleForFree", "")).lower() in {"false", "0", "no"}:
            raise Skip("publisher flags restricted full text")
    for key in ("content_tier", "premium", "og:restrictions", "article:content_tier"):
        if re.search(r"(?:true|locked|paywall|premium|paid|metered|registration|subscriber)", parser.meta.get(key, ""), re.I):
            raise Skip("publisher flags restricted full text")
    articles = [node for node in nodes if typed_article(node)]
    if not (articles or parser.article or parser.meta.get("og:type", "").lower() == "article"):
        raise Skip("article markup not established")
    titles = [parser.h1, parser.meta.get("og:title"), parser.title_text] + [s.get("headline") for s in articles]
    expected = set(tokens(expected_title)) - STOP
    title_match = expected and any(len(expected & set(tokens(str(t)))) >= max(1, (len(expected) + 1) // 2) for t in titles if t)
    if not title_match:
        raise Skip("article title did not match feed")
    parts = parser.article_paragraphs or parser.main_paragraphs or parser.paragraphs
    parts = list(dict.fromkeys(p for p in parts if len(tokens(p)) >= 12))
    textual = " ".join(parts)
    page = " ".join(parser.page_text)
    if PAYWALL.search(page) or (parser.restricted and clean(" ".join(parser.hidden_restricted_text))):
        raise Skip("possible paywall or registration gate")
    if len(parts) < 3 or len(tokens(textual)) < 160:
        raise Skip("substantive public article not established")
    if parser.has_password and len(tokens(textual)) < 240:
        raise Skip("possible sign-in gate")
    return parser, textual


def strip_html(raw):
    class Stripper(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.parts = []
        def handle_data(self, value):
            self.parts.append(value)
    parser = Stripper()
    try:
        parser.feed(raw or "")
        parser.close()
    except (ValueError, AssertionError):
        return ""
    return clean(" ".join(parser.parts))


def safe_excerpt(raw, words=55):
    result = strip_html(raw)
    pieces = result.split()
    return " ".join(pieces[:words]) + ("…" if len(pieces) > words else "")


def sentences(text):
    text = clean(text)
    return [clean(x) for x in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9“\"'])", text) if len(tokens(x)) >= 5]


BOILERPLATE = re.compile(r"(subscribe|sign in|log in|read more|continue reading|advertisement|cookie|newsletter|share this|follow us|all rights reserved|click here)", re.I)


def significant_topics(entry, body, limit=5):
    title_words = set(tokens(entry.get("title", "")))
    counts = Counter(w for w in tokens(body) if 4 <= len(w) <= 26 and w.isalpha() and w not in STOP and w not in title_words)
    topics = [w for w, n in counts.most_common(16) if n >= 2][:limit]
    for category in entry.get("categories", []):
        label = clean(category).casefold()
        if label and label not in topics and len(label) <= 32:
            topics.append(label)
    return topics[:limit]


def derive_summary(entry, body, source, page):
    """A fuller 2-3 sentence card description, never the article itself.

    Preference order: publisher meta/feed description written for sharing,
    then a brief extractive lead from the opening paragraphs. Robots
    nosnippet / max-snippet directives are honoured with a shorter,
    original description. Total extractive text stays brief.
    """
    robots = page.meta.get("robots", "").casefold()
    max_snippet = re.search(r"max-snippet:(\d+)", robots)
    topics = significant_topics(entry, body, 4)
    topic_line = ("It touches on " + ", ".join(topics[:3]) + ".") if topics else ""
    if "nosnippet" in robots or (max_snippet and int(max_snippet.group(1)) == 0):
        base = f"A {clean(source.get('kind') or 'written piece').casefold()} from {clean(source['name'])}, filed under {clean(source['category'])}."
        return clean(base + " " + topic_line)
    limit = int(max_snippet.group(1)) if max_snippet else 340
    candidates = [page.meta.get("description"), page.meta.get("og:description"),
                  page.meta.get("twitter:description"), strip_html(entry.get("description", ""))]
    chosen = ""
    for candidate in candidates:
        text = clean(candidate)
        if len(text) < 60 or BOILERPLATE.search(text[:160]):
            continue
        if clean(entry.get("title", "")).casefold() == text.casefold():
            continue
        chosen = text
        break
    if not chosen:
        paragraphs = page.article_paragraphs or page.main_paragraphs or page.paragraphs
        lead = []
        for paragraph in paragraphs[:4]:
            for sentence in sentences(paragraph):
                if BOILERPLATE.search(sentence) or len(tokens(sentence)) > 42:
                    continue
                lead.append(sentence)
                if len(lead) >= 2 or sum(len(tokens(x)) for x in lead) >= 42:
                    break
            if len(lead) >= 2:
                break
        chosen = " ".join(lead)
    if chosen:
        picked = []
        for sentence in sentences(chosen)[:3]:
            if sum(len(x) for x in picked) + len(sentence) > max(120, limit):
                break
            picked.append(sentence)
        summary = " ".join(picked) if picked else chosen[:max(120, limit)].rstrip(" ,;:") + "…"
        if len(sentences(summary)) < 2 and topic_line and len(summary) + len(topic_line) <= max(160, limit + 60):
            summary = clean(summary + " " + topic_line)
        return summary
    base = f"From {clean(source['name'])}: a {clean(source.get('kind') or 'piece').casefold()} in {clean(source['category'])}."
    return clean(base + " " + topic_line)


def article_type(source, entry=None):
    text = " ".join(clean(x) for x in ((entry or {}).get("title"), source.get("category"), source.get("kind"), " ".join((entry or {}).get("categories", [])))).casefold()
    for label, pattern in (("Recipe", r"recipe|cooking|meal|kitchen"), ("Event", r"event|exhibition|gallery|concert|festival|workshop"),
                           ("Lead signal", r"lead signal|groundbreaking|expansion|permit|opening|construction|development"),
                           ("Teaching", r"discipleship|theology|sermon|devotional|bible|scripture"),
                           ("Opinion", r"opinion|commentary|editorial|column"), ("How-to", r"how.to|guide|tips|handyman|skills"),
                           ("News", r"news|reporting|politics|policy")):
        if re.search(pattern, text):
            return label
    return clean(source.get("kind") or "Article")[:40]


LOCAL_PLACES = ("Grayslake", "Waukegan", "Libertyville", "Vernon Hills", "Lincolnshire", "Crystal Lake", "Woodstock",
                "Johnsburg", "Lindenhurst", "Zion", "Highland Park", "Lake Forest", "McHenry", "Fox Lake",
                "Lake County", "McHenry County", "Chicago")
STAGES = (("Groundbreaking", r"broke ground|groundbreaking"), ("Approved", r"approved|approval|zoning"),
          ("Proposed", r"proposed|proposal|plans? for"), ("Opening soon", r"opening|opens|grand opening"),
          ("Expansion", r"expansion|expanding|relocat"), ("Permit stage", r"permit"))


def local_metadata(entry, summary=""):
    text = " ".join((entry.get("title", ""), summary))
    location = next((place for place in LOCAL_PLACES if re.search(rf"\b{re.escape(place)}\b", text)), "")
    stage = next((label for label, pattern in STAGES if re.search(pattern, text, re.I)), "")
    return location, stage


def why_read(bucket, archived, source=None, entry=None):
    source = source or {}
    edition = source.get("primaryEdition") or ""
    category = clean(source.get("category") or "")
    if archived:
        return "Revisit the author’s original thinking with the publication date in view."
    if edition == "prospecting-local-life" or category in {"Local Life", "Lead Signals", "Business & Development"}:
        return "Local life and public lead signals together: note the place, stage and date, then decide if it is worth a visit, a calendar entry or a prospecting follow-up."
    if edition == "faith-recovery" or category in {"Celebrate Recovery", "12 Steps", "Christian Discipleship", "Recovery"}:
        return "For faith and recovery today: take one honest next step — pray, reach out, attend, or practice the teaching in an ordinary moment."
    if edition == "starting-over" or category in {"Starting Over", "Self-Help", "Food & Nourishment", "Cooking at Home"}:
        return "A rebuilding takeaway you can use today: one small habit, meal or mindset shift that supports the life you are building."
    if edition == "practical-life" or category in {"Money", "Work", "Home", "Skills", "Practical Life"}:
        return "Practical help: look for the one action, number or system you can apply this week."
    if bucket == "journalism":
        return "Read the original account and assess its evidence and perspective for yourself."
    if bucket == "timeless":
        return "An older piece selected for the way its ideas hold up beyond the news cycle."
    return "Read the ideas in the author’s own words, rather than through someone else’s coverage."


def verified_image(page, canonical, source, entry=None):
    """Small hotlinked thumbnail only from publisher-provided sharing media.

    Uses a feed thumbnail/media image (syndication) or og:image (sharing
    preview). Images are never downloaded, copied or enlarged into hero
    art. A source can opt out with imagePolicy: "none"; robots
    noimageindex is honoured. Licensed images keep their credit.
    """
    if clean(source.get("imagePolicy")).casefold() == "none":
        return None, None
    robots = page.meta.get("robots", "").casefold()
    if "noimageindex" in robots:
        return None, None
    policy = source.get("imageLicense")
    feed_image = normalize_url((entry or {}).get("image"), keep_path=True)
    og_image = normalize_url(urljoin(canonical, page.meta.get("og:image") or ""), keep_path=True)
    img_url = feed_image or og_image
    if not img_url or normalize_url(img_url) == normalize_url(canonical):
        return None, None
    if isinstance(policy, dict) and all(clean(policy.get(k)) for k in ("label", "url", "credit")):
        image_hosts = {h for h in source.get("allowedImageHosts", []) if safe_host(h)}
        if image_hosts and not host_allowed(img_url, image_hosts):
            return None, None
        return img_url, clean(policy["credit"]) + " (" + clean(policy["label"]) + ")"
    return img_url, "Image via " + clean(source.get("name") or "publisher")


def source_bucket(source):
    bucket = source.get("bucket")
    return "journalism" if bucket == "reporting" else bucket


def fetch_candidates(source, today, known, first_run=False):
    result = {"id": source["id"], "name": source["name"], "feed": source["feed"],
              "status": "ok", "eligible": 0, "attempted": 0, "verified": 0, "excluded": {}}
    excludes = Counter()
    candidates = []
    bucket = source_bucket(source)
    hosts = hosts_for(source)
    try:
        if not hosts or bucket not in TARGET or source.get("accessReviewed") is False:
            raise Skip("source not configured or excluded by access review")
        feed_url, _, xml = http(source["feed"], hosts, maximum=1_600_000)
        posts = list(parse_feed(xml, feed_url))
        posts.sort(key=lambda p: p["publishedAt"], reverse=True)
        for post in posts:
            pub = local_date(post["publishedAt"])
            if not pub or pub > today or (today - pub).days > AGE_LIMITS[bucket]:
                excludes["outside publication window"] += 1
                continue
            if post["url"] in known["aliases"] or (
                    post["guid"] and source["id"] + ":" + post["guid"] in known["guids"]):
                continue
            result["eligible"] += 1
            if result["attempted"] >= (7 if first_run else 6):
                continue
            if not host_allowed(post["url"], hosts):
                excludes["unapproved article host"] += 1
                continue
            result["attempted"] += 1
            try:
                final_url, headers, html = http(post["requestURL"], hosts)
                final = normalize_url(final_url)
                if headers.get_content_type() not in {"text/html", "application/xhtml+xml"}:
                    raise Skip("not an HTML article")
                page, body = check_html(html, post["title"])
                canonical_url = normalize_url(urljoin(final_url, page.canonical), keep_path=True) if page.canonical else final_url
                canonical = normalize_url(canonical_url)
                if not canonical or not host_allowed(canonical, hosts) or EXTENSIONS.search(canonical):
                    raise Skip("unverified canonical URL")
                # Don't link to an unverified reshared, redirected or paywalled canonical.
                if canonical != final:
                    canonical_final, canonical_headers, canonical_html = http(canonical_url, hosts)
                    if canonical_headers.get_content_type() not in {"text/html", "application/xhtml+xml"}:
                        raise Skip("canonical destination is not an HTML article")
                    page, body = check_html(canonical_html, post["title"])
                    canonical_url = canonical_final
                    canonical = normalize_url(canonical_url)
                if canonical in known["aliases"] or final in known["aliases"]:
                    continue
                alias_set = sorted({post["url"], final, canonical})
                if any(set(c["aliases"]) & set(alias_set) for c in candidates):
                    continue
                archived = bool(source.get("archive") or source.get("archiveOnly") or bucket == "timeless")
                summary = derive_summary(post, body, source, page)
                location, stage = local_metadata(post, summary)
                image, image_credit = verified_image(page, canonical, source, post)
                author = clean(source.get("author") or post["author"] or page.meta.get("author") or source["name"])[:120]
                if "@" in author:
                    author = source["name"]
                format_ = clean(source.get("format") or source.get("kind") or ("Archive" if archived else "Journalism / commentary" if bucket == "journalism" else "Essay / commentary"))[:80]
                source_title = clean(source.get("name"))
                card = {
                    "id": preferred_id(canonical), "title": post["title"], "author": author, "source": source_title,
                    "category": source["category"], "kind": bucket, "format": format_, "archive": archived, "url": canonical_url,
                    "publishedAt": post["publishedAt"], "addedOn": today.isoformat(),
                    "expiresOn": (today + timedelta(days=3)).isoformat(),
                    "summary": summary, "why": why_read(bucket, archived, source, post),
                    "image": image, "imageCredit": image_credit,
                    "imageAlt": clean(page.meta.get("og:image:alt") or post["title"])[:180],
                    "edition": source.get("primaryEdition") or "main",
                    "articleType": article_type(source, post),
                    "readMinutes": max(1, min(60, round(len(tokens(body)) / 200) or 1)),
                    "topics": significant_topics(post, body),
                    "location": location, "stage": stage}
                candidates.append({"card": card, "bucket": bucket, "source": source["id"],
                                   "aliases": alias_set, "guid": source["id"] + ":" + post["guid"] if post["guid"] else "",
                                   "rank": min(len(tokens(body)), 650)})
                result["verified"] += 1
            except Skip as exc:
                excludes[str(exc)] += 1
    except Skip as exc:
        result["status"] = "source unavailable"
        excludes[str(exc)] += 1
    result["excluded"] = dict(excludes)
    return candidates, result


def verify_active(id_, card, source):
    """Recheck auto-curated articles. Preserve yesterday's proof through transitory errors."""
    if not source or source.get("accessReviewed") is False:
        return id_, True, "source no longer approved"
    try:
        final, headers, html = http(card["url"], hosts_for(source))
        if headers.get_content_type() not in {"text/html", "application/xhtml+xml"}:
            raise Skip("not an HTML article")
        check_html(html, card["title"])
        if normalize_url(final) != normalize_url(card["url"]):
            raise Skip("article link moved")
        return id_, False, ""
    except Skip as exc:
        why = str(exc)
        transient = bool(re.search(r"(?:request failed|HTTP (?:429|5\d\d))", why))
        return id_, not transient, why

def bibliographic_key(card):
    author = "".join(c for c in clean(card.get("author")).casefold() if c.isalnum())
    title = " ".join(t for t in tokens(card.get("title", "")) if len(t) > 2)
    if len(title) < 14 or not author:
        return ""
    return sha256((author + "/" + title).encode()).hexdigest()[:24]


def load_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def atomic_json(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def import_seeds(seed, today, history):
    result = []
    for item in seed.get("articles", []):
        card = dict(item)
        original_url = normalize_url(card.get("url"), keep_path=True)
        url = normalize_url(original_url)
        add_date = local_date(card.get("addedOn"))
        original_date = local_date(card.get("publishedAt"))
        if not (url and add_date and original_date and original_date <= add_date <= today):
            raise ValueError(f"seed missing a valid URL or date: {card.get('title')}")
        if not all(clean(card.get(k)) for k in ("author", "title", "category", "why", "summary", "kind")):
            raise ValueError(f"seed missing card fields: {card.get('title')}")
        requested_expiry = local_date(card.get("expiresOn"))
        expiry = requested_expiry if requested_expiry and add_date < requested_expiry <= add_date + timedelta(days=45) else add_date + timedelta(days=3)
        card.update(id=preferred_id(url), url=original_url, addedOn=add_date.isoformat(), expiresOn=expiry.isoformat())
        if not (normalize_url(card.get("image")) and clean(card.get("imageCredit"))):
            card["image"] = card["imageCredit"] = None
        seed_source = {"category": card.get("category"), "kind": card.get("kind"), "primaryEdition": card.get("edition")}
        card.setdefault("articleType", article_type(seed_source, card))
        card.setdefault("topics", significant_topics(card, card.get("summary", "") + " " + card.get("why", "")))
        location, stage = local_metadata(card, card.get("summary", ""))
        card.setdefault("location", location)
        card.setdefault("stage", stage)
        card.setdefault("readMinutes", max(1, round(len(tokens(card.get("summary", ""))) / 200) or 1))
        if card["id"] in history["seen"]:
            continue
        result.append({"card": card, "bucket": source_bucket({"bucket": card.get("bucket") or card.get("kind")}) if (card.get("bucket") or card.get("kind")) in {"reporting", *TARGET} else ("timeless" if card.get("archive") else "original"),
                       "source": card.get("source") or card.get("author"), "aliases": [url], "guid": "", "rank": 999, "manual": True})
    return result


def record(item, history):
    card = item["card"]
    history["seen"][card["id"]] = {
        "addedOn": card["addedOn"], "aliases": item["aliases"], "guid": item["guid"],
        "key": bibliographic_key(card), "bucket": item["bucket"], "source": item["source"],
        "manual": item.get("manual", False)}
    history["active"][card["id"]] = card


def get_known(history):
    return {"aliases": {url for meta in history["seen"].values() for url in meta["aliases"]},
            "guids": {meta["guid"] for meta in history["seen"].values() if meta.get("guid")},
            "keys": {meta["key"] for meta in history["seen"].values() if meta.get("key")}}



def normalized_title_key(title):
    return " ".join(sorted({t for t in tokens(title) if len(t) > 2 and t not in STOP}))

def title_similarity(left, right):
    a = {t for t in tokens(left) if len(t) > 2 and t not in STOP}
    b = {t for t in tokens(right) if len(t) > 2 and t not in STOP}
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)

def load_edition_registry(root, today):
    path = root / "data/edition-registry.json"
    registry = load_json(path, {"version": 1, "articles": {}})
    if registry.get("version") != 1 or not isinstance(registry.get("articles"), dict):
        registry = {"version": 1, "articles": {}}
    # Prune expired cross-edition assignments; each article has one primary home.
    for key, entry in list(registry["articles"].items()):
        expiry = local_date(entry.get("expiresOn"))
        if not expiry or expiry <= today:
            registry["articles"].pop(key)
    return registry

def save_edition_registry(root, registry, edition_id, active, today):
    # Replace this edition's assignments with its current active cards.
    registry["articles"] = {k: v for k, v in registry["articles"].items() if v.get("edition") != edition_id}
    for card in active:
        registry["articles"][card["id"]] = {
            "edition": edition_id,
            "url": normalize_url(card.get("url")),
            "title": card.get("title", ""),
            "titleKey": normalized_title_key(card.get("title", "")),
            "source": clean(card.get("source") or card.get("author")).casefold(),
            "addedOn": card.get("addedOn"),
            "expiresOn": card.get("expiresOn"),
        }
    atomic_json(root / "data/edition-registry.json", registry)

def assigned_elsewhere(card, source_name, registry, edition_id, today):
    """Cross-edition de-duplication: one primary home per article/story.

    Priority is set by build order and source assignment: Prospecting & Local
    Life, Faith & Recovery, Starting Over, and Practical Life claim their
    stories before Main. A later edition skips canonical-URL, normalized-title,
    and near-duplicate-title matches already active elsewhere, and skips a
    source already used by another edition today.
    """
    url = normalize_url(card.get("url"))
    title_key = normalized_title_key(card.get("title", ""))
    source_key = clean(source_name or card.get("source") or card.get("author")).casefold()
    for entry in registry.get("articles", {}).values():
        if entry.get("edition") == edition_id:
            continue
        if url and entry.get("url") == url:
            return True
        if title_key and entry.get("titleKey") == title_key:
            return True
        if title_similarity(card.get("title", ""), entry.get("title", "")) >= 0.82:
            return True
        if source_key and entry.get("source") == source_key and entry.get("addedOn") == today.isoformat():
            return True
    return False

def select_candidates(candidates, history, today, target=None, max_per_author=MAX_PER_AUTHOR, max_per_source=MAX_PER_SOURCE, max_per_category=MAX_PER_CATEGORY, registry=None, edition_id="main"):
    known = get_known(history)
    target = target or TARGET
    totals = Counter(meta.get("bucket") for meta in history["seen"].values() if meta["addedOn"] == today.isoformat())
    active_cards = list(history["active"].values())
    per_author = Counter(clean(card["author"]).casefold() for card in active_cards)
    per_source = Counter(clean(card.get("source") or card["author"]).casefold() for card in active_cards)
    per_category = Counter(clean(card.get("category")).casefold() for card in active_cards)
    def rank(item):
        published = local_date(item["card"]["publishedAt"])
        return (published.toordinal(), item["rank"], item["card"]["id"])
    ordered = sorted(candidates, key=rank, reverse=True)
    chosen = []
    chosen_ids = set()

    def add(item):
        key = bibliographic_key(item["card"])
        aliases = set(item["aliases"])
        author = clean(item["card"]["author"]).casefold()
        source_name = clean(item["card"].get("source") or item["card"]["author"]).casefold()
        category = clean(item["card"].get("category")).casefold()
        if (registry is not None and assigned_elsewhere(item["card"], item["card"].get("source"), registry, edition_id, today) or
                item["card"]["id"] in chosen_ids or aliases & known["aliases"] or
                item["guid"] and item["guid"] in known["guids"] or key and key in known["keys"] or
                per_author[author] >= max_per_author or per_source[source_name] >= max_per_source or
                (category and per_category[category] >= max_per_category) or sum(totals.values()) >= sum(target.values())):
            return
        chosen.append(item)
        chosen_ids.add(item["card"]["id"])
        known["aliases"].update(aliases)
        if item["guid"]:
            known["guids"].add(item["guid"])
        if key:
            known["keys"].add(key)
        totals[item["bucket"]] += 1
        per_author[author] += 1
        per_source[source_name] += 1
        if category:
            per_category[category] += 1

    for bucket, cap in target.items():
        for item in ordered:
            if totals[bucket] >= cap:
                break
            if item["bucket"] == bucket:
                add(item)
    # Recent qualified writing can fill unused slots; never pad with stale archived entries.
    for item in ordered:
        if item["bucket"] != "timeless":
            add(item)
    return chosen


def update(root, offline=False, now=None, *, sources=None, seed_file=None, ledger_file=None, output_file=None, qualifies=None, target=None, max_per_author=MAX_PER_AUTHOR, max_per_source=MAX_PER_SOURCE, max_per_category=MAX_PER_CATEGORY, edition_id="main"):
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(CENTRAL).date()
    history_path = ledger_file or root / "data/history.json"
    output = output_file or root / "public/data/feed.json"
    seed = load_json(seed_file or root / "data/seed.json", {})
    config = load_json(root / "sources.json", {"sources": []})
    configured_sources = config if isinstance(config, list) else config["sources"]
    if sources is not None:
        all_sources = sources
    else:
        # Main edition is Political & Religious. Sources assigned only to other
        # editions must not leak into Main; unassigned legacy sources remain eligible.
        all_sources = [s for s in configured_sources if not s.get("editions") or "main" in s.get("editions", [])]
    existed = output.exists()
    previous = load_json(output, {})
    history = load_json(history_path, {"version": 1, "seen": {}, "active": {}})
    if existed and not history_path.exists() and previous.get("articles"):
        raise ValueError("history.json is missing; restore it before regenerating the existing edition")
    if history.get("version") != 1 or not isinstance(history.get("seen"), dict) or not isinstance(history.get("active"), dict):
        raise ValueError("history.json does not match schema 1; restore it before generating")
    registry = load_edition_registry(root, today)
    for entry in import_seeds(seed, today, history):
        if not assigned_elsewhere(entry["card"], entry.get("source"), registry, edition_id, today):
            record(entry, history)
    for id_, card in list(history["active"].items()):
        expiry = local_date(card["expiresOn"])
        if not expiry or expiry <= today:
            history["active"].pop(id_)
    def is_substack(source):
        return any("substack.com" in str(source.get(k) or "").casefold() for k in ("feed", "website", "blog", "newsletter"))
    enabled = [s for s in all_sources if s.get("enabled") is True and s.get("accessReviewed") is True and s.get("feed") and not is_substack(s)]
    candidates = []
    health = []
    withdrawn = Counter()
    unconfirmed_active = Counter()
    if not offline:
        by_id = {item["id"]: item for item in enabled}
        async_checks = [(id_, card, by_id.get(history["seen"][id_]["source"]))
                        for id_, card in history["active"].items() if not history["seen"][id_].get("manual")]
        with ThreadPoolExecutor(max_workers=8) as verifier:
            for id_, hard, reason in verifier.map(lambda args: verify_active(*args), async_checks):
                if hard:
                    history["active"].pop(id_)
                    withdrawn[reason] += 1
                elif reason:
                    unconfirmed_active[reason] += 1
        with ThreadPoolExecutor(max_workers=8) as pool:
            known = get_known(history)
            args = ((s, today, known, not existed) for s in enabled)
            for list_, info in pool.map(lambda a: fetch_candidates(*a), args):
                candidates += list_
                health.append(info)
        for item in select_candidates([i for i in candidates if qualifies is None or qualifies(i["card"])], history, today, target=target, max_per_author=max_per_author, max_per_source=max_per_source, max_per_category=max_per_category, registry=registry, edition_id=edition_id):
            record(item, history)
    else:
        health = previous.get("health", {}).get("sources", [])
    active = sorted(history["active"].values(), key=lambda a: (a["addedOn"], a["publishedAt"], a["id"]), reverse=True)
    save_edition_registry(root, registry, edition_id, active, today)
    reflection = seed.get("reflection")
    reflection_date = (reflection.get("date") or reflection.get("editionDate")) if isinstance(reflection, dict) else None
    if reflection_date != today.isoformat():
        reflection = None
    online_ok = any(x["status"] == "ok" for x in health) and not offline
    if online_ok:
        updated_at = now.astimezone(timezone.utc).isoformat()
    else:
        verified = seed.get("verifiedAt")
        timestamps = [publication(x) for x in (previous.get("updatedAt"), verified)]
        updated_at = max(filter(None, timestamps), default=None)
    # This timestamp is the time of the last successful publisher pass or human-verified seed, not this job attempt.
    out = {
        "version": 1, "timezone": CENTRAL.key, "updatedAt": updated_at,
        "editionDate": today.isoformat(), "reflection": reflection, "articles": active,
        "health": {
            "mode": "seed-only" if offline else "online",
            "lastAttemptAt": (previous.get("health", {}).get("lastAttemptAt") if offline else now.astimezone(timezone.utc).isoformat()),
            "sourceCount": len(all_sources), "enabledSources": len(enabled),
            "failedSources": sum(s["status"] != "ok" for s in health),
            "activeArticles": len(active), "newToday": sum(a["addedOn"] == today.isoformat() for a in active),
            "sources": health, "withdrawn": dict(withdrawn), "unconfirmedActive": dict(unconfirmed_active),
            "status": "offline" if offline else "ok" if online_ok else "no feeds verified",
        },
    }
    # Preserve the permanent seen ledger before writing a derivative public file.
    atomic_json(history_path, history)
    atomic_json(output, out)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--offline", action="store_true", help="Import verified editorial seed and prune active feed without network.")
    p.add_argument("--now", help="Test with an ISO-8601 clock value that includes a timezone.")
    args = p.parse_args()
    now = datetime.fromisoformat(args.now.replace("Z", "+00:00")) if args.now else None
    if now and now.tzinfo is None:
        p.error("--now must include a timezone")
    feed = update(args.root, offline=args.offline, now=now)
    h = feed["health"]
    print(f"{feed['editionDate']}: {h['newToday']} new, {h['activeArticles']} active; {h['status']}; "
          f"{h['failedSources']} source failure(s) among {h['enabledSources']} enabled.")
    for item in h["sources"]:
        if item["status"] != "ok":
            print(f"  {item['id']}: {item['excluded']}", file=sys.stderr)
    if not args.offline and h["status"] != "ok":
        print("::warning::No configured public RSS feed could be verified; preserved the verified timestamp and seed.", file=sys.stderr)


if __name__ == "__main__":
    main()
