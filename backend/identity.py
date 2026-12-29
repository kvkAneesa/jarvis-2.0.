"""BioShield passkey ceremonies for the existing authenticated demo account.
No camera imagery, biometric templates or biometric secrets enter the backend.
"""
import base64,json,os,secrets,threading,time
from urllib.parse import urlsplit
from fastapi import HTTPException
from webauthn import generate_registration_options,generate_authentication_options,verify_registration_response,verify_authentication_response,options_to_json
from webauthn.helpers.structs import AuthenticatorSelectionCriteria,AuthenticatorAttachment,UserVerificationRequirement,PublicKeyCredentialDescriptor,ResidentKeyRequirement

_lock=threading.Lock()
_pending={}
def enc(v):return base64.urlsafe_b64encode(v).decode().rstrip("=")
def dec(v):return base64.urlsafe_b64decode(v+"="*(-len(v)%4))
def origin_for(request):
    # Explicitly fixed hosted RP; only local development uses loopback origin.
    origin=os.getenv("JARVIS_WEBAUTHN_ORIGIN","https://jarvis-2-0-075x.onrender.com")
    incoming=request.headers.get("origin","")
    if incoming in ("http://localhost:8769","http://127.0.0.1:8769","http://localhost:8000","http://127.0.0.1:8000","http://localhost:5173","http://127.0.0.1:5173") and request.url.hostname in ("localhost","127.0.0.1"):
        origin=incoming
    if incoming and incoming!=origin:raise HTTPException(403,"Origin is not permitted for device verification.")
    return origin,urlsplit(origin).hostname
def issue(kind,origin,challenge):
    key=secrets.token_urlsafe(24);now=time.monotonic()
    with _lock:
        for old in list(_pending):
            if _pending[old][3]<=now:_pending.pop(old)
        if len(_pending)>=128:raise HTTPException(429,"Too many pending device challenges.")
        _pending[key]=(kind,origin,challenge,now+120)
    return key
def consume(key,kind,origin):
    with _lock:found=_pending.pop(key,None)
    if not found or found[0]!=kind or found[1]!=origin or found[3]<time.monotonic():
        raise HTTPException(400,"Challenge expired, invalid or already used. Start again.")
    return found[2]
def list_devices(store):
    return store.read(lambda t:t.devices())
def begin(store,request,kind):
    origin,rp=origin_for(request);rows=list_devices(store);challenge=secrets.token_bytes(32)
    descriptors=[PublicKeyCredentialDescriptor(id=dec(d["id"])) for d in rows]
    if kind=="register":
        if len(rows)>=8:raise HTTPException(409,"Device limit reached.")
        options=generate_registration_options(rp_id=rp,rp_name="JARVIS BioShield",user_id=b"jarvis-demo-operator",user_name="jarvis",user_display_name="JARVIS operator",challenge=challenge,exclude_credentials=descriptors,authenticator_selection=AuthenticatorSelectionCriteria(authenticator_attachment=AuthenticatorAttachment.PLATFORM,resident_key=ResidentKeyRequirement.PREFERRED,user_verification=UserVerificationRequirement.REQUIRED))
    else:
        if not rows:raise HTTPException(409,"Register a device first.")
        options=generate_authentication_options(rp_id=rp,challenge=challenge,allow_credentials=descriptors,user_verification=UserVerificationRequirement.REQUIRED)
    return {"challenge_id":issue(kind,origin,challenge),"options":json.loads(options_to_json(options))}
def finish(store,request,kind,challenge_id,credential):
    origin,rp=origin_for(request);challenge=consume(challenge_id,kind,origin)
    try:
        if kind=="register":
            verified=verify_registration_response(credential=credential,expected_challenge=challenge,expected_rp_id=rp,expected_origin=origin,require_user_verification=True)
            device={"id":enc(verified.credential_id),"public_key":enc(verified.credential_public_key),"sign_count":verified.sign_count,"created_at":int(time.time())}
            def work(t):
                if len(t.devices())>=8:raise HTTPException(409,"Device limit reached.")
                if any(x["id"]==device["id"] for x in t.devices()):raise HTTPException(409,"Device already registered.")
                t.save_device(device)
            store.write(work)
            return {"verified":True,"message":"Device passkey registered and verified."}
        def check(t):
            device=next((d for d in t.devices() if d["id"]==credential.get("id")),None)
            if not device:raise HTTPException(404,"Registered device not found.")
            result=verify_authentication_response(credential=credential,expected_challenge=challenge,expected_rp_id=rp,expected_origin=origin,credential_public_key=dec(device["public_key"]),credential_current_sign_count=device["sign_count"],require_user_verification=True)
            device["sign_count"]=result.new_sign_count;device["last_verified"]=int(time.time());t.save_device(device)
        store.write(check)
        return {"verified":True,"message":"Cryptographic device assertion verified. No biometric method is disclosed."}
    except HTTPException:raise
    except Exception:raise HTTPException(400,"Device verification failed.") from None
