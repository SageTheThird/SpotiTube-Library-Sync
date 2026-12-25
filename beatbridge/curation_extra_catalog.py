"""Incrementally cache extra official snippet fields for music candidates and review items."""
import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from beatbridge.config import DATA_DIR, youtube_to_youtube_plan_file
from beatbridge.curation_pilot import PROFILES, batches, request_with_budget
from beatbridge.curation_extra_fields import FIELDS
from beatbridge.scheduled import quota_cooldown_until
from beatbridge.storage import load_json_file
from beatbridge.youtube_client import authenticate_youtube

MAX_ATTEMPTS=250


def open_extra(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    d=sqlite3.connect(path)
    d.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT)")
    d.execute("CREATE TABLE IF NOT EXISTS extra(profile TEXT,video_id TEXT,observed_at TEXT,metadata_json TEXT,PRIMARY KEY(profile,video_id))")
    d.commit()
    return d


def store(d,profile,rows):
    d.executemany("INSERT OR REPLACE INTO extra VALUES(?,?,?,?)",
                  [(profile,r["id"],r["observed_at"],json.dumps(r["metadata"],ensure_ascii=False)) for r in rows])
    d.commit()


def pending(src,d,profile):
    done={r[0] for r in d.execute("SELECT video_id FROM extra WHERE profile=?",(profile,))}
    return [r[0] for r in src.execute("SELECT video_id FROM metadata WHERE profile=? AND classification IN ('music_category','uncertain') ORDER BY video_id",(profile,)) if r[0] not in done]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",default="extra-catalog-20261225")
    args=parser.parse_args()
    if not args.run_id.replace("-","").isalnum():
        parser.error("Invalid run ID")
    root=Path(DATA_DIR)
    now=datetime.now(timezone.utc)
    if quota_cooldown_until(load_json_file(youtube_to_youtube_plan_file(*PROFILES),default={}),now):
        raise RuntimeError("Existing sync quota cooldown is active")
    path=root/"cache"/"curation-catalog"/(args.run_id+".sqlite3")
    src=sqlite3.connect((root/"cache"/"curation-catalog"/"inventory-20261225.sqlite3").resolve().as_uri()+"?mode=ro",uri=True)
    d=open_extra(path)
    saved=d.execute("SELECT value FROM meta WHERE key='state'").fetchone()
    state=json.loads(saved[0]) if saved else {"attempts":0,"created_at":now.isoformat()}
    if state.get("retry_after") and datetime.fromisoformat(state["retry_after"])>now:
        raise RuntimeError("Extra-field quota cooldown is active")
    if not saved:
        pilot=load_json_file(root/"cache"/"curation-pilot"/"extra-fields-20261225.json",default={})
        for profile,rows in pilot.get("results",{}).items():
            store(d,profile,rows)
    def checkpoint():
        d.execute("INSERT OR REPLACE INTO meta VALUES('state',?)",(json.dumps(state),))
        d.commit()
        if state["attempts"]>MAX_ATTEMPTS:
            raise RuntimeError("Extra field attempt cap reached")
    checkpoint()
    try:
        for p in PROFILES:
            remaining=pending(src,d,p)
            if not remaining:
                continue
            client=authenticate_youtube(open_browser=False,profile=p)
            for idx,group in enumerate(batches(remaining),1):
                response=request_with_budget(lambda:client.videos().list(part="snippet",id=",".join(group),fields=FIELDS),state,checkpoint)
                records={r["id"]:r for r in response.get("items",[])}
                observed=datetime.now(timezone.utc).isoformat()
                store(d,p,[{"id":i,"observed_at":observed,"metadata":records.get(i)} for i in group])
                if idx%10==0 or idx*50>=len(remaining):
                    print(p,min(idx*50,len(remaining)),"/",len(remaining),"extra fields",flush=True)
            print(p,"cached",d.execute("SELECT count(*) FROM extra WHERE profile=?",(p,)).fetchone()[0],flush=True)
    finally:
        print("Extra catalog read attempts",state["attempts"],flush=True)
        src.close();d.close()


if __name__=="__main__":
    main()
