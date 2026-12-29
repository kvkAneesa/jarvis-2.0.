"""Smoke test on a disposable local server. No real phone or OTP data is used."""
import os
from playwright.sync_api import sync_playwright,expect
URL="http://127.0.0.1:8769/"
def main():
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.getenv("JARVIS_TEST_CHROMIUM","/usr/bin/chromium"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        page=browser.new_page(viewport={"width":1440,"height":900})
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(URL,wait_until="domcontentloaded")
        expect(page.get_by_role("button",name="Launch Command Center")).to_be_visible()
        assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--obsidian').trim()")=="#010302"
        page.get_by_role("button",name="Launch Command Center").click()
        nav=page.locator(".sidebar nav")
        for name,heading in [("Agent Lab","Agent Lab"),("Sentinel","JARVIS Sentinel"),("Threat Lab","Threat Lab"),("Human Approvals","Approval Center"),("Permissions","Permission Governance"),("Intelligence Reports","Intelligence Reports"),("Public Security Feeds","Public Security Feeds"),("BioShield","BioShield"),("Device Shield","Device Shield"),("OTP Shield","OTP Shield"),("Command Center","Security Command Center")]:
            nav.get_by_role("button",name=name).click()
            expect(page.get_by_role("heading",name=heading,exact=True)).to_be_visible()
        nav.get_by_role("button",name="Device Shield").click()
        page.get_by_role("button",name="Add device").click()
        page.get_by_label("I consent to saving").check()
        page.get_by_role("button",name="Check and add device").click()
        expect(page.get_by_text("Device posture checked and saved.")).to_be_visible()
        expect(page.get_by_role("heading",name="phone 1")).to_be_visible()
        nav.get_by_role("button",name="OTP Shield").click()
        page.get_by_label("Someone requests the verification code").check()
        page.get_by_role("button",name="Assess scenario").click()
        expect(page.get_by_role("heading",name="CONTAINMENT ACTIVE")).to_be_visible()
        expect(page.get_by_role("button",name="Review alert")).to_be_visible()
        page.screenshot(path="/tmp/jarvis-otp-emerald.png")
        nav.get_by_role("button",name="Command Center").click()
        expect(page.get_by_text("OTP Shield containment active — simulated operations locked.")).to_be_visible()
        page.screenshot(path="/tmp/jarvis-command-emerald.png")
        nav.get_by_role("button",name="OTP Shield").click()
        page.on("dialog",lambda d:d.accept())
        page.get_by_role("button",name="Acknowledge & release").click()
        expect(page.get_by_role("heading",name="Containment ready")).to_be_visible()
        page.get_by_role("button",name="Open JARVIS voice assistant").click()
        expect(page.get_by_role("region",name="JARVIS voice assistant")).to_be_visible()
        page.get_by_role("button",name="Close assistant").click()
        page.set_viewport_size({"width":390,"height":844})
        page.goto(URL+"#deviceshield")
        expect(page.get_by_role("heading",name="Device Shield",exact=True)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth+2")
        page.locator(".shield-hero").evaluate("(el) => el.getAnimations({subtree:true}).filter(a=>a.effect.getTiming().iterations!==Infinity).forEach(a=>a.finish())")
        page.locator(".content .enter").evaluate("(el) => el.getAnimations().forEach(a=>a.finish())")
        page.screenshot(path="/tmp/jarvis-device-mobile.png")
        assert not errors,errors
        print("PASS: all 12 workspace/landing pages, new device record, OTP lock/recovery, assistant, mobile width; no page errors.")
        browser.close()
if __name__=="__main__":main()
