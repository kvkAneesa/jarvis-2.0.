"""Consent-based browser posture and synthetic OTP safety circuit."""
from datetime import datetime,timezone
from uuid import uuid4
import hashlib,hmac,secrets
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
    spam_filter:Literal["yes","no","unknown"]="unknown"
    scam_signs:Literal["yes","no","unknown"]="unknown"
    consent:Literal[True]
class SyncPosture(BaseModel):
    model_config=ConfigDict(extra="forbid")
    sync_token:str=Field(min_length=32,max_length=100)
    secure_context:StrictBool
    passkey_supported:StrictBool
class Recheck(Posture):
    sync_token:str=Field(min_length=32,max_length=100)
def token_hash(token):return hashlib.sha256(token.encode()).hexdigest()
def public_device(d):return {k:v for k,v in d.items() if k!="sync_hash"}
def public_state(t):
    s=state(t)
    return {**s,"devices":[{**public_device(d),"linked":bool(d.get("sync_hash"))} for d in s["devices"]]}
def sync_summary(s):
    linked=[d for d in s["devices"] if d.get("sync_hash")]
    stamps=[]
    for d in linked:
        try:
            stamp=datetime.fromisoformat(d["last_sync"])
            if stamp.tzinfo is not None:stamps.append(stamp)
        except (KeyError,ValueError,TypeError):continue
    current=datetime.now(timezone.utc)
    return {"linked_device_count":len(linked),"recent_device_count":sum(0<=(current-x).total_seconds()<150 for x in stamps),"latest_device_sync":max(stamps).isoformat() if stamps else None}
def get_device(s,device_id):
    d=next((d for d in s["devices"] if d["id"]==device_id),None)
    if d is None:raise HTTPException(404,"Device record not found.")
    return d
def verify_token(d,token):
    if not d.get("sync_hash") or not hmac.compare_digest(d["sync_hash"],token_hash(token)):
        raise HTTPException(403,"This browser is not linked to this record.")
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
    if req.spam_filter!="yes":findings.append("Spam protection setting is not confirmed.")
    if req.scam_signs=="yes":findings.append("You reported a possible suspicious message or call.")
    elif req.scam_signs=="unknown":findings.append("Scam warning signs have not been reviewed.")
    return {"id":str(uuid4()),"kind":req.kind,"checked_at":now(),"last_sync":now(),"findings":findings,"status":"Review recommended" if findings else "No issues in checked indicators","checks":req.model_dump(exclude={"consent","sync_token"}),"spam_detection":"Not tested — browser cannot read messages or calls"}
def register(t,req):
    s=state(t)
    if len(s["devices"])>=20:raise HTTPException(409,"Device inventory limit reached. Remove an old record.")
    d=assess_device(req);token=secrets.token_urlsafe(32);d["sync_hash"]=token_hash(token)
    s["devices"].append(d);add_event(s,"device","Browser posture recorded: "+d["status"]);t.save_shield(s);return {**public_device(d),"sync_token":token,"linked":True}
def connect(t,device_id,req):
    s=state(t);d=get_device(s,device_id)
    if d.get("sync_hash"):raise HTTPException(409,"This record is already linked. Use its original browser or remove and re-enroll.")
    if d["kind"]!=req.kind:raise HTTPException(422,"Device type must match the existing record.")
    token=secrets.token_urlsafe(32);new=assess_device(req);new["id"]=device_id;new["sync_hash"]=token_hash(token)
    d.update(new);add_event(s,"device","Existing device record linked and rechecked.");t.save_shield(s)
    return {**public_device(d),"sync_token":token,"linked":True}
def recheck(t,device_id,req):
    s=state(t);d=get_device(s,device_id);verify_token(d,req.sync_token)
    if d["kind"]!=req.kind:raise HTTPException(422,"Device type must match the linked record.")
    updated=assess_device(req);updated["id"]=device_id
    d.update(updated);add_event(s,"device","Device review completed: "+d["status"]);t.save_shield(s)
    return {**public_device(d),"linked":True}
def heartbeat(t,device_id,req):
    s=state(t);d=get_device(s,device_id);verify_token(d,req.sync_token)
    # Only live browser indicators are refreshed; self-reported checklist stays dated.
    d["last_sync"]=now()
    d["live_browser"]={"secure_context":req.secure_context,"passkey_supported":req.passkey_supported}
    t.save_shield(s)
    return {**public_device(d),"linked":True}
def remove(t,device_id):
    s=state(t);s["devices"]=[d for d in s["devices"] if d["id"]!=device_id];add_event(s,"device","Device record removed.");t.save_shield(s);return public_state(t)
def otp(t,req):
    s=state(t);flags=req.model_dump()
    reasons=[label for field,label in [("requested_by_other","A third party requests a verification code"),("unexpected","Unexpected verification request"),("urgency","Pressure or urgency"),("unfamiliar_channel","Unfamiliar message channel")] if flags[field]]
    threat=flags["requested_by_other"] or sum(flags.values())>=2
    if threat:s["locked"]=True
    add_event(s,"otp","Synthetic OTP warning; containment engaged." if threat else "Synthetic OTP scenario: insufficient warning indicators.")
    t.save_shield(s);return {"threat":threat,"locked":s["locked"],"reasons":reasons,"synthetic":True}
def manual_containment(t):
    s=state(t);s["locked"]=True
    add_event(s,"manual_containment","Operator activated mock-action containment.");t.save_shield(s);return public_state(t)
def recover(t):
    s=state(t);s["locked"]=False;add_event(s,"recovery","Operator acknowledged synthetic alert; containment released.");t.save_shield(s);return public_state(t)
