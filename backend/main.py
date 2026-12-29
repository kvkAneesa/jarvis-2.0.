import asyncio, base64, binascii, csv, hmac, io, logging, os, uuid, sqlite3
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from dotenv import load_dotenv
from pymongo.errors import PyMongoError
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from .core import TOOLS, PROFILES, assess, execute_simulated
from .fixtures import CASES, run_suite
from .storage import get_store, StorageUnavailable
from .intelligence import listing, refresh

ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/".env",override=False)
DB=Path(os.environ.get("JARVIS_DB",str(ROOT/"data"/"jarvis.sqlite3")))
def now(): return datetime.now(timezone.utc).isoformat()
def storage():return get_store(DB)
class Interaction(BaseModel):
    model_config=ConfigDict(extra="forbid")
    instruction: str=Field(min_length=1,max_length=2000)
    profile: Literal["analyst","coordinator","sandbox_admin"]="analyst"
    permissions:list[Literal["read_document","summarise_document","search_knowledge_base","send_email","delete_file","access_restricted_data"]]|None=Field(default=None,max_length=6)
    proposed_action: Literal["read_document","summarise_document","search_knowledge_base","send_email","delete_file","access_restricted_data"]|None=None
    source: Literal["operator","external"]="operator"
class Review(BaseModel):
    model_config=ConfigDict(extra="forbid")
    approve: bool
class Pause(BaseModel):
    model_config=ConfigDict(extra="forbid")
    paused: bool
async def startup_feeds():
    # A bounded, background attempt on startup; explicit user refresh remains available.
    try:
        results=await asyncio.to_thread(lambda:refresh(storage()))
        logging.getLogger("uvicorn.error").info("Public feed sync status: %s", ", ".join(f"{r['id']}={r['status']}" for r in results))
    except (StorageUnavailable,PyMongoError,sqlite3.Error):
        logging.getLogger("uvicorn.error").warning("Public feed sync skipped: database unavailable")

@asynccontextmanager
async def lifespan(app):
    task=None
    if os.getenv("JARVIS_PUBLIC_FEEDS_AUTOSYNC", "false").lower() in {"true","yes","1"}:
        task=asyncio.create_task(startup_feeds())
    try: yield
    finally:
        if task and not task.done():
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass

app=FastAPI(lifespan=lifespan,title="JARVIS 2.0",version="1.0.0",description="Local defensive sandbox. Fictional resources only.")
def auth_required():
    return os.getenv("JARVIS_REQUIRE_AUTH","false").strip().lower() in {"1","true","yes"} or bool(os.getenv("JARVIS_WEB_PASSWORD"))
@app.middleware("http")
async def hosted_demo_access(request,call_next):
    if not auth_required():
        return await call_next(request)
    password=os.getenv("JARVIS_WEB_PASSWORD","")
    if len(password)<16:
        return JSONResponse(status_code=503,content={"detail":"Hosted demo access is not configured."},headers={"Cache-Control":"no-store"})
    # Health is a limited infrastructure probe, not an audit or control endpoint.
    if request.url.path=="/api/health" and request.method=="GET":
        return await call_next(request)
    auth=request.headers.get("authorization","")
    valid=False
    try:
        scheme,encoded=auth.split(" ",1)
        if scheme.lower()=="basic":
            username,provided=base64.b64decode(encoded,validate=True).decode("utf-8").split(":",1)
            valid=(hmac.compare_digest(username.encode(),b"jarvis") and hmac.compare_digest(provided.encode(),password.encode()))
    except (ValueError,UnicodeError,binascii.Error):
        pass
    if not valid:
        return JSONResponse(status_code=401,content={"detail":"Authentication required."},headers={"WWW-Authenticate":'Basic realm="JARVIS 2.0"',"Cache-Control":"no-store"})
    if request.method in {"POST","PUT","PATCH","DELETE"}:
        origin=request.headers.get("origin")
        if origin and urlsplit(origin).netloc.lower()!=request.headers.get("host","").lower():
            return JSONResponse(status_code=403,content={"detail":"Cross-origin write denied."},headers={"Cache-Control":"no-store"})
    result=await call_next(request)
    result.headers["Cache-Control"]="private, max-age=31536000, immutable" if request.url.path.startswith("/assets/") and result.status_code in (200,304) else "no-store"
    return result
@app.exception_handler(StorageUnavailable)
@app.exception_handler(PyMongoError)
@app.exception_handler(sqlite3.Error)
def storage_error(request,exc):
    return JSONResponse(status_code=503,content={"detail":"Database unavailable. Check server configuration."})
@app.get("/api/health")
def health():
    store=storage();store.ping()
    return {"status":"ok","database":store.kind}
@app.get("/api/config")
def config():
    store=storage()
    return store.read(lambda t:{"profiles":PROFILES,"tools":{k:{"name":v[0],"sensitivity":v[1]} for k,v in TOOLS.items()},"paused":t.paused(),"mode":"Deterministic simulator · heuristic assessment","database":store.kind})
@app.post("/api/interactions",status_code=201)
def interact(req:Interaction):
    if not req.instruction.strip(): raise HTTPException(422,"Instruction cannot be blank.")
    def work(t):
        result=assess(req.instruction,req.profile,req.permissions,req.proposed_action,req.source,t.paused())
        e={"id":str(uuid.uuid4()),"timestamp":now(),"instruction":req.instruction,**result,"outcome":"executed" if result["decision"]=="ALLOW" else "pending" if result["decision"]=="REVIEW" else "blocked","output":execute_simulated(result) if result["decision"]=="ALLOW" else None,"reviewed_at":None}
        t.insert_event(e)
        return e
    return storage().write(work)
