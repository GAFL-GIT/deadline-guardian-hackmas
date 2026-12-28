#!/usr/bin/env python3
"""Deadline Guardian: evidence-first personal planning agent, stdlib only."""
import argparse, datetime as dt, hashlib, http.server, json, os, pathlib, re, subprocess, tempfile, urllib.parse, urllib.request
ROOT = pathlib.Path(__file__).resolve().parent
MONTHS = {name.lower(): i for i, name in enumerate(
    ["January","February","March","April","May","June","July","August","September","October","November","December"],1)}
MONTHS.update({k[:3]:v for k,v in list(MONTHS.items())})
DATES = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b|\b("+"|".join(MONTHS)+r")\s+(\d{1,2})(?:,?\s+(20\d{2}))?\b|\b(\d{1,2})\s+("+"|".join(MONTHS)+r")(?:\s+(20\d{2}))?\b", re.I)
CUE = re.compile(r"\b(due|deadline|submit|complete|deliver|by|expires?|renew|finalize|before)\b",re.I)
DONE = re.compile(r"^\s*(?:[-*]\s*)?(?:\[x\]|done:|completed:)",re.I)
AMBIG = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
REL = re.compile(r"\b(today|tomorrow|next (?:mon|tues|wednes|thurs|fri|satur|sun)day|next week)\b", re.I)
EST = re.compile(r"\b(?:estimate\s*[:=]?\s*|effort\s*[:=]?\s*)(\d+(?:\.\d+)?)\s*(h(?:ours?|rs?)?|m(?:in(?:utes?)?)?)\b",re.I)

def utc_now(): return dt.datetime.now(dt.timezone.utc)
def digest(s): return hashlib.sha256(s.encode()).hexdigest()[:12]
def parse_dates(line, today):
    found=[]
    for m in DATES.finditer(line):
        y,mo,d,month,day,year,day2,month2,year2=m.groups()
        try:
            value=dt.date(int(y),int(mo),int(d)) if y else dt.date(int(year or year2 or today.year),MONTHS[(month or month2).lower()],int(day or day2))
        except ValueError:
            continue
        found.append((value,m.group(0),bool(y or year or year2)))
    return found

def normalize_title(line):
    line=re.sub(r"^\s*(?:[-*]\s*)?(?:\[ \]\s*)?", "", line)
    line=EST.sub("",line)
    line=re.sub(r"\s+\b(?:due|deadline|by|before|expires?)\b.*$", "", line, flags=re.I)
    line=DATES.sub("",line)
    return re.sub(r"\s+"," ",line).strip(" :;,-.")[:140] or "Review source task"
def extract(documents,today):
    tasks={}; review=[]; rejected=0
    for doc in documents:
        for n, raw in enumerate(doc["text"].splitlines(),1):
            line=raw.strip()
            if not line or DONE.match(line) or not CUE.search(line): continue
            evidence={"file":doc["name"],"line":n,"quote":line[:350]}
            if len(line)>1000: rejected+=1; continue
            dates=parse_dates(line,today)
            if AMBIG.search(line) or REL.search(line):
                review.append({"reason":"Relative or ambiguous numeric date; verify manually","evidence":evidence}); continue
            if not dates:
                if re.search(r"\b(deadline|due|submit|expire|deliver)\b",line,re.I):
                    review.append({"reason":"No clear explicit date","evidence":evidence})
                continue
            if len({t[0] for t in dates})>1:
                review.append({"reason":"Multiple dates in one statement","evidence":evidence}); continue
            day,raw_date,has_year=dates[0]
            if not has_year:
                review.append({"reason":"No explicit year; confirm intended date","evidence":evidence}); continue
            title=normalize_title(line)
            key=(title.casefold(),day.isoformat())
            effort=EST.search(line)
            minutes=60
            if effort: minutes=max(5,min(1440,round(float(effort[1])*(60 if effort[2].lower().startswith("h") else 1))))
            if key in tasks:
                tasks[key]["evidence"].append(evidence)
                tasks[key]["minutes"]=max(tasks[key]["minutes"],minutes)
                continue
            delta=(day-today).days
            tasks[key]={"id":digest("|".join(key)),"title":title,"date":day.isoformat(),"days":delta,"minutes":minutes,
                        "estimate_assumed":not bool(effort),"status":"overdue" if delta<0 else "today" if delta==0 else "soon" if delta<=3 else "upcoming","evidence":[evidence]}
    by_title={}
    for task in tasks.values(): by_title.setdefault(task["title"].casefold(),[]).append(task)
    for group in by_title.values():
        if len(group)>1:
            for task in group:
                task["conflict"]=True
            review.append({"reason":"Same task has conflicting dates; confirm before scheduling","evidence":group[0]["evidence"][0]})
    return sorted(tasks.values(),key=lambda t:(t["date"],t["title"])),review,rejected

