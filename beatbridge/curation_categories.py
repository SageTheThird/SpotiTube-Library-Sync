"""Offline, lossless category index over the read-only BeatBridge catalog."""
import argparse
import html
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

from beatbridge.curation_facets import facets

DEFAULT_DB = Path("data/cache/curation-dev/inventory-20261225.sqlite3")
# Literal publisher-title text matches, NOT inferred language, origin or genre.
TITLE_TERMS = ("Bollywood", "Hindi", "Punjabi", "Urdu", "Tamil", "Telugu",
               "Malayalam", "Bengali", "Marathi", "Gujarati", "Pashto", "Sindhi",
               "Desi", "Qawwali", "Ghazal", "Sufi", "Indian", "Pakistani",
               "K-pop", "J-pop", "Lo-fi", "Lofi", "Techno", "Trance",
               "House", "Drum and Bass", "Dubstep", "Phonk", "Synthwave",
               "Metal", "Acoustic", "Instrumental", "Remix", "Mashup")


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC",text or "").casefold().split())


def literal_terms(title):
    return [t for t in TITLE_TERMS if re.search(r"(?<!\w)"+re.escape(t)+r"(?!\w)",title or "",re.I)]


def music_topic(t):
    return t != "Music" and ("music" in t.casefold() or t in {"Rhythm and blues","Reggae","Jazz","Blues","Heavy metal","Disco"})


def group_records(records):
    """One exact video ID; retain source-profile membership and any review conflict."""
    pools={r["pool"] for r in records}
    if pools=={"unavailable"}:
        pool="unavailable"
    elif pools=={"outside_music_category"}:
        pool="non_music_category"
    elif pools=={"music_category_candidate"}:
        pool="music_candidate"
    elif pools=={"stale"}:
        pool="stale"
    else:
        pool="review"
    # Newest available display metadata; every source row remains in the input database.
    valid=[r for r in records if r["title"]]
    primary=max(valid or records,key=lambda r:r["observed_at"])
    assignments=set()
    for r in records:
        profile=r["profile"]
        for t in r["provider_topics"]:
            assignments.add(("provider_topic",t,profile))
        for marker in r["title_or_channel_markers"]:
            assignments.add(("literal_format_marker",marker,profile))
        for t in literal_terms(r["title"]):
            assignments.add(("literal_title_term",t,profile))
        extra=r.get("extra_snippet",{})
        for t in sorted({term for tag in extra.get("tags",[]) for term in literal_terms(tag)}):
            assignments.add(("uploader_tag_term",t,profile))
        for source_key,kind in (("defaultLanguage","uploader_title_language"),("defaultAudioLanguage","uploader_audio_language")):
            if extra.get(source_key):
                assignments.add((kind,extra[source_key],profile))
        assignments.add(("duration_band",r["duration_band"],profile))
        if r["upload_date"]:
            assignments.add(("upload_decade",r["upload_date"][:3]+"0s",profile))
    if not any(k=="provider_topic" and music_topic(v) for k,v,_ in assignments):
        assignments.add(("coverage","no_specific_music_topic","catalog"))
    return {"id":primary["id"],"title":primary["title"],"channel":primary["channel_title"],
            "pool":pool,"profiles":sorted(r["profile"] for r in records),
            "observed_at":primary["observed_at"],"duration_seconds":primary["duration_seconds"],
            "assignments":sorted(assignments)}


def load_records(db, now, extra=None):
    groups=defaultdict(list)
    additional={}
    if extra is not None:
        for profile,i,t,m in extra.execute("SELECT profile,video_id,observed_at,metadata_json FROM extra"):
            stamp=datetime.fromisoformat(t)
            if timedelta(0)<=now-stamp<timedelta(days=30):
                additional[profile,i]=(json.loads(m) or {}).get("snippet",{})
    for profile,i,c,t,m,checked in db.execute("""SELECT a.profile,a.video_id,d.classification,d.observed_at,d.metadata_json,a.checked_at
      FROM members a LEFT JOIN metadata d ON a.profile=d.profile AND a.video_id=d.video_id
      WHERE a.rating='like' ORDER BY a.profile,a.video_id"""):
        if t is None:
            r={"id":i,"title":"","channel_title":"","pool":"review","provider_topics":[],
               "title_or_channel_markers":[],"duration_band":"unknown","upload_date":None,
               "duration_seconds":None,"observed_at":checked}
        else:
            r=facets({"id":i,"classification":c,"observed_at":t,"metadata":json.loads(m)},now)
        r["profile"]=profile
        r["extra_snippet"]=additional.get((profile,i),{})
        groups[i].append(r)
    return [group_records(v) for v in groups.values()]


