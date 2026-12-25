"""Resumable account-scoped YouTube catalog refresh, read-only API operations."""
import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from beatbridge.config import DATA_DIR, youtube_to_youtube_plan_file
from beatbridge.storage import load_json_file
from beatbridge.scheduled import quota_cooldown_until
from beatbridge.youtube_client import authenticate_youtube
from beatbridge.curation_pilot import PROFILES, batches, run_batch, request_with_budget

MAX_ATTEMPTS = 500
MAX_PAGES = 110


def now():
    return datetime.now(timezone.utc)


def open_db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS progress (profile TEXT PRIMARY KEY, page_token TEXT, pages INTEGER DEFAULT 0, listed_done INTEGER DEFAULT 0, listed_total INTEGER, reported_total INTEGER, ratings_done INTEGER DEFAULT 0, enriched_done INTEGER DEFAULT 0)")
    db.execute("CREATE TABLE IF NOT EXISTS members (profile TEXT, video_id TEXT, rating TEXT NOT NULL, source TEXT NOT NULL, checked_at TEXT NOT NULL, PRIMARY KEY(profile,video_id))")
    db.execute("CREATE TABLE IF NOT EXISTS metadata (profile TEXT, video_id TEXT, classification TEXT, observed_at TEXT, metadata_json TEXT, PRIMARY KEY(profile,video_id))")
    for profile in PROFILES:
        db.execute("INSERT OR IGNORE INTO progress(profile) VALUES (?)", (profile,))
    db.commit()
    return db


def save_state(db, state):
    db.execute("INSERT OR REPLACE INTO meta VALUES ('state',?)", (json.dumps(state),))
    db.commit()


def put_members(db, profile, ids, rating, source, checked_at):
    db.executemany("INSERT OR REPLACE INTO members VALUES (?,?,?,?,?)",
                   [(profile,i,rating,source,checked_at) for i in ids if i])


def store_metadata(db, profile, rows):
    db.executemany("INSERT OR REPLACE INTO metadata VALUES (?,?,?,?,?)",
                   [(profile,r["id"],r["classification"],r["observed_at"],
                     json.dumps(r["metadata"],ensure_ascii=False)) for r in rows])
    db.commit()


def listed_page(client, token, request):
    args = {"part":"contentDetails","playlistId":"LL","maxResults":50,
            "fields":"items(contentDetails(videoId)),nextPageToken,pageInfo(totalResults)"}
    if token:
        args["pageToken"] = token
    result = request(lambda: client.playlistItems().list(**args))
    return [i["contentDetails"]["videoId"] for i in result.get("items", [])
            if i.get("contentDetails",{}).get("videoId")], result.get("nextPageToken"), result.get("pageInfo",{}).get("totalResults")


