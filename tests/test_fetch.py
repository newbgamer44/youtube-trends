import json, sys, unittest, urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fetch

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
RSS = b"""<rss xmlns:ht="https://trends.google.com/trending/rss"><channel><item><title>big game</title>
<ht:approx_traffic>500+</ht:approx_traffic><ht:news_item><ht:news_item_title>News</ht:news_item_title>
<ht:news_item_url>https://example.com/a</ht:news_item_url></ht:news_item></item></channel></rss>"""


def video(i, views, hours_old=2, cat="20"):
    return {"id": i, "snippet": {"title": i, "channelTitle": "c", "categoryId": cat,
            "publishedAt": fetch.stamp(NOW - timedelta(hours=hours_old))},
            "statistics": {"viewCount": str(views)}, "contentDetails": {"duration": "PT1M5S"}}


class Fake:
    def __init__(self, videos, fail=()):
        self.videos, self.fail, self.calls = {v["id"]: v for v in videos}, fail, []

    def __call__(self, url):
        u = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        kind = "trends" if "trends" in u.netloc else "search" if u.path.endswith("search") else "chart" if "chart" in q else "stats"
        self.calls.append(kind)
        if kind in self.fail:
            raise OSError("boom")
        if kind == "trends":
            return RSS
        if kind == "search":
            return json.dumps({"items": [{"id": {"videoId": i}} for i in self.videos]}).encode()
        if kind == "chart":
            return json.dumps({"items": []}).encode()
        return json.dumps({"items": [self.videos[i] for i in q["id"].split(",") if i in self.videos]}).encode()


class BuildTests(unittest.TestCase):
    def test_ranks_videos_niches_and_searches(self):
        d = fetch.build(NOW, None, Fake([video("a", 10), video("b", 90, cat="10"), video("old", 999, hours_old=30)]), "k")
        self.assertEqual([v["id"] for v in d["videos"]], ["b", "a"])
        self.assertEqual(d["niches"][0], {"niche": "Music", "views": 90, "videos": 1})
        self.assertEqual(d["searches"][0]["term"], "big game")
        self.assertEqual(d["searches"][0]["traffic"], "500+")
        self.assertEqual(d["videos"][0]["seconds"], 65)
        self.assertEqual(d["errors"], [])

    def test_search_waits_15_minutes_and_views_per_hour(self):
        first = fetch.build(NOW, None, Fake([video("a", 100)]), "k")
        soon = Fake([video("a", 200)])
        d = fetch.build(NOW + timedelta(minutes=5), first, soon, "k")
        self.assertNotIn("search", soon.calls)
        self.assertEqual(d["videos"][0]["per_hour"], 1200)
        later = Fake([video("a", 200)])
        fetch.build(NOW + timedelta(minutes=15), d, later, "k")
        self.assertIn("search", later.calls)

    def test_failures_keep_last_data(self):
        first = fetch.build(NOW, None, Fake([video("a", 100)]), "k")
        bad = Fake([video("a", 100)], fail=("search", "stats", "trends"))
        d = fetch.build(NOW + timedelta(minutes=20), first, bad, "k")
        self.assertEqual(d["videos"], first["videos"])
        self.assertEqual(d["searches"], first["searches"])
        self.assertEqual(d["searched_at"], fetch.stamp(NOW + timedelta(minutes=20)))
        self.assertEqual(len(d["errors"]), 3)


if __name__ == "__main__":
    unittest.main()
