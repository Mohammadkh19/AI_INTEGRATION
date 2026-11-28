import unittest

try:
    from fastapi.testclient import TestClient

    import app as app_module
except ImportError:  # FastAPI is optional; server.py works without it
    TestClient = None


@unittest.skipIf(TestClient is None, "fastapi not installed")
class TestFastApi(unittest.TestCase):
    def setUp(self):
        self.c = TestClient(app_module.app)

    def test_webhook_json_and_form(self):
        r = self.c.post("/webhook/whatsapp", json={"from": "+9613111111", "body": "How much is a cardiology visit?"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("$60", r.json()["reply"])
        r = self.c.post("/webhook/sms", data={"From": "+9613111111", "Body": "What are your opening hours?"})
        self.assertEqual(r.json()["agent"], "faq")

    def test_unknown_channel_and_ticket(self):
        self.assertEqual(self.c.post("/webhook/fax", json={}).status_code, 404)
        self.assertEqual(self.c.post("/api/resolve", json={"ticket": "T999"}).status_code, 404)

    def test_docs_and_page(self):
        self.assertEqual(self.c.get("/docs").status_code, 200)
        self.assertIn("Clinic AI Agents", self.c.get("/").text)


if __name__ == "__main__":
    unittest.main()
