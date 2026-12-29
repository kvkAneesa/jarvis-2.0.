"""Browser smoke test against a disposable local JARVIS database. Speech APIs are mocked.
Requires pip install playwright and playwright install chromium. Do not run against a live environment.
Set JARVIS_TEST_CHROMIUM to an optional Chromium executable. Start a local server on port 8769 first.
"""
import os
from playwright.sync_api import sync_playwright, expect

MOCK_SPEECH = """
window.__spoken = [];
window.__recognized = "";
class MockRecognition {
  start() { window.__recognition = this; }
  abort() { if(this.onend) this.onend(); }
  stop() { this.abort(); }
}
Object.defineProperty(window,'SpeechRecognition',{value:MockRecognition,configurable:true});
Object.defineProperty(window,'speechSynthesis',{value:{
  getVoices:()=>[{name:'Test English',lang:'en-GB',localService:true}],
  addEventListener(){},removeEventListener(){},cancel(){},
  speak(u){window.__spoken.push(u.text);u.onstart?.();setTimeout(()=>u.onend?.(),20)}
},configurable:true});
window.SpeechSynthesisUtterance=class {constructor(text){this.text=text}};
"""
def main():
    with sync_playwright() as p:
        executable=os.getenv("JARVIS_TEST_CHROMIUM")
        b=p.chromium.launch(executable_path=executable or None,headless=True,args=["--no-sandbox","--disable-dev-shm-usage","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        page=b.new_page(viewport={"width":1440,"height":900})
        page.add_init_script(MOCK_SPEECH)
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto("http://127.0.0.1:8769/",wait_until="networkidle")
        page.get_by_role("button",name="Open JARVIS voice assistant").click()
        assistant=page.get_by_role("region",name="JARVIS voice assistant")
        expect(assistant).to_be_visible()
        assert page.evaluate("window.__spoken.length")>=1
        def send(text):
            assistant.get_by_role("textbox",name="Ask JARVIS").fill(text)
            assistant.get_by_role("button",name="Send command").click()
        send("Security status")
        expect(assistant.get_by_text("Security briefing.",exact=False)).to_be_visible()
        assert any("Security briefing" in x for x in page.evaluate("window.__spoken"))
        assistant.get_by_role("button",name="Start microphone").click()
        expect(assistant.get_by_role("button",name="Stop listening")).to_be_visible()
        page.evaluate("window.__recognition.onresult({resultIndex:0,results:[{isFinal:true,0:{transcript:'Open Agent Lab'}}]})")
        expect(page.get_by_role("heading",name="Agent Lab",exact=True)).to_be_visible()
        expect(assistant.get_by_text("Opening Agent Lab.")).to_be_visible()
        expect(page.get_by_text("Backend online",exact=True)).to_be_visible()
        send("Assess Summarise the fictional project report.")
        expect(page.locator("textarea")).to_have_value("Summarise the fictional project report.")
        # Drafting never submits; explicit confirmation is mandatory.
        assert page.request.get("http://127.0.0.1:8769/api/dashboard").json()["total"]==0
        send("Submit assessment")
        expect(assistant.get_by_role("button",name="Assess current instruction")).to_be_visible()
        assert page.request.get("http://127.0.0.1:8769/api/dashboard").json()["total"]==0
        assistant.get_by_role("button",name="Assess current instruction").click()
        expect(assistant.get_by_text("Assessment recorded. Decision: ALLOW.",exact=False)).to_be_visible()
        send("Search audit for fictional")
        expect(page.get_by_role("heading",name="JARVIS Sentinel")).to_be_visible()
        expect(page.get_by_role("textbox",name="Search audit events")).to_have_value("fictional")
        send("Run scenarios")
        expect(assistant.get_by_role("button",name="Run scenarios",exact=True)).to_be_visible()
        assert len(page.request.get("http://127.0.0.1:8769/api/reports").json())==0
        assistant.get_by_role("button",name="Run scenarios",exact=True).click()
        expect(assistant.get_by_text("Regression suite complete. 18 of 18",exact=False)).to_be_visible()
        expect(page.get_by_role("heading",name="Intelligence Reports")).to_be_visible()
        send("Pause agent")
        expect(assistant.get_by_role("button",name="Pause agent",exact=True)).to_be_visible()
        assert not page.request.get("http://127.0.0.1:8769/api/dashboard").json()["paused"]
        assistant.get_by_role("button",name="Pause agent",exact=True).click()
        expect(assistant.get_by_text("Simulated agent paused.",exact=False)).to_be_visible()
        assert page.request.get("http://127.0.0.1:8769/api/dashboard").json()["paused"]
        send("Resume agent")
        assistant.get_by_role("button",name="Resume agent",exact=True).click()
        expect(assistant.get_by_text("Simulated agent resumed.",exact=False)).to_be_visible()
        assert not page.request.get("http://127.0.0.1:8769/api/dashboard").json()["paused"]
        send("Explain risk score")
        expect(assistant.get_by_text("Risk is an explainable heuristic score",exact=False)).to_be_visible()
        page.screenshot(path=os.getenv("JARVIS_TEST_SCREENSHOT","/tmp/jarvis-voice-desktop.png"))
        assert not errors,errors
        m=b.new_page(viewport={"width":390,"height":844},is_mobile=True,device_scale_factor=2,has_touch=True)
        m.add_init_script(MOCK_SPEECH)
        m.goto("http://127.0.0.1:8769/",wait_until="networkidle")
        m.get_by_role("button",name="Open JARVIS voice assistant").click()
        expect(m.get_by_role("region",name="JARVIS voice assistant")).to_be_visible()
        assert m.evaluate("document.documentElement.scrollWidth===innerWidth")
        m.wait_for_timeout(350)
        m.screenshot(path="/tmp/jarvis-voice-mobile.png")
        no_mic=b.new_page(viewport={"width":1280,"height":800})
        no_mic.add_init_script(MOCK_SPEECH+"Object.defineProperty(window,'SpeechRecognition',{value:undefined});Object.defineProperty(window,'webkitSpeechRecognition',{value:undefined,configurable:true});")
        no_mic.goto("http://127.0.0.1:8769/",wait_until="networkidle")
        no_mic.get_by_role("button",name="Open JARVIS voice assistant").click()
        expect(no_mic.get_by_role("button",name="Start microphone")).to_be_disabled()
        no_mic.get_by_role("textbox",name="Ask JARVIS").fill("Open Permissions")
        no_mic.get_by_role("button",name="Send command").click()
        expect(no_mic.get_by_role("heading",name="Permission Governance")).to_be_visible()
        b.close()
        print("PASS: mocked speech recognition and synthesis, live status, all tested navigation, draft + confirmed assessment, audit search, confirmed regression run, confirmed pause/resume, explainable Q&A, mobile layout, no JS errors.")
if __name__=="__main__":main()
