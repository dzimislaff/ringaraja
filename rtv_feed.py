#!/usr/bin/env python3
"""Build a podcast RSS feed for an RTV SLO radio show. Standard library only."""
import json
import os
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime

API = "https://api.rtvslo.si/ava"
CLIENT_ID = "82013fb3a531d5414f478747c1aca622"
SHOW_ID = os.environ.get("SHOW_ID", "2737245")
LIMIT = int(os.environ.get("LIMIT", "25"))  # Yoto takes at most 25
OUT = os.environ.get("OUT", "feed.xml")
IMAGE = "https://img.rtvcdn.si/_up/ava/ava_misc/show_logos/RR__gen_slika.jpg"
PAGE = f"https://365.rtvslo.si/podkasti/radijski-ringaraja/{SHOW_ID}"
ITUNES = "http://www.itunes.com/dtds/podcast-1.0.dtd"


def api(path, **params):
    query = urllib.parse.urlencode({"client_id": CLIENT_ID, **params})
    req = urllib.request.Request(f"{API}/{path}?{query}", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["response"]


def mp3_for(rec_id):
    jwt = api(f"getRecordingDrm/{rec_id}")["jwt"]
    files = api(f"getMedia/{rec_id}", jwt=jwt).get("mediaFiles") or []
    mp3 = [f for f in files
           if f.get("mediaType") == "MP3" and (f.get("streams") or {}).get("https")]
    if not mp3:
        raise ValueError("no MP3 stream")
    return max(mp3, key=lambda f: f.get("bitrate") or 0)


def pub_date(rec):
    raw = rec.get("broadcastDate") or rec.get("date") or ""
    try:
        d = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return format_datetime(d if d.tzinfo else d.replace(tzinfo=timezone.utc))


def sub(parent, tag, text=None, **attrs):
    e = ET.SubElement(parent, tag, attrs)
    e.text = text
    return e


def main():
    found = api("getSearch", q="", showId=SHOW_ID, sort="date", order="desc",
                pageSize=LIMIT, pageNumber=0).get("recordings") or []

    ET.register_namespace("itunes", ITUNES)
    rss = ET.Element("rss", version="2.0")
    ch = sub(rss, "channel")
    sub(ch, "title", "Radijski ringaraja")
    sub(ch, "link", PAGE)
    sub(ch, "description", "Otroška oddaja Radia Prvi (RTV SLO).")
    sub(ch, "language", "sl")
    sub(ch, f"{{{ITUNES}}}image", href=IMAGE)

    count = 0
    for rec in found[:LIMIT]:
        try:
            media = mp3_for(rec["id"])
        except Exception as exc:
            print(f"skip {rec.get('id')}: {exc}", file=sys.stderr)
            continue
        size = int(media.get("filesize") or 0)
        item = sub(ch, "item")
        sub(item, "title", rec.get("title") or str(rec["id"]))
        sub(item, "guid", f"rtvslo-{rec['id']}", isPermaLink="false")
        if date := pub_date(rec):
            sub(item, "pubDate", date)
        sub(item, "enclosure", url=media["streams"]["https"],
            length=str(size), type="audio/mpeg")
        count += 1
        print(f"{rec['id']}  {size / 1e6:6.1f} MB  {rec.get('title')}")

    if not count:
        sys.exit("no episodes resolved; keeping the old feed")
    ET.indent(rss)
    ET.ElementTree(rss).write(OUT, encoding="utf-8", xml_declaration=True)
    print(f"wrote {count} episodes to {OUT}")


if __name__ == "__main__":
    main()
