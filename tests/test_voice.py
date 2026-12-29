import io, os, tempfile, unittest, wave
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import main, voice

class VoiceAPI(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"DATABASE_BACKEND":"sqlite","JARVIS_REQUIRE_AUTH":"false","JARVIS_WEB_PASSWORD":"","JARVIS_PUBLIC_FEEDS_AUTOSYNC":"false"})
        self.env.start();self.db=patch.object(main,"DB",main.Path(self.folder.name)/"test.sqlite");self.db.start()
        self.c=TestClient(main.app)
    def tearDown(self):
        self.c.close();self.db.stop();self.env.stop();self.folder.cleanup()
    def audio(self,rate=16000):
        b=io.BytesIO()
        with wave.open(b,"wb") as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate);f.writeframes(b"\x00\x00"*4000)
        return b.getvalue()
    def test_command_backend(self):
        for text,outcome in [("Hey Jarvis, open Agent Lab","navigate"),("Run scenarios","report"),("Pause agent","pause"),("Assess summarise the fictional report","draft"),("Explain prompt injection","explain")]:
            r=self.c.post("/api/assistant/command",json={"transcript":text,"source":"microphone"})
            self.assertEqual(r.status_code,200);self.assertEqual(r.json()["command"]["kind"],outcome)
        self.assertFalse(self.c.get("/api/dashboard").json()["paused"])
        self.assertEqual(self.c.get("/api/reports").json(),[])
        self.assertEqual(self.c.get("/api/dashboard").json()["total"],0)
        self.c.post("/api/interactions",json={"instruction":"Summarise the project report."})
        r=self.c.post("/api/assistant/command",json={"transcript":"Security status","source":"microphone"})
        self.assertIn("1 recorded interactions",r.json()["reply"])
    def test_voice_auth_and_validator(self):
        self.assertEqual(self.c.post("/api/assistant/command",json={"transcript":"   "}).status_code,422)
        self.assertEqual(self.c.post("/api/assistant/command",json={"transcript":"a"*2201}).status_code,422)
        with patch.dict(os.environ,{"JARVIS_REQUIRE_AUTH":"true","JARVIS_WEB_PASSWORD":"test-only-password-123"}):
            self.assertEqual(self.c.post("/api/assistant/command",json={"transcript":"status"}).status_code,401)
            self.assertEqual(self.c.post("/api/assistant/transcribe",content=self.audio(),headers={"Content-Type":"audio/wav"}).status_code,401)
    def test_audio_boundary(self):
        url="/api/assistant/transcribe";headers={"Content-Type":"audio/wav"}
        self.assertEqual(self.c.post(url,content=b"bad",headers=headers).status_code,422)
        self.assertEqual(self.c.post(url,content=self.audio(44100),headers=headers).status_code,422)
        self.assertEqual(self.c.post(url,content=b"x"*(voice.MAX_WAV_BYTES+1),headers=headers).status_code,413)
        with patch.object(voice,"transcribe",return_value="open agent lab") as decoder:
            r=self.c.post(url,content=self.audio(),headers=headers)
            self.assertEqual(r.status_code,200);self.assertEqual(r.json()["transcript"],"open agent lab")
            self.assertEqual(len(decoder.call_args.args[0]),8000)
        with patch.object(voice,"transcribe",side_effect=voice.VoiceUnavailable):
            self.assertEqual(self.c.post(url,content=self.audio(),headers=headers).status_code,503)
