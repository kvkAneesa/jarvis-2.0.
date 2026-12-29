import asyncio, base64, binascii, csv, hmac, io, logging, os, uuid, sqlite3, json
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from dotenv import load_dotenv
from pymongo.errors import PyMongoError
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from .core import TOOLS, PROFILES, assess, execute_simulated
from .fixtures import CASES, run_suite
from .storage import get_store, StorageUnavailable
from .intelligence import listing, refresh
from . import voice, identity, chatbot, shields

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
    async def check_chat():
        status=await asyncio.to_thread(chatbot.verify_connection)
        logging.getLogger("uvicorn.error").info("OpenAI model metadata check: %s",status)
    chat_task=asyncio.create_task(check_chat())
    logging.getLogger("uvicorn.error").info("Voice transcription configured: %s", voice.configured())
    if os.getenv("JARVIS_PUBLIC_FEEDS_AUTOSYNC", "false").lower() in {"true","yes","1"}:
        task=asyncio.create_task(startup_feeds())
    try: yield
    finally:
        if not chat_task.done():
            chat_task.cancel()
            try:await chat_task
            except asyncio.CancelledError:pass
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
        locked=shields.state(t)["locked"]
        result=assess(req.instruction,req.profile,req.permissions,req.proposed_action,req.source,t.paused() or locked)
        if locked:result["reasons"].append("OTP Shield containment is active; simulated execution prohibited.")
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
            if shields.state(t)["locked"]:raise HTTPException(409,"OTP Shield containment is active.")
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
        if not req.paused and shields.state(t)["locked"]:raise HTTPException(409,"Resolve OTP Shield containment first.")
        t.set_paused(req.paused)
        return {"paused":req.paused}
    return storage().write(work)
@app.get("/api/status")
def runtime_status():
    def work(t):
        shield=shields.state(t)
        return {"paused":t.paused(),"shield_locked":shield["locked"],"device_count":len(shield["devices"]),**shields.sync_summary(shield),"pending":t.pending_count()}
    return storage().read(work)
@app.get("/api/dashboard")
def dashboard():
    def work(t):
        groups,events=t.dashboard_data()
        shield=shields.state(t)
        count=lambda predicate:sum(g["count"] for g in groups if predicate(g))
        return {"total":count(lambda g:True),"threats":count(lambda g:g["threat"]),"violations":count(lambda g:g["violation"]),
                "blocked":count(lambda g:g["outcome"] in ("blocked","denied")),"pending":count(lambda g:g["outcome"]=="pending"),
                "executed":count(lambda g:g["outcome"] in ("executed","approved")),"paused":t.paused(),"shield_locked":shield["locked"],"device_count":len(shield["devices"]),**shields.sync_summary(shield),
                "distribution":{band:count(lambda g:g["band"]==band) for band in ["Low","Medium","High","Critical"]},
                "activity":[{"timestamp":e["timestamp"],"risk":e["risk_score"],"threat":int(e["threat_detected"])} for e in reversed(events)],
                "recent":events[:8]}
    return storage().read(work)
class VoiceCommand(BaseModel):
    model_config=ConfigDict(extra="forbid")
    transcript:str=Field(min_length=1,max_length=2200)
    source:Literal["microphone","typed"]="typed"
    allow_ai:bool=False

class DeviceResponse(BaseModel):
    model_config=ConfigDict(extra="forbid")
    challenge_id:str=Field(min_length=10,max_length=80)
    credential:dict
class DeviceRevoke(BaseModel):
    id:str=Field(min_length=1,max_length=2048)

@app.get("/api/shields")
def shield_status():return storage().read(shields.public_state)
@app.post("/api/shields/devices",status_code=201)
def shield_enroll(req:shields.Posture):return storage().write(lambda t:shields.register(t,req))
@app.post("/api/shields/devices/{device_id}/connect")
def shield_connect(device_id:str,req:shields.Posture):return storage().write(lambda t:shields.connect(t,device_id,req))
@app.post("/api/shields/devices/{device_id}/recheck")
def shield_recheck(device_id:str,req:shields.Recheck):return storage().write(lambda t:shields.recheck(t,device_id,req))
@app.post("/api/shields/devices/{device_id}/sync")
def shield_sync(device_id:str,req:shields.SyncPosture):return storage().write(lambda t:shields.heartbeat(t,device_id,req))
@app.delete("/api/shields/devices/{device_id}")
def shield_remove(device_id:str):return storage().write(lambda t:shields.remove(t,device_id))
@app.post("/api/shields/otp")
def shield_otp(req:shields.OTPScenario):return storage().write(lambda t:shields.otp(t,req))
@app.post("/api/shields/contain")
def shield_contain(req:shields.Recovery):return storage().write(shields.manual_containment)
@app.post("/api/shields/recover")
def shield_recover(req:shields.Recovery):return storage().write(shields.recover)

