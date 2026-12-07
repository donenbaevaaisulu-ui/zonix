"""Shared georeferenced pilot locations for the map, QR codes and assistant."""
import gzip
import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

@lru_cache(maxsize=1)
def map_data():
    with gzip.open(Path(__file__).with_name("almaty-map.json.gz"),"rt",encoding="utf8") as f:
        return json.load(f)

def point(sid):
    return map_data()["pois"][sid-1]

def osm_link(sid):
    p=point(sid)
    lat,lon=f"{p['lat']:.6f}",f"{p['lon']:.6f}"
    return f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=18/{lat}/{lon}"

def resolve_code(text):
    text=text.strip()
    match=re.fullmatch(r"BX-(\d{2})",text,flags=re.I)
    if match and 1<=int(match.group(1))<=len(map_data()["pois"]):return int(match.group(1))
    try:
        url=urlsplit(text)
        if url.scheme=="http" and url.port==8765 and not url.query and not url.fragment:
            match=re.fullmatch(r"/b/BX-(0[1-8])",url.path)
            if match:return int(match.group(1))
        if url.scheme!="https" or url.netloc not in ("www.openstreetmap.org","openstreetmap.org"):return None
        q=parse_qs(url.query)
        lat,lon=float(q["mlat"][0]),float(q["mlon"][0])
    except (ValueError,KeyError,IndexError):return None
    for i,p in enumerate(map_data()["pois"],1):
        if abs(lat-p["lat"])<0.000015 and abs(lon-p["lon"])<0.000015:return i
    return None