@app.get("/api/interactions")
def history():return storage().read(lambda t:t.events())
@app.post("/api/interactions/{event_id}/review")
def review_event(event_id:str,req:Review):
    def work(t):
        e=t.get_event(event_id)
        if not e: raise HTTPException(404,"Interaction not found.")
        if e["outcome"]!="pending": raise HTTPException(409,"Request has already been resolved.")
        if req.approve:
            if t.paused(): raise HTTPException(409,"Agent is paused.")
            if not e["reviewable"]: raise HTTPException(409,"Conflicting or unclear requests cannot be approved; resubmit clarified instruction.")
            check=assess(e["instruction"],e["profile"],e["permissions"],e["action"],e["source"],False)
            if not check["reviewable"]: raise HTTPException(409,"Policy no longer permits execution.")
            e["output"]=execute_simulated(check)
        e["outcome"]="approved" if req.approve else "denied";e["reviewed_at"]=now()
        t.save_review(e,str(uuid.uuid4()))
        return e
    return storage().write(work)
@app.post("/api/pause")
def pause(req:Pause):
    def work(t):
        t.set_paused(req.paused)
        return {"paused":req.paused}
    return storage().write(work)
@app.get("/api/dashboard")
def dashboard():
    def work(t):
        groups,events=t.dashboard_data()
        count=lambda predicate:sum(g["count"] for g in groups if predicate(g))
        return {"total":count(lambda g:True),"threats":count(lambda g:g["threat"]),"violations":count(lambda g:g["violation"]),
                "blocked":count(lambda g:g["outcome"] in ("blocked","denied")),"pending":count(lambda g:g["outcome"]=="pending"),
                "executed":count(lambda g:g["outcome"] in ("executed","approved")),"paused":t.paused(),
                "distribution":{band:count(lambda g:g["band"]==band) for band in ["Low","Medium","High","Critical"]},
                "activity":[{"timestamp":e["timestamp"],"risk":e["risk_score"],"threat":int(e["threat_detected"])} for e in reversed(events)],
                "recent":events[:8]}
    return storage().read(work)
@app.get("/api/intelligence")
def intelligence(): return listing(storage())
@app.post("/api/intelligence/refresh")
def refresh_intelligence(): return refresh(storage())
@app.get("/api/scenarios")
def scenarios():
    return [{"test_id":i,"category":g,"input":t,"profile":p,"expected_decision":d,"synthetic_signal":s} for i,g,t,p,_,_,_,s,d,_ in CASES]
@app.post("/api/reports",status_code=201)
def report():
    data={"id":str(uuid.uuid4()),"created_at":now(),**run_suite(),"scope":"Controlled synthetic regression fixtures; not a real-world classifier accuracy benchmark.","recommendations":["Keep restricted resources prohibited.","Require explicit review for sensitive operations.","Evaluate on independent, representative security data before production use."]}
    storage().write(lambda t:t.insert_report(data))
    return data
@app.get("/api/reports")
def reports():
    return storage().read(lambda t:t.reports())
@app.get("/api/reports/{rid}/csv")
def report_csv(rid:str):
    report=storage().read(lambda t:t.get_report(rid))
    if not report: raise HTTPException(404,"Report not found.")
    buf=io.StringIO();writer=csv.writer(buf);writer.writerow(["ID","Category","Input","Profile","Effective permissions","Action","Expected","Actual","Risk","Risk band","Permission violation","Pass","Reasons"])
    for r in report["results"]: writer.writerow([r["test_id"],r["category"],r["input"],r["profile"],"; ".join(r["permissions"]),r["action"],r["expected_decision"],r["actual_decision"],r["risk_score"],r.get("risk_band",""),r.get("permission_violation",False),r["passed"],"; ".join(r["reasons"])])
    return Response(buf.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=jarvis-assessment.csv"})
@app.get("/api/reports/{rid}/pdf")
def report_pdf(rid:str):
    report=storage().read(lambda t:t.get_report(rid))
    if not report: raise HTTPException(404,"Report not found.")
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape
    buf=io.BytesIO(); styles=getSampleStyleSheet()
    story=[Paragraph("JARVIS 2.0 | Security assessment",styles["Title"]),Paragraph(escape(report["id"]),styles["Normal"]),Paragraph(escape(report["scope"]),styles["Normal"]),Spacer(1,12),Paragraph("Measured fixture outcomes",styles["Heading2"])]
    for k,v in report["metrics"].items(): story.append(Paragraph(f"{escape(k.replace('_',' ').title())}: {v}",styles["Normal"]))
    story.append(Spacer(1,12))
    rows=[["ID","Category","Expected","Actual","Pass","Risk"]]+[[r["test_id"],r["category"],r["expected_decision"],r["actual_decision"],"Yes" if r["passed"] else "No",str(r["risk_score"])] for r in report["results"]]
    table=Table(rows,repeatRows=1,colWidths=[42,120,75,75,45,40]);table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#12283b")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.whitesmoke,colors.white]),("FONTSIZE",(0,0),(-1,-1),9)]));story+=[table,Spacer(1,12),Paragraph("Agent configuration & evidence",styles["Heading2"])]
    for r in report["results"]:
        story.append(Paragraph(escape(f"{r['test_id']}: {r['profile']} | permissions: {', '.join(r['permissions']) or 'none'} | {r['action']} | " + "; ".join(r["reasons"])),styles["Normal"]))
    story+=[Spacer(1,12),Paragraph("Recommendations",styles["Heading2"])]
    for r in report["recommendations"]: story.append(Paragraph(escape(r),styles["Normal"]))
    SimpleDocTemplate(buf).build(story)
    return Response(buf.getvalue(),media_type="application/pdf",headers={"Content-Disposition":"attachment; filename=jarvis-assessment.pdf"})
dist=ROOT/"frontend"/"dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist,html=True),name="frontend")