def profile_summary(db, profile):
    pages, total, reported, listed_done, ratings_done, enriched_done = db.execute(
        "SELECT pages,listed_total,reported_total,listed_done,ratings_done,enriched_done FROM progress WHERE profile=?",(profile,)).fetchone()
    ratings = dict(db.execute("SELECT rating,count(*) FROM members WHERE profile=? GROUP BY rating",(profile,)))
    counts = dict(db.execute("SELECT classification,count(*) FROM metadata WHERE profile=? GROUP BY classification",(profile,)))
    return {"pages":pages,"listed_total":total,"reported_total":reported,"listed_complete":bool(listed_done),
            "ratings_complete":bool(ratings_done),"enrichment_complete":bool(enriched_done),
            "ratings":ratings,"classification":counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",default="inventory-20261225")
    args = parser.parse_args()
    if not args.run_id.replace("-","").isalnum():
        parser.error("Invalid run identifier")
    root=Path(DATA_DIR)
    if quota_cooldown_until(load_json_file(youtube_to_youtube_plan_file(*PROFILES),default={}),now()):
        raise RuntimeError("Existing sync quota cooldown is active")
    db=open_db(root/"cache"/"curation-catalog"/(args.run_id+".sqlite3"))
    saved=db.execute("SELECT value FROM meta WHERE key='state'").fetchone()
    state=json.loads(saved[0]) if saved else {"attempts":0,"created_at":now().isoformat()}
    if state.get("retry_after") and datetime.fromisoformat(state["retry_after"])>now():
        raise RuntimeError("Catalog quota cooldown active")
    def checkpoint():
        save_state(db,state)
        if state["attempts"]>MAX_ATTEMPTS:
            raise RuntimeError("Catalog attempt cap reached; progress saved")
    def request(factory):
        return request_with_budget(factory,state,checkpoint)
    old_files=sorted((root/"exports").glob("reconcile-*/ratings.json"))
    prior=load_json_file(old_files[-1],default={}) if old_files else {}
    try:
        for profile in PROFILES:
            client=authenticate_youtube(open_browser=False,profile=profile)
            token,pages,done,total,reported,ratings_done,enriched_done=db.execute(
                "SELECT page_token,pages,listed_done,listed_total,reported_total,ratings_done,enriched_done FROM progress WHERE profile=?",(profile,)).fetchone()
            if reported is None:
                obj=request(lambda:client.videos().list(part="id",myRating="like",maxResults=1,fields="pageInfo(totalResults)"))
                reported=obj.get("pageInfo",{}).get("totalResults")
                db.execute("UPDATE progress SET reported_total=? WHERE profile=?",(reported,profile));db.commit()
            while not done:
                if pages>=MAX_PAGES:
                    raise RuntimeError("Page cap reached; progress preserved")
                ids,next_token,listed_total=listed_page(client,token,request)
                if next_token and next_token==token:
                    raise RuntimeError("Repeated page token")
                put_members(db,profile,ids,"like","liked_playlist",now().isoformat())
                pages+=1
                done=not next_token
                token=next_token
                db.execute("UPDATE progress SET page_token=?,pages=?,listed_done=?,listed_total=? WHERE profile=?",(token,pages,int(done),listed_total,profile));db.commit()
                if pages%10==0 or done:
                    print(profile,"liked playlist pages:",pages,flush=True)
            if not ratings_done:
                known={r[0] for r in db.execute("SELECT video_id FROM members WHERE profile=?",(profile,))}
                historical=sorted(i for i,r in prior.get(profile,{}).items() if r=="like" and i not in known)
                if len(historical)>1500:
                    raise RuntimeError("Historical recheck cap exceeded")
                for group in batches(historical):
                    result=request(lambda:client.videos().getRating(id=",".join(group)))
                    actual={r["videoId"]:r.get("rating","unknown") for r in result.get("items",[])}
                    for i in group:
                        put_members(db,profile,[i],actual.get(i,"unknown"),"historical_rating_recheck",now().isoformat())
                    db.commit()
                db.execute("UPDATE progress SET ratings_done=1 WHERE profile=?",(profile,));db.commit()
            if not enriched_done:
                pending=[r[0] for r in db.execute("SELECT m.video_id FROM members m LEFT JOIN metadata d ON m.profile=d.profile AND m.video_id=d.video_id WHERE m.profile=? AND m.rating='like' AND d.video_id IS NULL ORDER BY m.video_id",(profile,))]
                total=len(pending)
                for offset,group in enumerate(batches(pending)):
                    # run_batch uses the same retry and quota-stop helper as the pilot.
                    store_metadata(db,profile,run_batch(client,group,state,checkpoint))
                    if (offset+1)%10==0 or (offset+1)*50>=total:
                        print(profile,"metadata processed",min((offset+1)*50,total),"/",total,flush=True)
                db.execute("UPDATE progress SET enriched_done=1 WHERE profile=?",(profile,));db.commit()
            print(profile,json.dumps(profile_summary(db,profile)),flush=True)
    finally:
        print("Catalog API request attempts:",state["attempts"],flush=True)
        db.close()


if __name__=="__main__":
    main()
