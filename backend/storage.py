"""Storage abstraction. MongoDB is selected when MONGODB_URI is configured.

MongoDB writes run in replica-set transactions. The control document is touched
first, serializing policy decisions, approvals, and pause state across workers.
This demo never executes real external tools.
"""
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from pymongo import MongoClient
from pymongo.errors import PyMongoError

class StorageUnavailable(Exception):
    pass

class SQLiteTransaction:
    def __init__(self,c): self.c=c
    def get_shield(self):
        row=self.c.execute("SELECT value FROM settings WHERE key='shield'").fetchone()
        return json.loads(row["value"]) if row else None
    def save_shield(self,state):
        self.c.execute("INSERT INTO settings VALUES ('shield',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(state),))
    def devices(self):
        return [json.loads(r["payload"]) for r in self.c.execute("SELECT payload FROM device_credentials")]
    def save_device(self,d):
        self.c.execute("INSERT INTO device_credentials(id,payload) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",(d["id"],json.dumps(d)))
    def revoke_device(self,key):
        self.c.execute("DELETE FROM device_credentials WHERE id=?",(key,))
    def get_intelligence(self,key):
        row=self.c.execute("SELECT payload FROM intelligence WHERE source=?",(key,)).fetchone()
        return json.loads(row["payload"]) if row else None
    def save_intelligence(self,key,data):
        self.c.execute("INSERT INTO intelligence VALUES (?,?) ON CONFLICT(source) DO UPDATE SET payload=excluded.payload",(key,json.dumps(data)))
    def paused(self):
        row=self.c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()
        return bool(row and row["value"]=="1")
    def set_paused(self,paused):
        self.c.execute("INSERT INTO settings VALUES ('paused',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",("1" if paused else "0",))
    def pending_count(self):
        return self.c.execute("SELECT COUNT(*) FROM events WHERE json_extract(payload,'$.outcome')='pending'").fetchone()[0]
    def events(self):
        return [json.loads(r["payload"]) for r in self.c.execute("SELECT payload FROM events ORDER BY created_at DESC")]
    def dashboard_data(self):
        groups=self.c.execute("""SELECT json_extract(payload,'$.risk_band') AS band,
            json_extract(payload,'$.outcome') AS outcome,
            json_extract(payload,'$.threat_detected') AS threat,
            json_extract(payload,'$.permission_violation') AS violation, COUNT(*) AS count
            FROM events GROUP BY band,outcome,threat,violation""").fetchall()
        recent=[json.loads(r["payload"]) for r in self.c.execute("SELECT payload FROM events ORDER BY created_at DESC LIMIT 30")]
        return [dict(g) for g in groups],recent
    def get_event(self,id):
        row=self.c.execute("SELECT payload FROM events WHERE id=?",(id,)).fetchone()
        return json.loads(row["payload"]) if row else None
    def insert_event(self,e):
        self.c.execute("INSERT INTO events VALUES (?,?,?)",(e["id"],e["timestamp"],json.dumps(e)))
    def save_review(self,e,review_id):
        self.c.execute("UPDATE events SET payload=? WHERE id=?",(json.dumps(e),e["id"]))
        self.c.execute("INSERT INTO reviews VALUES (?,?,?,?)",(review_id,e["id"],e["reviewed_at"],e["outcome"]))
    def insert_report(self,r):
        self.c.execute("INSERT INTO reports VALUES (?,?,?)",(r["id"],r["created_at"],json.dumps(r)))
    def reports(self):
        return [json.loads(r["payload"]) for r in self.c.execute("SELECT payload FROM reports ORDER BY created_at DESC")]
    def get_report(self,id):
        row=self.c.execute("SELECT payload FROM reports WHERE id=?",(id,)).fetchone()
        return json.loads(row["payload"]) if row else None

class SQLiteStore:
    kind="SQLite"
    def __init__(self,path): self.path=Path(path)
    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        c=sqlite3.connect(self.path,timeout=10);c.row_factory=sqlite3.Row
        try:
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
            c.execute("CREATE INDEX IF NOT EXISTS events_created_at ON events(created_at DESC)")
            c.execute("CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, event_id TEXT NOT NULL REFERENCES events(id), created_at TEXT NOT NULL, decision TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS device_credentials (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS intelligence (source TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            c.commit()
            yield c
            c.commit()
        except:
            c.rollback();raise
        finally:c.close()
    def read(self,fn):
        with self.connect() as c:return fn(SQLiteTransaction(c))
    def write(self,fn):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return fn(SQLiteTransaction(c))
    def ping(self):
        with self.connect() as c:c.execute("SELECT 1").fetchone()

class MongoTransaction:
    def __init__(self,db,session=None): self.db=db;self.session=session
    def get_shield(self):
        row=self.db.settings.find_one({"_id":"shield"},session=self.session)
        return row["payload"] if row else None
    def save_shield(self,state):
        self.db.settings.update_one({"_id":"shield"},{"$set":{"payload":state}},upsert=True,session=self.session)
    def devices(self):
        return [d["payload"] for d in self.db.device_credentials.find({},session=self.session)]
    def save_device(self,d):
        self.db.device_credentials.replace_one({"_id":d["id"]},{"_id":d["id"],"payload":d},upsert=True,session=self.session)
    def revoke_device(self,key):
        self.db.device_credentials.delete_one({"_id":key},session=self.session)
    def get_intelligence(self,key):
        row=self.db.intelligence.find_one({"_id":key},session=self.session)
        return row["payload"] if row else None
    def save_intelligence(self,key,data):
        self.db.intelligence.replace_one({"_id":key},{"_id":key,"payload":data},upsert=True,session=self.session)
    def paused(self):
        row=self.db.settings.find_one({"_id":"control"},session=self.session)
        return bool(row and row.get("paused",False))
    def set_paused(self,paused):
        self.db.settings.update_one({"_id":"control"},{"$set":{"paused":paused}},session=self.session)
    @staticmethod
    def public(doc):
        return {k:v for k,v in doc.items() if k!="_id"} if doc is not None else None
    def pending_count(self):return self.db.events.count_documents({"outcome":"pending"},session=self.session)
    def events(self):
        return [self.public(d) for d in self.db.events.find({},session=self.session).sort("timestamp",-1)]
    def dashboard_data(self):
        # Aggregate counters inside MongoDB; only the 30 recent full events cross the network.
        groups=self.db.events.aggregate([{"$group":{"_id":{"band":"$risk_band","outcome":"$outcome",
            "threat":"$threat_detected","violation":"$permission_violation"},"count":{"$sum":1}}}],session=self.session)
        counts=[{**g["_id"],"count":g["count"]} for g in groups]
        recent=[self.public(d) for d in self.db.events.find({},session=self.session).sort("timestamp",-1).limit(30)]
        return counts,recent
    def get_event(self,id):
        return self.public(self.db.events.find_one({"_id":id},session=self.session))
    def insert_event(self,e):
        self.db.events.insert_one({"_id":e["id"],**e},session=self.session)
    def save_review(self,e,review_id):
        self.db.events.replace_one({"_id":e["id"]},{"_id":e["id"],**e},session=self.session)
        self.db.reviews.insert_one({"_id":review_id,"event_id":e["id"],"created_at":e["reviewed_at"],"decision":e["outcome"]},session=self.session)
    def insert_report(self,r):
        self.db.reports.insert_one({"_id":r["id"],**r},session=self.session)
    def reports(self):
        return [self.public(d) for d in self.db.reports.find({},session=self.session).sort("created_at",-1)]
    def get_report(self,id):
        return self.public(self.db.reports.find_one({"_id":id},session=self.session))

class MongoStore:
    kind="MongoDB"
    def __init__(self,client,database):
        self.client=client;self.db=client[database]
        # Initializes one shared lock/control document and indexed collections.
        self.db.settings.update_one({"_id":"control"},{"$setOnInsert":{"paused":False,"revision":0}},upsert=True)
        self.db.intelligence.create_index([("payload.last_attempt",-1)])
        self.db.events.create_index([("timestamp",-1)])
        self.db.events.create_index([("outcome",1)])
        self.db.reports.create_index([("created_at",-1)])
        self.db.reviews.create_index([("event_id",1)],unique=True)
    def ping(self):self.client.admin.command("ping")
    def read(self,fn):return fn(MongoTransaction(self.db))
    def write(self,fn):
        def run(session):
            # Taking a write lock on the same document prevents races with pause.
            self.db.settings.update_one({"_id":"control"},{"$inc":{"revision":1}},session=session)
            return fn(MongoTransaction(self.db,session))
        with self.client.start_session() as session:
            return session.with_transaction(run)

@lru_cache(maxsize=1)
def mongo_store(uri,database):
    client=MongoClient(uri,serverSelectionTimeoutMS=5000,connectTimeoutMS=5000,socketTimeoutMS=10000,retryWrites=True)
    try:
        client.admin.command("ping")
        return MongoStore(client,database)
    except Exception:
        client.close()
        raise

def get_store(sqlite_path):
    uri=os.getenv("MONGODB_URI","").strip()
    selection=os.getenv("DATABASE_BACKEND","auto").lower()
    if selection not in {"auto","sqlite","mongodb"}:
        raise StorageUnavailable("Invalid DATABASE_BACKEND.")
    if selection=="sqlite" or (not uri and selection=="auto"):
        return SQLiteStore(sqlite_path)
    if not uri:raise StorageUnavailable("MongoDB is configured but MONGODB_URI is missing.")
    database=os.getenv("MONGODB_DB","jarvis_2_0")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,63}",database):raise StorageUnavailable("Invalid MONGODB_DB name.")
    try:return mongo_store(uri,database)
    except (ValueError,PyMongoError) as exc:
        # Avoid returning hosts, credentials, or connection details to clients.
        raise StorageUnavailable("MongoDB connection failed.") from None
