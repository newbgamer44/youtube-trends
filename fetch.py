"""Builds site/data.json for the live page. Standard library only.

Needs YT_API_KEY. PREVIOUS_URL (optional) is the last published data.json, used
so the expensive search runs at most every 15 minutes and views/hour can be shown.
"""
import json, os, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

API = "https://www.googleapis.com/youtube/v3/"
TRENDS = "https://trends.google.com/trending/rss?geo="
REGION = os.environ.get("REGION", "US")
SEARCH_EVERY = timedelta(minutes=15)   # at most 96 searches a day; the free limit is 100
CATEGORIES = {
    "1": "Film & Animation", "2": "Cars & Vehicles", "10": "Music", "15": "Pets & Animals",
    "17": "Sports", "19": "Travel & Events", "20": "Gaming", "22": "People & Blogs",
    "23": "Comedy", "24": "Entertainment", "25": "News & Politics", "26": "How-to & Style",
    "27": "Education", "28": "Science & Tech", "29": "Nonprofits & Activism",
}


def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "trends-page/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def parse_time(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def stamp(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def seconds(duration):
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", duration or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def youtube(get, key, method, **params):
    params["key"] = key
    return json.loads(get(API + method + "?" + urllib.parse.urlencode(params)))


def parse_trends(xml):
    ns = {"ht": "https://trends.google.com/trending/rss"}
    out = []
    for item in ET.fromstring(xml).findall("./channel/item"):
        title = item.findtext("title", "").strip()
        if not title:
            continue
        news = item.find("ht:news_item", ns)
        out.append({
            "term": title,
            "traffic": item.findtext("ht:approx_traffic", "", ns),
            "news": news.findtext("ht:news_item_title", "", ns) if news is not None else "",
            "url": news.findtext("ht:news_item_url", "", ns) if news is not None else "",
        })
    return out[:20]


def build(now, previous, get, key):
    previous = previous or {}
    errors = []
    old = {v["id"]: v for v in previous.get("videos", [])}
    ids = list(old)
    searched = previous.get("searched_at")

    if not searched or now - parse_time(searched) >= SEARCH_EVERY:
        # Count the attempt even if it fails, so errors cannot use up the daily limit.
        searched = stamp(now)
        try:
            found = youtube(get, key, "search", part="id", type="video", order="viewCount",
                            publishedAfter=stamp(now - timedelta(hours=24)), maxResults=50,
                            regionCode=REGION, relevanceLanguage="en")
            ids = [i["id"]["videoId"] for i in found.get("items", [])] + ids
        except Exception as e:
            errors.append("search: " + type(e).__name__)

    try:
        chart = youtube(get, key, "videos", part="id", chart="mostPopular",
                        regionCode=REGION, maxResults=50)
        ids = [i["id"] for i in chart.get("items", [])] + ids
    except Exception as e:
        errors.append("chart: " + type(e).__name__)

    ids = list(dict.fromkeys(ids))
    prev_time = parse_time(previous["updated_at"]) if previous.get("updated_at") else None
    videos = []
    try:
        for n in range(0, len(ids), 50):
            page = youtube(get, key, "videos", part="snippet,statistics,contentDetails",
                           id=",".join(ids[n:n + 50]), maxResults=50)
            for item in page.get("items", []):
                sn = item["snippet"]
                if now - parse_time(sn["publishedAt"]) > timedelta(hours=24):
                    continue
                views = int(item.get("statistics", {}).get("viewCount", 0))
                per_hour = None
                before = old.get(item["id"])
                if before and prev_time and now > prev_time:
                    hours = (now - prev_time).total_seconds() / 3600
                    per_hour = max(0, round((views - before["views"]) / hours))
                videos.append({
                    "id": item["id"], "title": sn["title"], "channel": sn["channelTitle"],
                    "niche": CATEGORIES.get(sn.get("categoryId"), "Other"),
                    "published": sn["publishedAt"], "views": views, "per_hour": per_hour,
                    "seconds": seconds(item.get("contentDetails", {}).get("duration")),
                })
    except Exception as e:
        errors.append("stats: " + type(e).__name__)
        videos = previous.get("videos", [])
    videos.sort(key=lambda v: -v["views"])
    videos = videos[:150]

    totals = {}
    for v in videos:
        t = totals.setdefault(v["niche"], {"niche": v["niche"], "views": 0, "videos": 0})
        t["views"] += v["views"]
        t["videos"] += 1
    niches = sorted(totals.values(), key=lambda t: -t["views"])

    try:
        searches = parse_trends(get(TRENDS + REGION))
        searches_at = stamp(now)
    except Exception as e:
        errors.append("searches: " + type(e).__name__)
        searches = previous.get("searches", [])
        searches_at = previous.get("searches_at")

    return {"updated_at": stamp(now), "searched_at": searched, "searches_at": searches_at,
            "region": REGION, "videos": videos, "niches": niches,
            "searches": searches, "errors": errors}


def main():
    key = os.environ.get("YT_API_KEY")
    if not key:
        sys.exit("YT_API_KEY is not set. Add it as a repository secret.")
    previous = None
    if os.environ.get("PREVIOUS_URL"):
        try:
            previous = json.loads(http_get(os.environ["PREVIOUS_URL"]))
        except Exception:
            pass  # first run: nothing published yet
    data = build(datetime.now(timezone.utc), previous, http_get, key)
    if data["errors"]:
        print("Problems:", ", ".join(data["errors"]))
    if not data["videos"] and not data["searches"]:
        sys.exit("Nothing fetched; keeping the last published page.")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "site", "data.json"), "w") as f:
        json.dump(data, f)
    print(len(data["videos"]), "videos,", len(data["searches"]), "searches")


if __name__ == "__main__":
    main()
