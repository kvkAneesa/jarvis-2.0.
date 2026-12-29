"""Disposable local browser test with a virtual WebAuthn authenticator.
No real biometrics are collected. The real signed registration/assertion is verified by FastAPI.
"""
import os,base64,hashlib,json,struct
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import ec
from playwright.sync_api import sync_playwright, expect
URL="http://localhost:8769/"
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.environ["JARVIS_TEST_CHROMIUM"],headless=True,args=["--no-sandbox","--disable-dev-shm-usage","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    page=b.new_page(viewport={"width":1440,"height":900})
    # Isolate WebAuthn from the graphics process in headless CI.
    page.add_init_script("window.IntersectionObserver=class { constructor() {} observe() {} disconnect() {} unobserve() {} };")
    session=page.context.new_cdp_session(page)
    session.send("WebAuthn.enable")
    authenticator=session.send("WebAuthn.addVirtualAuthenticator",{"options":{"protocol":"ctap2","transport":"internal","hasResidentKey":True,"hasUserVerification":True,"isUserVerified":True,"automaticPresenceSimulation":True}})["authenticatorId"]
    page.goto(URL)
    expect(page.get_by_role("button",name="Verify & enter")).to_be_visible()
    page.get_by_role("button",name="Set up passkey").click()
    expect(page.get_by_text("Passkey verified this visit")).to_be_visible(timeout=15000)
    expect(page.get_by_role("heading",name="Protection controls")).to_be_visible()
    assert len(page.request.get(URL+"api/identity/devices").json())==1
    # The headless virtual authenticator may crash on get(); independently test
    # a real signed assertion using the disposable virtual key, not a real passkey.
    virtual=session.send("WebAuthn.getCredentials",{"authenticatorId":authenticator})["credentials"][0]
    enc=lambda value:base64.urlsafe_b64encode(value).decode().rstrip("=")
    origin=URL.rstrip("/")
    options=page.request.post(URL+"api/identity/verify/options",headers={"Origin":origin},data={}).json()
    client=json.dumps({"type":"webauthn.get","challenge":options["options"]["challenge"],"origin":origin,"crossOrigin":False},separators=(",",":")).encode()
    key=serialization.load_der_private_key(base64.b64decode(virtual["privateKey"]),password=None)
    auth_data=hashlib.sha256(b"localhost").digest()+bytes([5])+struct.pack(">I",virtual["signCount"]+1)
    sig=key.sign(auth_data+hashlib.sha256(client).digest(),ec.ECDSA(hashes.SHA256()))
    cid=enc(base64.b64decode(virtual["credentialId"]))
    assertion={"id":cid,"rawId":cid,"type":"public-key","response":{"clientDataJSON":enc(client),"authenticatorData":enc(auth_data),"signature":enc(sig),"userHandle":None}}
    verified=page.request.post(URL+"api/identity/verify/finish",headers={"Origin":origin},data={"challenge_id":options["challenge_id"],"credential":assertion})
    assert verified.status==200,verified.text()
    assert page.request.get(URL+"api/identity/devices").json()[0]["last_verified"]
    expect(page.get_by_role("link",name="iPhone",exact=True)).to_be_visible()
    page.get_by_role("button",name="OTP Shield",exact=True).click()
    expect(page.get_by_role("heading",name="OTP Shield",exact=True)).to_be_visible()
    mobile=b.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
    mobile.add_init_script("window.IntersectionObserver=class { constructor() {} observe() {} disconnect() {} unobserve() {} };")
    mobile.goto(URL)
    expect(mobile.get_by_role("button",name="Verify & enter")).to_be_visible()
    mobile.wait_for_function("document.documentElement.scrollWidth<=innerWidth+2")
    b.close()
    print("PASS: virtual authenticator registration in UI, real server verification of independent signed test assertion, priority panel, OTP navigation, mobile entry.")