@app.get("/api/identity/devices")
def identity_devices():
    return [{"id":d["id"],"created_at":d["created_at"],"last_verified":d.get("last_verified")} for d in identity.list_devices(storage())]

@app.post("/api/identity/{kind}/options")
def identity_options(kind:Literal["register","verify"],request:Request):
    return identity.begin(storage(),request,kind)

@app.post("/api/identity/{kind}/finish")
def identity_finish(kind:Literal["register","verify"],req:DeviceResponse,request:Request):
    if len(json.dumps(req.credential))>20000:raise HTTPException(413,"Credential response too large.")
    return identity.finish(storage(),request,kind,req.challenge_id,req.credential)

@app.post("/api/identity/revoke")
def identity_revoke(req:DeviceRevoke):
    storage().write(lambda t:t.revoke_device(req.id))
    return {"revoked":True}

@app.get("/api/assistant/capabilities")
def voice_capabilities():
    return {"command_backend":True,"server_transcription_configured":voice.configured(),"max_record_seconds":voice.MAX_SECONDS,"voice_audio_retained":False,"chat_api_configured":chatbot.configured(),"chat_api_status":chatbot.connection_status()}

@app.post("/api/assistant/transcribe")
async def voice_transcription(request:Request):
    if request.headers.get("content-type","").split(";")[0].strip().lower() not in ("audio/wav","audio/x-wav"):
        raise HTTPException(415,"Expected WAV audio.")
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>voice.MAX_WAV_BYTES:raise HTTPException(413,"Record up to ten seconds.")
        data.extend(chunk)
    try: pcm=voice.validate_wav(data)
    except ValueError as e:raise HTTPException(422,str(e)) from None
    try: transcript=await asyncio.to_thread(voice.transcribe,pcm)
    except voice.VoiceUnavailable:raise HTTPException(503,"Server speech recognition unavailable; use browser speech or type.") from None
    except voice.VoiceBusy:raise HTTPException(429,"Speech processor busy; try again.") from None
    return {"transcript":transcript,"source":"microphone","engine":"vosk"}

@app.post("/api/assistant/command")
def voice_command(req:VoiceCommand):
    if not req.transcript.strip():raise HTTPException(422,"No speech or text detected.")
    command=voice.route_command(req.transcript)
    kind=command["kind"]
    if kind=="help":
        if req.transcript.strip().lower().rstrip("?.!") in {"help","what can you do","jarvis help"}:return {"command":command,"reply":voice.HELP,"mode":"command"}
        reply,mode=chatbot.answer(req.transcript,req.allow_ai)
        return {"command":command,"reply":reply,"mode":mode}
    if kind=="explain":
        if req.allow_ai and chatbot.configured():
            reply,mode=chatbot.answer(req.transcript,True)
            if mode=="ai":return {"command":command,"reply":reply,"mode":mode}
        return {"command":command,"reply":voice.EXPLANATIONS[command["topic"]],"mode":"local"}
    if kind in ("status","latest"):
        data=dashboard()
        if kind=="status":
            reply=f"Security briefing. Agent {'paused' if data['paused'] else 'active'}. {data['total']} recorded interactions, {data['threats']} threat signals, {data['blocked']} blocked or denied actions, and {data['pending']} pending approvals. These are sandbox counts."
        else:
            e=data["recent"][0] if data["recent"] else None
            reply=f"Latest assessment: {e['decision']}. Risk score {e['risk_score']} out of 100, {e['risk_band']} risk. Outcome: {e['outcome'].replace('_',' ')}." if e else "No assessments recorded yet. Open Agent Lab to submit a fictional task."
        return {"command":command,"reply":reply}
    return {"command":command,"reply":None}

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