def duplicate_candidates(rows):
    groups=defaultdict(list)
    for r in rows:
        if r["pool"]=="music_candidate" and r["title"] and r["channel"]:
            groups[(normalized(r["title"]),normalized(r["channel"]))].append(r["id"])
    return [sorted(v) for v in groups.values() if len(v)>1]


def write_index(path, rows, aliases):
    if path.exists():
        raise FileExistsError(path)
    db=sqlite3.connect(path)
    try:
        db.executescript("""CREATE TABLE items(video_id TEXT PRIMARY KEY,title TEXT,channel TEXT,triage TEXT,observed_at TEXT,duration_seconds REAL);
          CREATE TABLE memberships(video_id TEXT,profile TEXT,PRIMARY KEY(video_id,profile));
          CREATE TABLE categories(video_id TEXT,kind TEXT,label TEXT,source_profile TEXT,PRIMARY KEY(video_id,kind,label,source_profile));
          CREATE TABLE possible_aliases(group_id INTEGER,video_id TEXT,PRIMARY KEY(group_id,video_id));
          CREATE TABLE user_tags(video_id TEXT,label TEXT,created_at TEXT,PRIMARY KEY(video_id,label));
          CREATE INDEX category_lookup ON categories(kind,label);
          CREATE INDEX triage_lookup ON items(triage);""")
        for r in rows:
            i=r["id"]
            db.execute("INSERT INTO items VALUES(?,?,?,?,?,?)",(i,r["title"],r["channel"],r["pool"],r["observed_at"],r["duration_seconds"]))
            db.executemany("INSERT INTO memberships VALUES(?,?)",[(i,p) for p in r["profiles"]])
            db.executemany("INSERT INTO categories VALUES(?,?,?,?)",[(i,k,v,p) for k,v,p in r["assignments"]])
        for n,g in enumerate(aliases,1):
            db.executemany("INSERT INTO possible_aliases VALUES(?,?)",[(n,i) for i in g])
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
            raise RuntimeError("Catalog integrity check failed")
    finally:
        db.close()


def summarize(rows,aliases):
    pools=Counter(r["pool"] for r in rows)
    music=[r for r in rows if r["pool"]=="music_candidate"]
    cats=Counter((kind,label) for r in music for kind,label in {(k,v) for k,v,_ in r["assignments"]})
    return {"unique_video_ids":len(rows),"account_memberships":sum(len(r["profiles"]) for r in rows),
            "pools":dict(pools),"possible_alias_groups":len(aliases),
            "possible_alias_extra_video_ids":sum(len(g)-1 for g in aliases),
            "music_distinct_provider_topics":sum(k=="provider_topic" for k,v in cats),
            "music_without_specific_music_topic":cats["coverage","no_specific_music_topic"],
            "category_counts":[{"kind":k,"label":v,"count":n} for (k,v),n in sorted(cats.items(),key=lambda x:(x[0][0],-x[1],x[0][1]))]}


def render(path, rows, summary):
    # Viewer is local. No external resources. Text assigned via textContent.
    payload=json.dumps({"rows":rows,"summary":summary},ensure_ascii=True).replace("<","\\u003c")
    doc="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BeatBridge · Library categories</title>
