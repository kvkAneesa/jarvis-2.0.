"""Consent-based browser posture and synthetic OTP safety circuit."""
from datetime import datetime,timezone
from uuid import uuid4
from pydantic import BaseModel,ConfigDict,Field,StrictBool
from typing import Literal
from fastapi import HTTPException

def now():return datetime.now(timezone.utc).isoformat()
def state(t):return t.get_shield() or {"locked":False,"devices":[],"events":[]}
def add_event(s,kind,summary):
    s["events"]=[{"id":str(uuid4()),"timestamp":now(),"kind":kind,"summary":summary},*s["events"]][:50]
class Posture(BaseModel):
    model_config=ConfigDict(extra="forbid")
    kind:Literal["phone","tablet","computer"]
    secure_context:StrictBool
    passkey_supported:StrictBool
    screen_lock:Literal["yes","no","unknown"]
    updates:Literal["yes","no","unknown"]
    consent:Literal[True]
class OTPScenario(BaseModel):
    model_config=ConfigDict(extra="forbid")
    requested_by_other:StrictBool
    unexpected:StrictBool
    urgency:StrictBool
    unfamiliar_channel:StrictBool
class Recovery(BaseModel):
    model_config=ConfigDict(extra="forbid")
    acknowledged:Literal[True]
def assess_device(req):
    findings=[]
    if not req.secure_context:findings.append("Browser is not in a secure context.")
    if not req.passkey_supported:findings.append("Passkey capability is not reported by this browser.")
    if req.screen_lock!="yes":findings.append("Screen lock is absent or not confirmed.")
    if req.updates!="yes":findings.append("Software updates are not confirmed.")
    return {"id":str(uuid4()),"kind":req.kind,"checked_at":now(),"findings":findings,"status":"Review recommended" if findings else "No issues in checked indicators","checks":req.model_dump(exclude={"consent"})}
def register(t,req):
    s=state(t)
    if len(s["devices"])>=20:raise HTTPException(409,"Device inventory limit reached. Remove an old record.")
    d=assess_device(req);s["devices"].append(d);add_event(s,"device","Browser posture recorded: "+d["status"]);t.save_shield(s);return d
def remove(t,device_id):
    s=state(t);s["devices"]=[d for d in s["devices"] if d["id"]!=device_id];add_event(s,"device","Device record removed.");t.save_shield(s);return s
def otp(t,req):
    s=state(t);flags=req.model_dump()
    reasons=[label for field,label in [("requested_by_other","A third party requests a verification code"),("unexpected","Unexpected verification request"),("urgency","Pressure or urgency"),("unfamiliar_channel","Unfamiliar message channel")] if flags[field]]
    threat=flags["requested_by_other"] or sum(flags.values())>=2
    if threat:s["locked"]=True
    add_event(s,"otp","Synthetic OTP warning; containment engaged." if threat else "Synthetic OTP scenario: insufficient warning indicators.")
    t.save_shield(s);return {"threat":threat,"locked":s["locked"],"reasons":reasons,"synthetic":True}
def recover(t):
    s=state(t);s["locked"]=False;add_event(s,"recovery","Operator acknowledged synthetic alert; containment released.");t.save_shield(s);return s
