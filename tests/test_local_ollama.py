import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class FakeOllamaHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def _reply(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/tags":
            self._reply(200, {"models": [{"name": "qwen3:4b"}, {"name": "gemma3:4b"}]})
        elif self.path == "/api/version":
            self._reply(200, {"version": "test-version"})
        else:
            self._reply(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/api/chat":
            self._reply(200, {"message": {"role": "assistant", "content": "The transcript explains this concept in two steps."}})
        elif self.path == "/api/generate":
            pack = {
                "summary": "Local model summary.",
                "key_terms": [{"term": "Concept", "definition": "A source-grounded definition."}],
                "flashcards": [{"front": "What is the concept?", "back": "A source-grounded answer."}],
                "quiz": [{"question": "Which concept is described?", "options": ["Concept", "Other"], "answer_index": 0, "explanation": "The transcript states this."}],
                "chapters": [],
            }
            self._reply(200, {"response": json.dumps(pack)})
        else:
            self._reply(404, {"error": "not found"})


def start_fake_ollama():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllamaHandler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd


class LocalOllamaIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.fake = start_fake_ollama()
        self.base = f"http://127.0.0.1:{self.fake.server_address[1]}"
        self.temp = tempfile.TemporaryDirectory()
        self.settings_path = Path(self.temp.name) / "settings.json"
        self.url_patch = patch.object(server, "OLLAMA_URL", self.base)
        self.path_patch = patch.object(server, "SETTINGS_PATH", self.settings_path)
        self.data_patch = patch.object(server, "DATA", Path(self.temp.name))
        self.model_patch = patch.object(server, "OLLAMA_MODEL", "")
        self.url_patch.start()
        self.path_patch.start()
        self.data_patch.start()
        self.model_patch.start()

    def tearDown(self):
        self.model_patch.stop()
        self.data_patch.stop()
        self.path_patch.stop()
        self.url_patch.stop()
        self.fake.shutdown()
        self.fake.server_close()
        self.temp.cleanup()

    def test_detects_installed_models_and_version(self):
        self.assertEqual(server.ollama_models(), ["qwen3:4b", "gemma3:4b"])
        self.assertEqual(server.ollama_version(), "test-version")

    def test_prefers_qwen3_4b_when_no_selection_exists(self):
        self.assertEqual(server.choose_ollama_model(server.ollama_models()), "qwen3:4b")

    def test_selected_model_persists_locally(self):
        server.save_ollama_model("gemma3:4b")
        self.assertEqual(server.selected_ollama_model(), "gemma3:4b")
        self.assertTrue(self.settings_path.exists())

    def test_local_tutor_uses_chat_endpoint(self):
        answer, model = server.ollama_lesson_answer(
            "Test lesson", "The transcript describes a useful concept.", "Student note.",
            "Explain the concept in simple words.", []
        )
        self.assertIn("two steps", answer)
        self.assertEqual(model, "qwen3:4b")

    def test_study_pack_uses_local_generation_endpoint(self):
        result = server.ollama_study_pack(
            "The transcript explains a core concept. It describes how this concept works in practice."
        )
        self.assertEqual(result["generation_mode"], "ollama")
        self.assertTrue(result["flashcards"])


if __name__ == "__main__":
    unittest.main()