<style>body{background:#10171c;color:#e8efea;font:15px system-ui;margin:0;padding:30px}main{max-width:1200px;margin:auto}h1{font-size:38px;margin:0}p{color:#aabbbb;line-height:1.5}h2{color:#bde4d9}input,select,button{background:#1b2931;color:#e8efea;padding:10px;border:1px solid #40555a;border-radius:7px;margin:4px;max-width:100%}button{cursor:pointer}table{width:100%;border-collapse:collapse;margin-top:15px}th,td{text-align:left;vertical-align:top;border-bottom:1px solid #34474a;padding:9px}a{color:#a8ddfa}small{color:#bac8c6}#stats{font-weight:650;color:#b8e7c8}#cats{display:flex;flex-wrap:wrap;gap:5px}#cats button{font-size:13px}#pager{display:flex;align-items:center;gap:10px}</style>
<main><h1>BeatBridge / Library categories</h1><p>All observed exact video IDs, including unavailable and uncertain. No likes changed. Category memberships overlap, and publisher text markers are not verified genres or languages. Possible aliases remain separate.</p>
<div id="stats"></div><h2>Browse the full catalog</h2><input id="search" placeholder="Search title / channel / ID"><select id="pool"><option value="">All classifications</option></select><select id="profile"><option value="">All accounts</option><option>ksajid505</option><option>nastygamer</option></select><select id="tag"><option value="">All category labels</option></select><div id="pager"><button id="prev">Previous</button><span id="page"></span><button id="next">Next</button></div><table><thead><tr><th>Video reference</th><th>Classification / accounts</th><th>Categories (source metadata)</th></tr></thead><tbody id="body"></tbody></table></main>
<script type="application/json" id="payload">__PAYLOAD__</script><script>
const d=JSON.parse(document.getElementById('payload').textContent);
const $=x=>document.getElementById(x); let page=0;const size=50;
$('stats').textContent=d.summary.unique_video_ids.toLocaleString()+' unique IDs · '+Object.entries(d.summary.pools).map(([k,v])=>k.replaceAll('_',' ')+': '+v.toLocaleString()).join(' · ');
function opt(el,value,label){let o=document.createElement('option');o.value=value;o.textContent=label;el.append(o)}
Object.keys(d.summary.pools).forEach(k=>opt($('pool'),k,k.replaceAll('_',' ')));
let tags=new Map();for(let r of d.rows){for(let [k,v] of new Map(r.assignments.map(([k,v])=>[k+'|'+v,[k,v]])).values()){let a=k+'|'+v;tags.set(a,(tags.get(a)||0)+1)}}
for(let [k,n] of [...tags].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])))opt($('tag'),k,k.replace('|',' · ')+' ('+n+')');
function render(){let search=$('search').value.toLowerCase(), pool=$('pool').value, profile=$('profile').value, tag=$('tag').value;
let rows=d.rows.filter(r=>(!pool||r.pool===pool)&&(!profile||r.profiles.includes(profile))&&(!tag||r.assignments.some(a=>a[0]+'|'+a[1]===tag))&&(!search||[r.title,r.channel,r.id].some(x=>(x||'').toLowerCase().includes(search))));
page=Math.min(page,Math.max(0,Math.ceil(rows.length/size)-1));$('page').textContent=rows.length+' results · page '+(page+1)+' / '+Math.max(1,Math.ceil(rows.length/size));$('prev').disabled=page===0;$('next').disabled=(page+1)*size>=rows.length;$('body').replaceChildren();
for(let r of rows.slice(page*size,(page+1)*size)){let tr=document.createElement('tr');let a=document.createElement('a');a.href='https://www.youtube.com/watch?v='+encodeURIComponent(r.id);a.target='_blank';a.rel='noopener noreferrer';a.textContent=r.title||'Unavailable reference';let td=document.createElement('td');td.append(a,document.createElement('br'));let sm=document.createElement('small');sm.textContent=r.channel+' · '+r.id;td.append(sm);tr.append(td);
let t=document.createElement('td');t.textContent=r.pool.replaceAll('_',' ')+' · '+r.profiles.join(', ');tr.append(t);let u=document.createElement('td');u.textContent=[...new Set(r.assignments.map(([k,v])=>k+': '+v))].join(' · ');tr.append(u);$('body').append(tr)}}
for(let id of ['search','pool','profile','tag'])$(id).addEventListener('input',()=>{page=0;render()});$('prev').onclick=()=>{page--;render()};$('next').onclick=()=>{page++;render()};render();
</script></html>"""
    path.write_text(doc.replace("__PAYLOAD__",payload),encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=DEFAULT_DB)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--extra-db",type=Path)
    args=parser.parse_args()
    now=datetime.now(timezone.utc)
    db=sqlite3.connect(args.db.resolve().as_uri()+"?mode=ro",uri=True)
    extra=sqlite3.connect(args.extra_db.resolve().as_uri()+"?mode=ro",uri=True) if args.extra_db else None
    try:
        rows=load_records(db,now,extra)
    finally:
        db.close()
        if extra is not None:
            extra.close()
    aliases=duplicate_candidates(rows)
    summary=summarize(rows,aliases)
    args.out.mkdir(parents=True,exist_ok=False)
    write_index(args.out/"categories.sqlite3",rows,aliases)
    render(args.out/"review.html",rows,summary)
    (args.out/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k!="category_counts"},indent=2))
    print("Review:",args.out/"review.html")


if __name__=="__main__":
    main()
