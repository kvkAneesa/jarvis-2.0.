import os,tempfile,unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import main,chatbot

class AssistantIdentity(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"DATABASE_BACKEND":"sqlite","JARVIS_REQUIRE_AUTH":"false","JARVIS_WEB_PASSWORD":"","OPENAI_API_KEY":""})
        self.env.start();self.db=patch.object(main,"DB",main.Path(self.tmp.name)/"test.sqlite");self.db.start()
        self.client=TestClient(main.app)
    def tearDown(self):
        self.client.close();self.db.stop();self.env.stop();self.tmp.cleanup()
    def test_local_and_out_of_scope(self):
        for question in ("What is cybersecurity?","How does end to end encryption work?","What is a passkey?"):
            self.assertNotEqual(self.client.post("/api/assistant/command",json={"transcript":question}).json()["reply"],chatbot.FALLBACK)
        self.assertEqual(self.client.post("/api/assistant/command",json={"transcript":"What is the capital of France?"}).json()["reply"],chatbot.FALLBACK)
    def test_opt_in_and_mock_provider(self):
        with patch.dict(os.environ,{"OPENAI_API_KEY":"test-placeholder"}),patch.object(chatbot.httpx,"post") as post:
            post.return_value.json.return_value={"output":[{"type":"message","content":[{"type":"output_text","text":"Use least privilege."}]}]}
            self.assertEqual(chatbot.answer("How to secure an AI agent?",True),("Use least privilege.","ai"))
            self.assertFalse(post.call_args.kwargs["json"]["store"])
            post.reset_mock()
            chatbot.answer("What is cybersecurity?",False);post.assert_not_called()
            self.assertEqual(chatbot.answer("Tell me about cooking",True),(chatbot.FALLBACK,"out_of_scope"));post.assert_not_called()
    def test_challenge_replay_and_origin(self):
        self.assertEqual(self.client.get("/api/identity/devices").json(),[])
        self.assertEqual(self.client.post("/api/identity/verify/options").status_code,409)
        self.assertEqual(self.client.post("/api/identity/register/options",headers={"Origin":"https://unrelated.invalid"}).status_code,403)
        response=self.client.post("/api/identity/register/options")
        self.assertEqual(response.status_code,200)
        body=response.json();self.assertEqual(body["options"]["authenticatorSelection"]["userVerification"],"required")
        payload={"challenge_id":body["challenge_id"],"credential":{}}
        self.assertEqual(self.client.post("/api/identity/register/finish",json=payload).status_code,400)
        self.assertIn("already used",self.client.post("/api/identity/register/finish",json=payload).json()["detail"])
        self.assertEqual(self.client.get("/api/identity/devices").json(),[])

    def test_metadata_check_no_inference(self):
        with patch.dict(os.environ,{"OPENAI_API_KEY":"synthetic-test-key"}),patch.object(chatbot.httpx,"get") as get,patch.object(chatbot.httpx,"post") as post:
            get.return_value.status_code=200
            self.assertEqual(chatbot.verify_connection(),"model_access_verified")
            self.assertIn("/v1/models/",get.call_args.args[0]);post.assert_not_called()
            get.return_value.status_code=401
            self.assertEqual(chatbot.verify_connection(),"authentication_rejected")
        self.assertEqual(chatbot.verify_connection(),"not_configured")
