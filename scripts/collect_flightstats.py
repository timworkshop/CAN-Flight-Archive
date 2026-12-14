#!/usr/bin/env python3
"""Pilot collector for FlightStats CAN arrivals. Independent of the FR24 collector."""
from __future__ import annotations
import argparse, datetime as dt, json, pathlib, re, sys, time
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
import requests

TZ = ZoneInfo("Asia/Shanghai")
ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = "https://www.flightstats.com/v2/flights/CAN/arrivals"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

def extract_next_data(html):
    m = re.search(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', html, re.I | re.S)
    if not m: raise ValueError("HTML does not contain __NEXT_DATA__")
    return json.loads(m.group(1))

def get_flightstats(nd):
    props = nd.get("props", {}).get("pageProps", {})
    fs = props.get("flightStats")
    if isinstance(fs, dict):
        records, pagination = fs.get("results"), fs.get("pagination") or {}
        filters, airport = fs.get("filters") or {}, fs.get("airport") or {}
    elif isinstance(fs, list):
        records, pagination, filters, airport = fs, {}, {}, {}
    else: raise ValueError(f"Unsupported/missing flightStats: {type(fs).__name__}")
    if not isinstance(records, list): raise ValueError("flightStats.results is not a list")
    return props, fs, records, pagination, filters, airport

def request_page(session, day, page):
    url = BASE + "?" + urlencode({"year":day.year,"month":day.month,"date":day.day,"page":page})
    headers = {"User-Agent":USER_AGENT,"Accept":"text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8","Accept-Language":"en-US,en;q=0.9","Cache-Control":"no-cache"}
    for attempt in range(1,5):
        started = time.monotonic()
        try:
            r = session.get(url, headers=headers, timeout=(20,60))
            elapsed = round(time.monotonic()-started,3)
            if r.status_code == 403:
                raise RuntimeError(f"FlightStats HTTP 403; no blind retry; server={r.headers.get('server')!r}; content_type={r.headers.get('content-type')!r}; body={r.text[:240]!r}")
            if r.status_code == 429 or r.status_code in (500,502,503,504):
                if attempt == 4: r.raise_for_status()
                try: delay = min(90,max(1,int(r.headers.get("Retry-After",""))))
                except (TypeError,ValueError): delay = min(30,2**attempt)
                print(f"RETRY date={day} page={page} status={r.status_code} wait={delay}s",flush=True); time.sleep(delay); continue
            r.raise_for_status()
            nd = extract_next_data(r.text)
            props, fs, records, pagination, filters, airport = get_flightstats(nd)
            if not records: raise ValueError(f"Empty results for {day} page {page}")
            return {"url":r.url,"http_status":r.status_code,"elapsed_seconds":elapsed,"attempts":attempt,
                    "content_type":r.headers.get("content-type"),"build_id":nd.get("buildId"),
                    "page_props_date":props.get("date"),"pagination":pagination,"filters":filters,
                    "airport":airport,"records":records,"flightstats_type":"object" if isinstance(fs,dict) else "array"}
        except (requests.Timeout,requests.ConnectionError) as e:
            if attempt == 4: raise RuntimeError(f"Network failure for {url}: {e}") from e
            delay=min(30,2**attempt); print(f"RETRY date={day} page={page} network={type(e).__name__} wait={delay}s",flush=True); time.sleep(delay)
    raise RuntimeError(f"Retries exhausted: {url}")

def normalize(x, day, page):
    carrier=x.get("carrier") or x.get("operatingCarrier")
    number=x.get("flightNumber") or x.get("operatingFlightNumber")
    return {"source":"FlightStats","requested_arrival_date":day.isoformat(),"flight_id":x.get("flightId"),
            "carrier":carrier,"flight_number":number,"flight_designator":f"{carrier or ''} {number or ''}".strip() or None,
            "airline_name":x.get("airlineName"),"operating_carrier":x.get("operatingCarrier"),
            "operating_flight_number":x.get("operatingFlightNumber"),"departure_airport":x.get("departureAirport"),
            "arrival_airport":x.get("arrivalAirport"),"departure_time":x.get("departureTime"),
            "arrival_time":x.get("arrivalTime"),"timezone":None,
            "timezone_note":"No explicit timezone label on source page; source HH:MM retained unchanged.",
            "is_codeshare":x.get("isCodeshare"),"page":page,"raw":x}

def collect_day(session, day):
    started=time.monotonic(); first=request_page(session,day,1); pi=first["pagination"] or {}
    total=pi.get("totalPages")
    if not isinstance(total,int) or total<1:
        raise ValueError(f"pagination.totalPages missing/invalid for {day}: {pi!r}; refusing partial publication")
    if pi.get("currentPage",1)!=1: raise ValueError(f"First response is not page 1: {pi!r}")
    pages=[first]
    for n in range(2,total+1):
        p=request_page(session,day,n)
        actual=(p["pagination"] or {}).get("currentPage")
        if actual is not None and actual!=n: raise ValueError(f"Requested page {n}, got {actual} for {day}")
        pages.append(p); time.sleep(.15)
    if len(pages)!=total: raise RuntimeError(f"Incomplete pages for {day}: {len(pages)}/{total}")
    records=[]; seen=set(); dup=0
    for n,p in enumerate(pages,1):
        for x in p["records"]:
            if not isinstance(x,dict): continue
            y=normalize(x,day,n)
            key=x.get("flightId") or "|".join(str(y.get(k) or "") for k in ("carrier","flight_number","departure_airport","arrival_time"))
            if key in seen: dup+=1; continue
            seen.add(key); records.append(y)
    if not records: raise ValueError(f"No normalized records for {day}")
    return {"source":"FlightStats public arrivals page","airport":"CAN","requested_arrival_date":day.isoformat(),
            "collected_at":dt.datetime.now(TZ).isoformat(),"timezone":None,
            "timezone_note":"Source does not explicitly label timezone of HH:MM values.",
            "page_size_reported":pi.get("pageSize"),"page_total_reported":total,"page_count_fetched":len(pages),
            "record_count_raw":sum(len(p["records"]) for p in pages),"record_count_unique":len(records),
            "duplicates_removed":dup,"collection_elapsed_seconds":round(time.monotonic()-started,3),
            "http_statuses":sorted({p["http_status"] for p in pages}),
            "request_attempts_total":sum(p["attempts"] for p in pages),
            "pages":[{"page":i,"url":p["url"],"http_status":p["http_status"],"elapsed_seconds":p["elapsed_seconds"],
                      "attempts":p["attempts"],"record_count":len(p["records"]),"pagination":p["pagination"],
                      "filters":p["filters"],"page_props_date":p["page_props_date"],"build_id":p["build_id"],
                      "flightstats_type":p["flightstats_type"]} for i,p in enumerate(pages,1)],
            "records":records}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--days",type=int,default=3,choices=(1,2,3))
    ap.add_argument("--date",help="Anchor date YYYY-MM-DD; defaults to today Asia/Shanghai")
    args=ap.parse_args()
    anchor=dt.date.fromisoformat(args.date) if args.date else dt.datetime.now(TZ).date()
    dates=[anchor+dt.timedelta(days=i) for i in range(-1,args.days-1)]
    session=requests.Session(); results=[]
    for day in dates:
        print(f"COLLECTING FlightStats CAN arrivals date={day}",flush=True)
        result=collect_day(session,day); results.append(result)
        print(json.dumps({"date":day.isoformat(),"pages":result["page_count_fetched"],"records":result["record_count_unique"],
                          "elapsed_seconds":result["collection_elapsed_seconds"],"http_statuses":result["http_statuses"]}),flush=True)
    # Publish only after every requested date completed successfully.
    for result in results:
        day=dt.date.fromisoformat(result["requested_arrival_date"])
        path=ROOT/"flightstats"/"data"/f"{day:%Y}"/f"{day:%m}"/f"{day:%d}.json"
        path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    web=ROOT/"flightstats"/"web-data"; web.mkdir(parents=True,exist_ok=True)
    manifest={"source":"FlightStats","airport":"CAN","generated_at":dt.datetime.now(TZ).isoformat(),
              "date_range":[results[0]["requested_arrival_date"],results[-1]["requested_arrival_date"]],
              "timezone_note":"HH:MM retained as published; page does not explicitly identify timezone.","days":[]}
    for result in results:
        day=dt.date.fromisoformat(result["requested_arrival_date"])
        compact={"source":"FlightStats","airport":"CAN","requested_arrival_date":result["requested_arrival_date"],
                 "collected_at":result["collected_at"],"timezone":None,"page_total":result["page_total_reported"],
                 "record_count":result["record_count_unique"],"records":result["records"]}
        rel=f"flightstats/web-data/{day:%Y}/{day:%m}/{day:%d}.json"
        out=ROOT/rel; out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(json.dumps(compact,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
        manifest["days"].append({"date":result["requested_arrival_date"],"path":rel,
                                 "record_count":result["record_count_unique"],"page_total":result["page_total_reported"]})
    (web/"latest.json").write_text(json.dumps(manifest,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    print(json.dumps({"source":"FlightStats","date_range":manifest["date_range"],"days":[
        {"date":x["requested_arrival_date"],"pages":x["page_count_fetched"],"raw_records":x["record_count_raw"],
         "unique_records":x["record_count_unique"],"duplicates":x["duplicates_removed"],
         "elapsed_seconds":x["collection_elapsed_seconds"],"http_statuses":x["http_statuses"]} for x in results],
        "stable_manifest":"flightstats/web-data/latest.json"},ensure_ascii=False),flush=True)

if __name__=="__main__":
    try: main()
    except Exception as exc:
        print(f"FLIGHTSTATS COLLECTION FAILED: {exc}",file=sys.stderr); raise
