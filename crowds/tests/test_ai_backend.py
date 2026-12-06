"""Tests for ai_backend.py (OpenAI-compatible llama.cpp / llama-swap + Ollama fallback)."""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if KIT not in sys.path:
    sys.path.insert(0, KIT)
sys.path.insert(0, os.path.join(KIT, "squad-chat"))
sys.path.insert(0, os.path.join(KIT, "crowds"))
sys.path.insert(0, os.path.join(KIT, "crowds", "bots"))

import ai_backend
import crowd_chat_ai
import bots_chat_ai
import squad_chat


class _MockLlamaSwapHandler(http.server.BaseHTTPRequestHandler):
    log_message = lambda *a, **k: None
    seen = []
    expected_key = "test-secret-key"
    reject_template_kwargs = False

    def _auth_ok(self):
        return self.headers.get("Authorization") == f"Bearer {self.expected_key}"

    def _send_json(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._auth_ok():
            return self._send_json(401, {"error": "unauthorized"})
        if self.path == "/v1/models":
            return self._send_json(200, {
                "data": [
                    {"id": "gemma4-12b", "owned_by": "llama-swap", "status": {"value": "loaded"}},
                    {"id": "qwen4-35b", "owned_by": "llama-swap", "status": {"value": "unloaded"}},
                ]
            })
        if self.path == "/running":
            return self._send_json(200, {"running": [{"model": "gemma4-12b", "state": "ready"}]})
        return self._send_json(404, {"error": "not found"})

    def do_POST(self):
        if not self._auth_ok():
            return self._send_json(401, {"error": "unauthorized"})
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length).decode("utf-8") if length else ""
        data = json.loads(raw) if raw.strip() else {}
        self.__class__.seen.append((self.path, data))
        if self.path.startswith("/api/models/unload/"):
            return self._send_json(200, {"ok": True})
        if self.path == "/v1/chat/completions":
            if self.__class__.reject_template_kwargs and "chat_template_kwargs" in data:
                return self._send_json(400, {"error": "unsupported field chat_template_kwargs"})
            if data.get("response_format", {}).get("type") == "json_object":
                content = '```json\n{"lines": ["heading to valkurm soon", "anyone got sneak oil?"]}\n```'
            else:
                content = "<think>internal thought</think>Aye, ready when you are!"
            return self._send_json(200, {
                "choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}]
            })
        return self._send_json(404, {"error": "not found"})


class TestAiBackend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _MockLlamaSwapHandler)
        cls.port = cls.httpd.server_address[1]
        cls.url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        _MockLlamaSwapHandler.seen.clear()
        _MockLlamaSwapHandler.reject_template_kwargs = False
        ai_backend._NO_TEMPLATE_KWARGS_MODELS.clear()

    def test_backend_detection(self):
        self.assertFalse(ai_backend.is_openai_backend({"ollama_url": "http://127.0.0.1:11434"}))
        self.assertTrue(ai_backend.is_openai_backend({"backend": "llama-swap"}))
        self.assertTrue(ai_backend.is_openai_backend({"backend": "llama.cpp"}))
        self.assertTrue(ai_backend.is_openai_backend({"api_url": "http://127.0.0.1:8080"}))
        self.assertTrue(ai_backend.is_openai_backend({"ollama_url": "http://127.0.0.1:8080/v1"}))
        self.assertFalse(ai_backend.is_openai_backend({"backend": "ollama", "api_url": "http://127.0.0.1:8080"}))

    def test_normalize_url(self):
        self.assertEqual(ai_backend.normalize_base_url("http://127.0.0.1:8080/v1/"), "http://127.0.0.1:8080")
        self.assertEqual(ai_backend.normalize_base_url("http://127.0.0.1:8080/v1/chat/completions"), "http://127.0.0.1:8080")

    def test_list_running_and_unload(self):
        models = ai_backend.list_models(self.url, api_key="test-secret-key", backend="openai")
        self.assertEqual(models, ["gemma4-12b", "qwen4-35b"])
        running = ai_backend.running_models(self.url, api_key="test-secret-key", backend="openai")
        self.assertEqual(running, [{"name": "gemma4-12b", "state": "ready"}])
        unloaded = ai_backend.unload_models(self.url, api_key="test-secret-key", backend="openai")
        self.assertEqual(unloaded, ["gemma4-12b"])

    def test_chat_completion_strips_thinking_and_json_fences(self):
        content, reason = ai_backend.chat_completion(
            self.url, "gemma4-12b", [{"role": "user", "content": "ready?"}],
            options={"temperature": 0.8, "num_predict": 60},
            api_key="test-secret-key", backend="openai",
        )
        self.assertEqual(content, "Aye, ready when you are!")
        self.assertEqual(reason, "stop")
        self.assertEqual(_MockLlamaSwapHandler.seen[-1][1].get("chat_template_kwargs"), {"enable_thinking": False})

        # JSON mode strips ```json fences
        jcontent, _ = ai_backend.chat_completion(
            self.url, "qwen4-35b:nothink", [{"role": "user", "content": "lines"}],
            json_mode=True, api_key="test-secret-key", backend="openai",
        )
        self.assertEqual(json.loads(jcontent)["lines"][0], "heading to valkurm soon")
        # :nothink variant should not override llama-swap's setParamsByID
        self.assertNotIn("chat_template_kwargs", _MockLlamaSwapHandler.seen[-1][1])

    def test_chat_completion_retries_when_template_kwargs_rejected(self):
        _MockLlamaSwapHandler.reject_template_kwargs = True
        content, _ = ai_backend.chat_completion(
            self.url, "gemma4-12b", [{"role": "user", "content": "hi"}],
            api_key="test-secret-key", backend="openai",
        )
        self.assertEqual(content, "Aye, ready when you are!")
        self.assertIn("gemma4-12b", ai_backend._NO_TEMPLATE_KWARGS_MODELS)

    def test_squad_chat_and_crowds_integration(self):
        old_cfg = dict(squad_chat.CONFIG)
        old_model = dict(squad_chat._MODEL)
        try:
            squad_chat.CONFIG.clear()
            squad_chat.CONFIG.update(squad_chat.DEFAULT_CONFIG)
            squad_chat.CONFIG.update(
                backend="openai",
                api_url=self.url,
                api_key="test-secret-key",
                model="qwen4-35b:nothink",
                fallback_model="gemma4-12b",
            )
            squad_chat._MODEL.update(name=None, at=0.0)
            self.assertEqual(squad_chat.current_model(), "qwen4-35b:nothink")
            reply = squad_chat.call_ollama([{"role": "user", "content": "hi"}], num_predict=40)
            self.assertEqual(reply, "Aye, ready when you are!")
        finally:
            squad_chat.CONFIG.clear()
            squad_chat.CONFIG.update(old_cfg)
            squad_chat._MODEL.clear()
            squad_chat._MODEL.update(old_model)

        cfg = {"provider": "openai", "ollama_url": self.url, "api_key": "test-secret-key",
               "model": "gemma4-12b", "disable_thinking": True}
        crowd_raw = crowd_chat_ai.ask_model(cfg, "say", [])
        self.assertEqual(crowd_chat_ai.parse("say", crowd_raw), ["heading to valkurm soon", "anyone got sneak oil?"])
        bot_reply = bots_chat_ai.ollama_chat(cfg, [{"role": "user", "content": "hi"}], {"temperature": 0.9, "num_predict": 50})
        self.assertEqual(bot_reply, "Aye, ready when you are!")


if __name__ == "__main__":
    unittest.main()
