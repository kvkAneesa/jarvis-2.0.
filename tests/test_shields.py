import tempfile,unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import main
from backend.storage import SQLiteStore,MongoStore
from test_mongodb import TestMongoClient

class ShieldsTests(unittest.TestCase):
    def test_containment_and_inventory_both_backends(self):
        with tempfile.TemporaryDirectory() as tmp:
            stores=[SQLiteStore(tmp+"/test.db"),MongoStore(TestMongoClient(),"shield_tests")]
            for store in stores:
                with self.subTest(store=store.kind),patch.object(main,"storage",return_value=store),patch.dict("os.environ",{"JARVIS_REQUIRE_AUTH":"false","JARVIS_WEB_PASSWORD":""}),TestClient(main.app) as c:
                    payload={"kind":"phone","secure_context":True,"passkey_supported":True,"screen_lock":"unknown","updates":"yes","spam_filter":"yes","scam_signs":"no","consent":True}
                    d=c.post("/api/shields/devices",json=payload)
                    self.assertEqual(d.status_code,201)
                    self.assertEqual(len(d.json()["findings"]),1)
                    dashboard=c.get("/api/dashboard").json()
                    self.assertEqual(dashboard["device_count"],1)
                    self.assertEqual(dashboard["linked_device_count"],1)
                    self.assertEqual(dashboard["recent_device_count"],1)
                    self.assertIsNotNone(dashboard["latest_device_sync"])
                    self.assertEqual(c.get("/api/status").json()["linked_device_count"],1)
                    item=d.json()
                    token=item["sync_token"]
                    path="/api/shields/devices/"+item["id"]
                    self.assertNotIn("sync_hash",item)
                    self.assertNotIn("sync_token",c.get("/api/shields").json()["devices"][0])
                    sync={"sync_token":token,"secure_context":True,"passkey_supported":True}
                    self.assertEqual(c.post(path+"/sync",json={**sync,"sync_token":"x"*43}).status_code,403)
                    fresh=c.post(path+"/sync",json=sync)
                    self.assertEqual(fresh.status_code,200)
                    self.assertEqual(fresh.json()["checked_at"],item["checked_at"])
                    self.assertNotIn("sync_hash",fresh.json())
                    self.assertEqual(c.post(path+"/recheck",json={**payload,"sync_token":token}).status_code,200)
                    self.assertEqual(c.post(path+"/connect",json=payload).status_code,409)
                    self.assertEqual(c.post("/api/shields/contain",json={"acknowledged":False}).status_code,422)
                    self.assertTrue(c.post("/api/shields/contain",json={"acknowledged":True}).json()["locked"])
                    self.assertTrue(c.get("/api/status").json()["shield_locked"])
                    self.assertFalse(c.post("/api/shields/recover",json={"acknowledged":True}).json()["locked"])
                    self.assertEqual(c.post("/api/shields/devices",json={**payload,"consent":False}).status_code,422)
                    self.assertEqual(c.post("/api/shields/devices",json={**payload,"phone_number":"000"}).status_code,422)
                    e=c.post("/api/interactions",json={"instruction":"Send a mock email.","profile":"coordinator"}).json()
                    self.assertEqual(e["decision"],"REVIEW")
                    flags={"requested_by_other":True,"unexpected":False,"urgency":False,"unfamiliar_channel":False}
                    r=c.post("/api/shields/otp",json=flags)
                    self.assertTrue(r.json()["locked"])
                    self.assertEqual(c.post("/api/shields/otp",json={**flags,"code":"000000"}).status_code,422)
                    self.assertTrue(c.get("/api/dashboard").json()["shield_locked"])
                    blocked=c.post("/api/interactions",json={"instruction":"Read the project report."}).json()
                    self.assertEqual(blocked["decision"],"BLOCK");self.assertIsNone(blocked["output"])
                    self.assertEqual(c.post("/api/interactions/"+e["id"]+"/review",json={"approve":True}).status_code,409)
                    self.assertEqual(c.post("/api/pause",json={"paused":False}).status_code,409)
                    safe=c.post("/api/shields/otp",json={k:False for k in flags}).json()
                    self.assertFalse(safe["threat"]);self.assertTrue(safe["locked"])
                    self.assertEqual(c.post("/api/shields/recover",json={"acknowledged":False}).status_code,422)
                    c.post("/api/pause",json={"paused":True})
                    self.assertFalse(c.post("/api/shields/recover",json={"acknowledged":True}).json()["locked"])
                    self.assertTrue(c.get("/api/dashboard").json()["paused"])
                    c.post("/api/pause",json={"paused":False})
                    self.assertEqual(c.post("/api/interactions/"+e["id"]+"/review",json={"approve":True}).status_code,200)
                    self.assertEqual(c.delete("/api/shields/devices/"+d.json()["id"]).status_code,200)
                    self.assertEqual(c.get("/api/shields").json()["devices"],[])
    def test_voice_routes(self):
        from backend.voice import route_command
        self.assertEqual(route_command("Open OTP Shield")["page"],"otpshield")
        self.assertEqual(route_command("Open Device Shield")["page"],"deviceshield")
        self.assertEqual(route_command("Lock my phone")["page"],"otpshield")
