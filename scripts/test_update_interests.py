import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from update_feed import atomic_json, load_json
from update_interests import matcher, run


class InterestTests(unittest.TestCase):
    def test_rules(self):
        card = {"author": "Seth Godin", "title": "Creative art", "category": "Through the Artist's Eyes"}
        check = matcher({"topics": ["Through the Artist’s Eyes"], "include": ["art"], "exclude": ["podcast"]})
        self.assertTrue(check(card))
        self.assertFalse(check(dict(card, title="Creative cart")))
        self.assertFalse(check(dict(card, title="Creative art podcast")))

    def test_independent_editions_deduplication_and_expiry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            atomic_json(root / "data/interest-feeds.json", {"feeds": [{"id": "studio", "name": "Studio Notes"}]})
            atomic_json(root / "data/interest-editions/studio.json", {"verifiedAt":"2026-11-26T13:05:00Z", "articles": [
                {"title": "The studio", "author": "Test Author", "category":"The Art of Living", "publishedAt":"2026-11-25",
                 "addedOn":"2026-11-26","summary":"About a studio.","why":"A concrete example.","kind":"original","url":"https://example.org/studio"}]})
            run(root, offline=True, now=datetime.fromisoformat("2026-11-26T14:00:00+00:00"))
            entry=root / "public/data/interests/studio.json"
            self.assertEqual(len(load_json(entry, {})["articles"]),1)
            self.assertFalse((root / "public/data/feed.json").exists())
            self.assertEqual(load_json(root / "public/data/interests/index.json", {})["feeds"][0]["name"],"Studio Notes")
            run(root, offline=True, now=datetime.fromisoformat("2026-11-29T14:00:00+00:00"))
            self.assertEqual(load_json(entry, {})["articles"],[])
            self.assertEqual(len(load_json(root / "data/interest-history/studio.json", {})["seen"]),1)
