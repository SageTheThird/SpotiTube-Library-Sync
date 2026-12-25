"""Bounded official snippet-field pilot focused on weak and ambiguous categories."""
import argparse
import json
import random
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from beatbridge.config import DATA_DIR, youtube_to_youtube_plan_file
from beatbridge.curation_pilot import PROFILES, batches, request_with_budget
from beatbridge.scheduled import quota_cooldown_until
from beatbridge.storage import load_json_file, save_json_atomic
from beatbridge.youtube_client import authenticate_youtube

FIELDS="items(id,snippet(tags,defaultLanguage,defaultAudioLanguage,channelId,categoryId,title))"


def choose(rows, seed=42):
    review=[]
    sparse=[]
    for vid,kind,metadata in rows:
        if not metadata:
            continue
        obj=json.loads(metadata)
        if not obj:
            continue
        topics=obj.get("topicDetails",{}).get("topicCategories",[])
        names=[x.rsplit("/",1)[-1].replace("_"," ") for x in topics]
        specific=[x for x in names if x != "Music" and ("music" in x.casefold() or x in {"Rhythm and blues","Jazz","Reggae","Blues","Disco","Heavy metal"})]
        if kind=="uncertain":
            review.append(vid)
        elif kind=="music_category" and not specific:
            sparse.append(vid)
    rng=random.Random(seed)
    return {"review":rng.sample(sorted(set(review)),min(50,len(set(review)))),
            "sparse":rng.sample(sorted(set(sparse)),min(50,len(set(sparse))))}


def field_coverage(items):
    c=Counter()
    for r in items:
        s=(r.get("metadata") or {}).get("snippet",{})
        c["returned"]+=bool(s)
        for k in ("tags","defaultLanguage","defaultAudioLanguage","channelId","categoryId","title"):
            c[k]+=bool(s.get(k))
    return dict(c)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",default="extra-fields-20261225")
    args=parser.parse_args()
    if not args.run_id.replace("-","").isalnum():
        parser.error("Invalid run ID")
    root=Path(DATA_DIR)
    now=datetime.now(timezone.utc)
    if quota_cooldown_until(load_json_file(youtube_to_youtube_plan_file(*PROFILES),default={}),now):
        raise RuntimeError("Existing normal sync quota cooldown")
    catalog=root/"cache"/"curation-catalog"/"inventory-20261225.sqlite3"
    db=sqlite3.connect(catalog.resolve().as_uri()+"?mode=ro",uri=True)
    path=root/"cache"/"curation-pilot"/(args.run_id+".json")
    state=load_json_file(path,default={})
    if not state:
        state={"attempts":0,"created_at":now.isoformat(),"samples":{},"results":{}}
        for p in PROFILES:
            source=db.execute("SELECT video_id,classification,metadata_json FROM metadata WHERE profile=?",(p,))
            state["samples"][p]=choose(source)
            state["results"][p]=[]
    db.close()
    if state.get("retry_after") and datetime.fromisoformat(state["retry_after"])>now:
        raise RuntimeError("Existing enrichment quota cooldown")
    def checkpoint():
        save_json_atomic(state,path)
        if state["attempts"]>12:
            raise RuntimeError("Attempt cap hit")
    checkpoint()
    for p in PROFILES:
        completed={x["id"] for x in state["results"][p]}
        pending=[(i,group) for group,ids in state["samples"][p].items() for i in ids if i not in completed]
        if not pending:
            continue
        client=authenticate_youtube(open_browser=False,profile=p)
        for group in batches(pending):
            ids=[x[0] for x in group]
            response=request_with_budget(lambda:client.videos().list(part="snippet",id=",".join(ids),fields=FIELDS),state,checkpoint)
            found={x["id"]:x for x in response.get("items",[])}
            state["results"][p].extend({"id":i,"cohort":cohort,"observed_at":datetime.now(timezone.utc).isoformat(),"metadata":found.get(i)} for i,cohort in group)
            checkpoint()
        print(p, "samples", {k:len(v) for k,v in state["samples"][p].items()}, "coverage",field_coverage(state["results"][p]),flush=True)
    print("Additional read attempts",state["attempts"],flush=True)


if __name__=="__main__":
    main()
