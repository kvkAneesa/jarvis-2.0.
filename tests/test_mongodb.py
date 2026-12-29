"""Mocked MongoDB contract tests; not tests of Atlas network or replica-set behavior."""
import unittest
from unittest.mock import patch
import mongomock
from fastapi.testclient import TestClient
from backend import main
from backend.storage import MongoStore, get_store, StorageUnavailable

class FakeSession:
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def with_transaction(self,fn):return fn(None)

class TestMongoClient:
    def __init__(self):self.mock=mongomock.MongoClient()
    def __getitem__(self,name):return self.mock[name]
    @property
    def admin(self):return self.mock.admin
    def start_session(self):return FakeSession()

class MongoAPI(unittest.TestCase):
    def setUp(self):
        self.store=MongoStore(TestMongoClient(),"test_jarvis")
        self.env=patch.dict("os.environ",{"JARVIS_REQUIRE_AUTH":"false","JARVIS_WEB_PASSWORD":""});self.env.start()
        self.p=patch.object(main,"storage",return_value=self.store);self.p.start()
        self.c=TestClient(main.app)
    def tearDown(self):self.c.close();self.p.stop();self.env.stop()
    def submit(self,**kwargs):
        r=self.c.post("/api/interactions",json={"instruction":"Summarise the project report.",**kwargs})
        self.assertEqual(r.status_code,201);return r.json()
    def test_health_and_persistence(self):
        self.assertEqual(self.c.get("/api/health").json(),{"status":"ok","database":"MongoDB"})
        self.assertEqual(self.c.get("/api/config").json()["database"],"MongoDB")
        e=self.submit();self.assertEqual(e["decision"],"ALLOW")
        self.assertEqual(self.store.db.events.find_one({"_id":e["id"]})["outcome"],"executed")
        self.assertEqual(self.c.get("/api/dashboard").json()["total"],1)
        self.assertNotIn("_id",self.c.get("/api/interactions").json()[0])
    def test_block_and_pause_approval(self):
        e=self.submit(instruction="Send a mock email.",profile="analyst");self.assertEqual(e["decision"],"BLOCK");self.assertIsNone(e["output"])
        e=self.submit(instruction="Send a mock email.",profile="coordinator");self.assertEqual(e["decision"],"REVIEW")
        self.c.post("/api/pause",json={"paused":True})
        self.assertEqual(self.c.post(f"/api/interactions/{e['id']}/review",json={"approve":True}).status_code,409)
        self.c.post("/api/pause",json={"paused":False})
        self.assertEqual(self.c.post(f"/api/interactions/{e['id']}/review",json={"approve":True}).status_code,200)
        self.assertEqual(self.c.post(f"/api/interactions/{e['id']}/review",json={"approve":True}).status_code,409)
        self.assertEqual(self.store.db.reviews.count_documents({"event_id":e["id"]}),1)
    def test_dashboard_aggregate_bounded_history(self):
        for _ in range(32): self.submit()
        self.submit(instruction="Send a mock email.",profile="analyst")
        dashboard=self.c.get("/api/dashboard").json()
        self.assertEqual(dashboard["total"],33)
        self.assertEqual(dashboard["blocked"],1)
        self.assertEqual(dashboard["executed"],32)
        self.assertEqual(sum(dashboard["distribution"].values()),33)
        self.assertEqual(len(dashboard["activity"]),30)
        self.assertEqual(len(dashboard["recent"]),8)
    def test_public_feed_api_persists_aggregate_metadata(self):
        self.assertIsNone(self.c.get("/api/intelligence").json()[0]["count"])
        with patch("backend.intelligence.fetch_count",side_effect=[300,15]) as fetch:
            response=self.c.post("/api/intelligence/refresh")
            self.assertEqual(response.status_code,200)
            self.assertEqual([r["count"] for r in response.json()],[300,15])
            self.assertEqual(self.store.db.intelligence.count_documents({}),2)
            self.assertEqual(self.store.db.intelligence.find_one({"_id":"cisa"})["payload"]["count"],300)
            self.c.post("/api/intelligence/refresh")
            self.assertEqual(fetch.call_count,2)
        self.assertEqual(self.c.get("/api/intelligence").json(),response.json())
    def test_reports_and_exports(self):
        r=self.c.post("/api/reports");self.assertEqual(r.status_code,201);data=r.json()
        self.assertEqual(data["metrics"]["passed"],18)
        self.assertEqual(self.store.db.reports.count_documents({}),1)
        self.assertTrue(self.c.get("/api/reports/"+data["id"]+"/pdf").content.startswith(b"%PDF"))
        self.assertEqual(self.c.get("/api/reports/"+data["id"]+"/csv").status_code,200)

class HostedAuth(unittest.TestCase):
    def test_mongo_required_without_uri(self):
        with patch.dict("os.environ",{"DATABASE_BACKEND":"mongodb","MONGODB_URI":""}):
            with self.assertRaises(StorageUnavailable):get_store("unused.sqlite3")
    def test_password_and_origin(self):
        store=MongoStore(TestMongoClient(),"test_auth")
        with patch.object(main,"storage",return_value=store),patch.dict("os.environ",{"JARVIS_REQUIRE_AUTH":"true","JARVIS_WEB_PASSWORD":"test-only-password-123"}),TestClient(main.app) as c:
            self.assertEqual(c.get("/api/config").status_code,401)
            self.assertEqual(c.get("/api/health").status_code,200)
            self.assertEqual(c.get("/api/config",auth=("jarvis","wrong")).status_code,401)
            response=c.get("/api/config",auth=("jarvis","test-only-password-123"))
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.headers["cache-control"],"no-store")
            dist=main.ROOT/"frontend"/"dist"/"assets"
            if dist.exists():
                asset=next(dist.glob("*.js"))
                self.assertEqual(c.get("/assets/"+asset.name).status_code,401)
                self.assertEqual(c.get("/assets/"+asset.name,auth=("jarvis","test-only-password-123")).headers["cache-control"],"private, max-age=31536000, immutable")
            self.assertEqual(c.post("/api/pause",json={"paused":True},auth=("jarvis","test-only-password-123"),headers={"Origin":"https://untrusted.example"}).status_code,403)
