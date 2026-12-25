"""Generate identical, offline previews from shared confirmed video IDs."""
import argparse
import html
import json
import random
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from beatbridge.curation_facets import facets

DEFAULT_DB = Path("data/cache/curation-dev/inventory-20261225.sqlite3")
PROFILES = ("ksajid505", "nastygamer")
THEMES = (
    ("Music of Asia", {"Music of Asia"}),
    ("Rock", {"Rock music"}),
    ("Soul and R&B", {"Soul music", "Rhythm and blues"}),
    ("Electronic", {"Electronic music"}),
    ("Hip-hop", {"Hip hop music"}),
    ("Mixed rediscovery", set()),
)


def load_profile(db, profile, now):
    sql = """SELECT m.video_id,d.classification,d.observed_at,d.metadata_json
    FROM members m JOIN metadata d ON m.profile=d.profile AND m.video_id=d.video_id
    WHERE m.profile=? AND m.rating='like'"""
    return {i:facets({"id":i,"classification":c,"observed_at":t,"metadata":json.loads(m)},now)
            for i,c,t,m in db.execute(sql,(profile,))}


def shared_pool(first, second):
    return [first[i] for i in sorted(set(first)&set(second))
            if first[i]["explicit_video_label_candidate"] and second[i]["explicit_video_label_candidate"]]


def pick(records, topics, used, seed=42, size=20):
    if not 1 <= size <= 20:
        raise ValueError("Mix size must be 1..20")
    # Topic labels overlap: they are provider-supplied, not asserted subgenres.
    pool = [r for r in records if r["id"] not in used and r["explicit_video_label_candidate"]
            and (not topics or topics.intersection(r["provider_topics"]))]
    random.Random(seed).shuffle(pool)
    count = Counter()
    result = []
    for r in pool:
        channel = r["channel_title"] or r["id"]
        if count[channel] >= 2:
            continue
        result.append(r)
        count[channel] += 1
        if len(result) == size:
            break
    return result


def generate(records, previous=(), size=20, seed=42):
    used = set(previous)
    mixes = {}
    for n,(name,topics) in enumerate(THEMES):
        chosen = pick(records,topics,used,seed+n,size)
        used.update(r["id"] for r in chosen)
        mixes[name] = chosen
    return mixes


def render(path, mixes, timestamp):
    e = html.escape
    s = ['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BeatBridge · Video-first mixes</title><style>body{font:16px system-ui;background:#10171c;color:#e7eee9;padding:32px;margin:0}main{max-width:980px;margin:auto}h1{font-size:38px;line-height:1.2}h2{color:#b8e3d3}section{padding:22px;border:1px solid #34494d;border-radius:15px;margin:18px 0;background:#19272d}small{display:block;color:#aebfc1;margin-top:3px}li{padding:10px 0;border-bottom:1px solid #33474c}a{color:#e5f6ff;text-decoration:none}a:hover{text-decoration:underline}p{color:#bdd0cf;line-height:1.5}.tag{background:#c0e4bc;color:#172620;font-size:12px;padding:3px 8px;border-radius:10px}</style><main><h1>BeatBridge / video-first mixes</h1><p>One set of identical previews for both accounts. All candidates are confirmed shared likes with explicit video wording in their titles. Actual video type and current playback availability have not been watched or verified. No playlists published, no likes edited.</p><p>Provider topics are not precise subgenres: Music of Asia is not synonymous with Bollywood. Generated '+e(timestamp)+' · Offline.</p>']
    for name,rows in mixes.items():
        s.append('<section><h2>'+e(name)+' · '+str(len(rows))+' tracks</h2><ol>')
        for r in rows:
            url='https://www.youtube.com/watch?v='+quote(r["id"],safe="")
            seconds=int(r["duration_seconds"])
            s.append('<li><a target="_blank" rel="noopener noreferrer" href="'+e(url,quote=True)+'">'+e(r["title"])+'</a> <span class="tag">Video title label</span><small>'+e(r["channel_title"])+' · '+str(seconds//60)+':'+str(seconds%60).zfill(2)+' · '+e(", ".join(r["provider_topics"]))+'</small></li>')
        s.append('</ol></section>')
    s.append('</main></html>')
    path.write_text("".join(s),encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=DEFAULT_DB)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--previous",type=Path)
    parser.add_argument("--size",type=int,default=20)
    parser.add_argument("--seed",type=int,default=42)
    args=parser.parse_args()
    previous=[]
    if args.previous:
        raw=json.loads(args.previous.read_text(encoding="utf-8"))
        if "profiles" in raw:
            previous=[r["id"] for p in raw["profiles"].values() for mix in p.values() for r in mix]
        else:
            previous=[r["id"] for mix in raw.get("mixes",{}).values() for r in mix]
    now=datetime.now(timezone.utc)
    db=sqlite3.connect(args.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        first,second=(load_profile(db,p,now) for p in PROFILES)
    finally:
        db.close()
    pool=shared_pool(first,second)
    mixes=generate(pool,previous,args.size,args.seed)
    args.out.mkdir(parents=True,exist_ok=False)
    payload={"generated_at":now.isoformat(),"profiles":list(PROFILES),"mode":"offline-only",
             "shared_eligible":len(pool),"mixes":mixes,"previous_preview_excluded_count":len(set(previous))}
    (args.out/"previews.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    render(args.out/"review.html",mixes,now.isoformat())
    print("Shared eligible:",len(pool))
    for name,rows in mixes.items():
        print(name,len(rows),round(sum(r["duration_seconds"] for r in rows)/60,1),"minutes")
    print("Review:",args.out/"review.html")
    return 0 if all(len(v)==args.size for v in mixes.values()) else 2


if __name__=="__main__":
    raise SystemExit(main())