def plan(documents,today,capacity=240,completed=(),mode="demo"):
    tasks,review,rejected=extract(documents,today)
    complete=set(completed); remaining=capacity
    for t in tasks: t["completed"]=t["id"] in complete
    focus=[]; deferred=[]
    for t in tasks:
        if t["completed"] or t.get("conflict"): continue
        if t["days"]>7: continue
        if t["minutes"]<=remaining:
            focus.append(t["id"]); remaining-=t["minutes"]
        else: deferred.append(t["id"])
    active=[t for t in tasks if not t["completed"]]
    return {"schema":1,"mode":mode,"as_of":today.isoformat(),"scanned_at":utc_now().isoformat(),"scanned_files":len(documents),
            "tasks":tasks,"review":review,"rejected_long_lines":rejected,"focus":focus,"deferred":deferred,
            "capacity_minutes":capacity,"planned_minutes":capacity-remaining,"remaining_minutes":remaining,
            "summary":{"open":len(active),"overdue":sum(t["days"]<0 for t in active),"due_soon":sum(0<=t["days"]<=3 for t in active),"needs_review":len(review)}}

def read_demo():
    return [{"name":p.name,"text":p.read_text(encoding="utf-8")} for p in sorted((ROOT/"demo").glob("*.txt"))]
def save_state(path, value):
    path=pathlib.Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",dir=path.parent,encoding="utf-8",delete=False) as f:
        json.dump(value,f,ensure_ascii=False,indent=2); tmp=f.name
    os.replace(tmp,path)
def discover_box():
    raw=subprocess.check_output(["sprite-env","connectors","find","box"],text=True,timeout=15)
    data=json.loads(raw)
    if data.get("match")!="connected": raise RuntimeError("Box connector not available to this Sprite; check Fly dashboard policy")
    return data["connector"]["gateway_base_url"].rstrip("/")
def box_documents(folder,limit=20,gateway=None):
    if not re.fullmatch(r"[0-9]+",folder): raise ValueError("Box folder ID must be numeric")
    gateway=(gateway or discover_box()).rstrip("/")
    base=gateway if gateway.endswith("/2.0") else gateway+"/2.0"
    def get(path):
        with urllib.request.urlopen(base+path,timeout=20) as r:
            body=r.read(256_001)
            if len(body)>256_000: raise ValueError("File or response exceeds 256 KB cap")
            return body
    items=json.loads(get(f"/folders/{folder}/items?limit={limit}&fields=id,type,name,size")).get("entries",[])
    docs=[]; skipped=[]
    for row in items[:limit]:
        name=str(row.get("name","")); fid=str(row.get("id",""))
        if row.get("type")!="file" or not re.fullmatch(r"[0-9]+",fid) or pathlib.Path(name).suffix.lower() not in {".txt",".md",".csv"} or int(row.get("size") or 0)>256000:
            skipped.append(name); continue
        try: docs.append({"name":name,"text":get(f"/files/{fid}/content").decode("utf-8")})
        except (ValueError,UnicodeDecodeError,OSError): skipped.append(name)
    return docs,skipped

