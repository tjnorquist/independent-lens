"""Pipeline tests use deterministic publisher responses, never the public Internet."""
from datetime import date, datetime, timezone
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

import update_feed as f

PUB = "https://magazine.org"
HEAD = Message()
HEAD["Content-Type"] = "text/html; charset=utf-8"
WHEN = datetime.fromisoformat("2026-11-26T12:00:00+00:00")
SOURCE = {
    "id": "test", "name": "Publisher", "website": PUB, "feed": PUB + "/rss/",
    "category": "The Art of Living", "bucket": "original", "enabled": True, "accessReviewed": True,
}
PARAGRAPHS = [
    ("Cultivating patience takes practical attention: choose a quieter schedule, observe ordinary routines, "
     "and notice what other people do without recognition. Endurance and kindness deserve more attention. "),
    ("Patience matters in household routines and shared responsibilities. Endurance is a practice of listening rather "
     "than forcing a conversation. Kindness is measured in choices often unseen. Changing expectations can help. "),
    ("Take these lessons outside the household, encourage attention in unexpected places, and learn to notice "
     "what others need. Kindness and patience can change the texture of ordinary routines and everyday life. "),
]


def page(title="Practical lessons about kindness", metadata="", notice="", body=None, canonical=""):
    head = f'<title>{title}</title><meta property="og:type" content="article">{metadata}'
    if canonical:
        head += f'<link rel="canonical" href="{canonical}">'
    paragraphs = f"".join(f'<p>{p}</p>' for p in PARAGRAPHS * 2 + [p + " A further point." for p in PARAGRAPHS])
    return f'<html><head>{head}</head><body><main><article><h1>{title}</h1>{paragraphs if body is None else body}{notice}</article></main></body></html>'


def feed(title="Practical lessons about kindness", path="/article/"):
    return f'''<?xml version="1.0"?>
    <rss version="2.0"><channel><title>Archive</title><item><title>{title}</title>
    <link>{PUB}{path}?utm_source=feed</link><guid>42</guid>
    <pubDate>Thu, 26 Nov 2026 06:00:00 +0000</pubDate>
    <description>Long publisher excerpt only for testing.</description>
    </item></channel></rss>'''


