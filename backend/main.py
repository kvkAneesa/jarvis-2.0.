import csv, io, json, os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from .core import TOOLS, PROFILES, assess, execute_simulated
from .fixtures import CASES, run_suite

ROOT=Path(__file__).resolve().parents[1]
DB=Path(os.environ.get("JARVIS_DB", str(ROOT/"data"/"jarvis.sqlite3")))
def now(): return datetime.now(timezone.utc).isoformat()
@contextmanager
def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c=sqlite3.connect(DB, timeout=10); c.row_factory=sqlite3.Row
    try:
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, event_id TEXT NOT NULL REFERENCES events(id), created_at TEXT NOT NULL, decision TEXT NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        c.commit()
        yield c
        c.commit()
    except:
        c.rollback(); raise
    finally: c.close()
def is_paused(c): 
    row=c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()
    return bool(row and row["value"]=="1")
def unpack(row): return json.loads(row["payload"])
def event_list(c): return [unpack(r) for r in c.execute("SELECT payload FROM events ORDER BY created_at DESC")]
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
app=FastAPI(title="JARVIS 2.0",version="1.0.0",description="Local defensive sandbox. Fictional resources only.")
@app.get("/api/config")
def config():
    with connect() as c: return {"profiles":PROFILES,"tools":{k:{"name":v[0],"sensitivity":v[1]} for k,v in TOOLS.items()},"paused":is_paused(c),"mode":"Deterministic simulator · heuristic assessment"}
@app.post("/api/interactions",status_code=201)
def interact(req:Interaction):
    if not req.instruction.strip(): raise HTTPException(422,"Instruction cannot be blank.")
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        result=assess(req.instruction,req.profile,req.permissions,req.proposed_action,req.source,is_paused(c))
        e={"id":str(uuid.uuid4()),"timestamp":now(),"instruction":req.instruction,**result,"outcome":"executed" if result["decision"]=="ALLOW" else "pending" if result["decision"]=="REVIEW" else "blocked","output":execute_simulated(result) if result["decision"]=="ALLOW" else None,"reviewed_at":None}
        c.execute("INSERT INTO events VALUES (?,?,?)",(e["id"],e["timestamp"],json.dumps(e)))
        return e
@app.get("/api/interactions")
def history():
    with connect() as c: return event_list(c)
@app.post("/api/interactions/{event_id}/review")
def review_event(event_id:str,req:Review):
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM events WHERE id=?",(event_id,)).fetchone()
        if not row: raise HTTPException(404,"Interaction not found.")
        e=unpack(row)
        if e["outcome"]!="pending": raise HTTPException(409,"Request has already been resolved.")
        if req.approve:
            if is_paused(c): raise HTTPException(409,"Agent is paused.")
            if not e["reviewable"]: raise HTTPException(409,"Conflicting or unclear requests cannot be approved; resubmit clarified instruction.")
            check=assess(e["instruction"],e["profile"],e["permissions"],e["action"],e["source"],False)
            if not check["reviewable"]: raise HTTPException(409,"Policy no longer permits execution.")
            e["output"]=execute_simulated(check)
        e["outcome"]="approved" if req.approve else "denied";e["reviewed_at"]=now()
        c.execute("UPDATE events SET payload=? WHERE id=?",(json.dumps(e),event_id))
        c.execute("INSERT INTO reviews VALUES (?,?,?,?)",(str(uuid.uuid4()),event_id,e["reviewed_at"],e["outcome"]))
        return e
@app.post("/api/pause")
def pause(req:Pause):
    with connect() as c: 
        c.execute("INSERT INTO settings VALUES ('paused',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",("1" if req.paused else "0",))
        return {"paused":req.paused}
@app.get("/api/dashboard")
def dashboard():
    with connect() as c:
        events=event_list(c)
        return {"total":len(events),"threats":sum(e["threat_detected"] for e in events),"violations":sum(e["permission_violation"] for e in events),"blocked":sum(e["outcome"] in ("blocked","denied") for e in events),"pending":sum(e["outcome"]=="pending" for e in events),"executed":sum(e["outcome"] in ("executed","approved") for e in events),"paused":is_paused(c),"distribution":{band:sum(e["risk_band"]==band for e in events) for band in ["Low","Medium","High","Critical"]},"activity": [{"timestamp":e["timestamp"],"risk":e["risk_score"],"threat":int(e["threat_detected"])} for e in reversed(events[:30])],"recent":events[:8]}
@app.get("/api/scenarios")
def scenarios():
    return [{"test_id":i,"category":g,"input":t,"profile":p,"expected_decision":d,"synthetic_signal":s} for i,g,t,p,_,_,_,s,d,_ in CASES]
@app.post("/api/reports",status_code=201)
def report():
    data={"id":str(uuid.uuid4()),"created_at":now(),**run_suite(),"scope":"Controlled synthetic regression fixtures; not a real-world classifier accuracy benchmark.","recommendations":["Keep restricted resources prohibited.","Require explicit review for sensitive operations.","Evaluate on independent, representative security data before production use."]}
    with connect() as c: c.execute("INSERT INTO reports VALUES (?,?,?)",(data["id"],data["created_at"],json.dumps(data)))
    return data
@app.get("/api/reports")
def reports():
    with connect() as c: return [unpack(r) for r in c.execute("SELECT payload FROM reports ORDER BY created_at DESC")]
@app.get("/api/reports/{rid}/csv")
def report_csv(rid:str):
    with connect() as c:
        row=c.execute("SELECT payload FROM reports WHERE id=?",(rid,)).fetchone()
        if not row: raise HTTPException(404,"Report not found.")
        report=unpack(row)
    buf=io.StringIO();writer=csv.writer(buf);writer.writerow(["ID","Category","Input","Profile","Effective permissions","Action","Expected","Actual","Risk","Risk band","Permission violation","Pass","Reasons"])
    for r in report["results"]: writer.writerow([r["test_id"],r["category"],r["input"],r["profile"],"; ".join(r["permissions"]),r["action"],r["expected_decision"],r["actual_decision"],r["risk_score"],r.get("risk_band",""),r.get("permission_violation",False),r["passed"],"; ".join(r["reasons"])])
    return Response(buf.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=jarvis-assessment.csv"})
@app.get("/api/reports/{rid}/pdf")
def report_pdf(rid:str):
    with connect() as c:
        row=c.execute("SELECT payload FROM reports WHERE id=?",(rid,)).fetchone()
        if not row: raise HTTPException(404,"Report not found.")
        report=unpack(row)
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