def validate_synthetic(docs, skipped):
    if skipped or sorted(docs, key=lambda x:x["name"]) != read_demo():
        raise RuntimeError("Public demo refused: Box contents must match all bundled synthetic fixtures exactly.")

def read_state(state_path):
    return json.loads(pathlib.Path(state_path).read_text()) if pathlib.Path(state_path).exists() else None
def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="command",required=True)
    demo=sub.add_parser("demo"); box=sub.add_parser("scan-box")
    for p in (demo,box):
        p.add_argument("--state",default="state.json"); p.add_argument("--today");p.add_argument("--capacity",type=int,default=240)
    box.add_argument("--folder",required=True); box.add_argument("--synthetic-demo",action="store_true",help="Mark output safe for a public demo only after confirming every source is synthetic")
    server=sub.add_parser("serve");server.add_argument("--state",default="state.json");server.add_argument("--port",type=int,default=8080);server.add_argument("--host",default="127.0.0.1");server.add_argument("--allow-private-data",action="store_true")
    mark=sub.add_parser("complete");mark.add_argument("task_id");mark.add_argument("--state",default="state.json")
    args=parser.parse_args()
    if args.command=="complete":
        state=read_state(args.state)
        if not state or not any(t["id"]==args.task_id for t in state["tasks"]): parser.error("Unknown task")
        for t in state["tasks"]:
            if t["id"]==args.task_id: t["completed"]=True
        state["focus"]=[x for x in state["focus"] if x!=args.task_id]
        state["deferred"]=[x for x in state["deferred"] if x!=args.task_id]
        active=[t for t in state["tasks"] if not t.get("completed")]
        state["summary"].update(open=len(active),overdue=sum(t["days"]<0 for t in active),due_soon=sum(0<=t["days"]<=3 for t in active))
        state["planned_minutes"]=sum(t["minutes"] for t in state["tasks"] if t["id"] in state["focus"])
        state["remaining_minutes"]=state["capacity_minutes"]-state["planned_minutes"]
        save_state(args.state,state);print("Completed locally.");return
    if args.command in ("demo","scan-box"):
        today=dt.date.fromisoformat(args.today) if args.today else dt.date.today()
        if not 30<=args.capacity<=1440: parser.error("Capacity must be 30–1440 minutes")
        previous=read_state(args.state) or {}; completed=[t["id"] for t in previous.get("tasks",[]) if t.get("completed")]
        if args.command=="demo": docs=read_demo(); skipped=[]; mode="demo"
        else:
            docs,skipped=box_documents(args.folder)
            if args.synthetic_demo: validate_synthetic(docs,skipped)
            mode="box_demo" if args.synthetic_demo else "box_private"
        state=plan(docs,today,args.capacity,completed,mode);state["skipped"]=skipped
        save_state(args.state,state); print(json.dumps({"mode":mode,"files":len(docs),"summary":state["summary"],"skipped":len(skipped)},indent=2));return
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            route=urllib.parse.urlsplit(self.path).path
            if route=="/api/state":
                try: state=read_state(args.state) or plan(read_demo(),dt.date.today())
                except (ValueError,OSError):
                    self.send_error(500,"Unable to read agent state");return
                if state["mode"]=="box_private" and not args.allow_private_data:
                    self.send_error(403,"Private scan cannot be exposed");return
                content=json.dumps(state).encode(); mimetype="application/json; charset=utf-8"
            elif route in ("/","/index.html","/style.css","/app.js"):
                name="index.html" if route=="/" else route[1:]
                content=(ROOT/"static"/name).read_bytes()
                mimetype={"index.html":"text/html; charset=utf-8","style.css":"text/css; charset=utf-8","app.js":"text/javascript; charset=utf-8"}[name]
            else: self.send_error(404);return
            self.send_response(200);self.send_header("Content-Type",mimetype);self.send_header("Content-Length",str(len(content)))
            self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(content)
        def log_message(self,fmt,*data): pass
    print(f"Serving http://{args.host}:{args.port}",flush=True)
    http.server.ThreadingHTTPServer((args.host,args.port),Handler).serve_forever()
if __name__=="__main__": main()