class Tests(unittest.TestCase):
    def test_normalize_tracking_only_and_https(self):
        self.assertEqual(f.normalize_url("https://MAGAZINE.org/A/?x=2&utm_medium=a&y=#x"), PUB + "/A?x=2&y=")
        self.assertEqual(f.normalize_url("https://MAGAZINE.org/A/", keep_path=True), PUB + "/A/")
        for url in ("http://magazine.org/post", "https://localhost/a", "https://10.0.0.1/a",
                    "https://someone@magazine.org/a", "https://magazine.org:444/a"):
            self.assertEqual(f.normalize_url(url), "")

    def test_robots_path_and_allow_tie(self):
        r = f.Robots("""User-agent: *
Disallow: /preview*
Disallow: /private$
Allow: /preview/open
Disallow: /%73ignin
Crawl-delay: 2""")
        self.assertFalse(r.can_fetch(PUB + "/preview-slug"))
        self.assertFalse(r.can_fetch(PUB + "/private"))
        self.assertTrue(r.can_fetch(PUB + "/private-lesson"))
        self.assertTrue(r.can_fetch(PUB + "/preview/open"))
        self.assertFalse(r.can_fetch(PUB + "/signin"))
        self.assertEqual(r.delay, 2)

    def test_rss_atom_date_and_original_url(self):
        a = list(f.parse_feed(feed(), SOURCE["feed"]))[0]
        self.assertEqual(a["url"], PUB + "/article")
        self.assertEqual(a["requestURL"], PUB + "/article/")
        self.assertEqual(f.local_date(a["publishedAt"]), date(2026, 11, 26))
        atom = '''<feed xmlns="http://www.w3.org/2005/Atom">
          <entry><title>Written essay</title><id>essay-7</id>
          <published>2026-11-26T05:59:00Z</published><updated>2026-11-28T06:00:00Z</updated>
          <link rel="alternate" href="/written-essay/"/></entry>
        </feed>'''
        b = list(f.parse_feed(atom, SOURCE["feed"]))[0]
        self.assertEqual(f.local_date(b["publishedAt"]), date(2026, 11, 25))
        self.assertEqual(b["url"], PUB + "/written-essay")
        self.assertEqual(list(f.parse_feed(feed().replace("</item>", '<enclosure type="audio/mpeg"/></item>'), SOURCE["feed"])), [])
        with self.assertRaises(f.Skip):
            list(f.parse_feed("<!DOCTYPE rss><rss/>", SOURCE["feed"]))

    def test_fail_closed_gates_empty_and_wrong_page(self):
        for html in [
            page(notice="<p>Sign in to continue reading.</p>"),
            page(notice='<div class="paywall">Member access</div>'),
            page(metadata='<script type="application/ld+json">{"@type":"NewsArticle","isAccessibleForFree":false}</script>'),
            page(metadata='<meta name="content_tier" content="premium">'),
            page(body="<p>Read the rest after the break.</p>"),
            page("Completely unrelated horticultural methods"),
        ]:
            with self.assertRaises(f.Skip):
                f.check_html(html, "Practical lessons about kindness")
        _, body = f.check_html(page(), "Practical lessons about kindness")
        self.assertIn("patience", body)

    def test_card_description_and_sharing_thumbnail(self):
        parser, body = f.check_html(page(metadata='<meta property="og:image" content="/example.jpg">'
            '<meta name="description" content="A practical look at patience in ordinary routines. '
            'It shows how endurance and kindness change household life over time.">'),
            "Practical lessons about kindness")
        image, credit = f.verified_image(parser, PUB + "/article", SOURCE)
        self.assertEqual(image, PUB + "/example.jpg")
        self.assertIn("Publisher", credit)
        self.assertEqual(f.verified_image(parser, PUB + "/article", {**SOURCE, "imagePolicy": "none"}), (None, None))
        result = f.derive_summary({"title": "Practical lessons about kindness", "description": ""}, body, SOURCE, parser)
        self.assertIn("patience in ordinary routines", result)
        self.assertGreaterEqual(len(f.sentences(result)), 2)
        self.assertNotIn("Topics in the article:", result)

    def test_nosnippet_and_feed_media(self):
        parser, body = f.check_html(page(metadata='<meta name="robots" content="nosnippet">'),
                                    "Practical lessons about kindness")
        result = f.derive_summary({"title": "Practical lessons about kindness",
                                   "description": "Publisher text that must stay out."}, body, SOURCE, parser)
        self.assertNotIn("must stay out", result)
        item = list(f.parse_feed(feed().replace("</item>",
            '<media:thumbnail xmlns:media="http://search.yahoo.com/mrss/" url="/thumb.jpg"/>'
            '<category>Habits</category></item>'), SOURCE["feed"]))[0]
        self.assertEqual(item["image"], PUB + "/thumb.jpg")
        self.assertEqual(item["categories"], ["Habits"])

    def test_full_pipeline_one_story_expiration_dedup_and_withdrawal(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            f.atomic_json(root / "sources.json", {"sources": [SOURCE]})
            def response(url, *args, **kwargs):
                if url == SOURCE["feed"]:
                    return url, HEAD, feed()
                elif url == PUB + "/article/":
                    return url, HEAD, page()
                raise AssertionError("unexpected URL: " + url)
            with patch.object(f, "http", side_effect=response):
                first = f.update(root, now=WHEN)
                self.assertEqual(len(first["articles"]), 1)
                story = first["articles"][0]
                self.assertEqual(story["url"], PUB + "/article/")
                self.assertEqual(story["expiresOn"], "2026-11-29")
                self.assertEqual(story["addedOn"], "2026-11-26")
                for day in (27, 28):
                    d = f.update(root, now=WHEN.replace(day=day))
                    self.assertEqual(d["articles"][0]["id"], story["id"])
                    self.assertEqual(d["health"]["newToday"], 0)
                last = f.update(root, now=WHEN.replace(day=29))
                self.assertEqual(last["articles"], [])
                self.assertIn(story["id"], f.load_json(root / "data/history.json", {})["seen"])
                self.assertEqual(f.update(root, now=WHEN.replace(day=30))["articles"], [])
            with TemporaryDirectory() as second:
                root = Path(second)
                f.atomic_json(root / "sources.json", {"sources": [SOURCE]})
                with patch.object(f, "http", side_effect=response):
                    f.update(root, now=WHEN)
                def new_wall(url, *args, **kwargs):
                    if url == PUB + "/article/":
                        return url, HEAD, page(notice="<p>Sign in to continue reading.</p>")
                    return response(url, *args, **kwargs)
                with patch.object(f, "http", side_effect=new_wall):
                    after = f.update(root, now=WHEN.replace(day=27))
                    self.assertEqual(after["articles"], [])
                    self.assertEqual(after["health"]["withdrawn"], {"possible paywall or registration gate": 1})

    def test_expected_freshness_and_missing_ledger(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            a = {"url": PUB + "/example/", "addedOn": "2026-11-26", "publishedAt": "2026-11-24",
                 "author": "An Author", "title": "Example essay", "category": "The Art of Living",
                 "summary": "Summary.", "why": "Why.", "kind": "original"}
            f.atomic_json(root / "data/seed.json", {"articles": [a], "verifiedAt": WHEN.isoformat(),
                                                 "reflection": {"date": "2026-11-26", "text": "A thought"}})
            out = f.update(root, offline=True, now=WHEN)
            self.assertEqual(out["updatedAt"], WHEN.isoformat())
            self.assertEqual(out["reflection"]["text"], "A thought")
            new = f.update(root, offline=True, now=WHEN.replace(day=27))
            self.assertEqual(new["updatedAt"], WHEN.isoformat())
            self.assertIsNone(new["reflection"])
            (root / "data/history.json").unlink()
            with self.assertRaises(ValueError):
                f.update(root, offline=True, now=WHEN)

    def test_cross_edition_dedupe_and_caps(self):
        today = date(2026, 12, 23)
        registry = {"version": 1, "articles": {"x": {
            "edition": "prospecting-local-life", "url": "https://example.org/story",
            "title": "New gallery opens in Waukegan", "titleKey": f.normalized_title_key("New gallery opens in Waukegan"),
            "source": "local paper", "addedOn": "2026-12-23", "expiresOn": "2026-12-26"}}}
        card = {"id": "y", "title": "Waukegan new gallery opens", "author": "A", "source": "Other",
                "category": "Politics", "url": "https://example.org/other?utm_source=x", "publishedAt": "2026-12-23", "addedOn": "2026-12-23"}
        self.assertTrue(f.assigned_elsewhere(card, card["source"], registry, "main", today))
        same_source = dict(card, title="Different headline entirely", source="Local Paper")
        self.assertTrue(f.assigned_elsewhere(same_source, same_source["source"], registry, "main", today))

    def test_substack_never_enabled(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = dict(SOURCE, feed="https://example.substack.com/feed", website="https://example.substack.com/")
            f.atomic_json(root / "sources.json", {"sources": [source]})
            out = f.update(root, offline=True, now=WHEN)
            self.assertEqual(out["health"]["enabledSources"], 0)


if __name__ == "__main__":
    unittest.main()
