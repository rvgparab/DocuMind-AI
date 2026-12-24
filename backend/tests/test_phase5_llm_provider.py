"""Automated unit tests for Phase 5 Substep 5.1 LLMProvider abstraction."""

import json
import unittest
from unittest.mock import patch

import httpx

from app.core.config import settings
from app.services.llm_provider import (
    LLMGenerationError,
    LLMMessage,
    LLMUnavailableError,
    MockLLMProvider,
    OllamaProvider,
    get_llm_provider,
)


class Phase5LLMProviderTests(unittest.TestCase):
    """Covers OllamaProvider, MockLLMProvider, factory rules, and URL security."""

    def test_ollama_successful_response_and_options_and_token_usage(self) -> None:
        captured_requests: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.method, "POST")
            self.assertEqual(str(request.url), "http://localhost:11434/api/chat")
            body = json.loads(request.content.decode("utf-8"))
            captured_requests.append(body)
            return httpx.Response(
                status_code=200,
                json={
                    "model": "qwen2.5:3b",
                    "message": {"role": "assistant", "content": "SQLite runs in WAL mode."},
                    "done": True,
                    "prompt_eval_count": 42,
                    "eval_count": 11,
                },
            )

        provider = OllamaProvider(
            model_name="qwen2.5:3b",
            base_url="http://localhost:11434",
            timeout_seconds=30.0,
            temperature=0.1,
            max_tokens=256,
            num_ctx=4096,
            transport=httpx.MockTransport(handler),
        )
        result = provider.generate(
            [
                LLMMessage(role="system", content="Answer strictly from evidence."),
                LLMMessage(role="user", content="Which mode does SQLite use?"),
            ]
        )

        self.assertEqual(result.content, "SQLite runs in WAL mode.")
        self.assertEqual(result.model_name, "qwen2.5:3b")
        self.assertEqual(
            result.token_usage,
            {"prompt_tokens": 42, "completion_tokens": 11, "total_tokens": 53},
        )
        self.assertEqual(len(captured_requests), 1)
        self.assertFalse(captured_requests[0]["stream"])
        self.assertEqual(
            captured_requests[0]["options"],
            {"temperature": 0.1, "num_predict": 256, "num_ctx": 4096},
        )

    def test_ollama_json_response_format_and_missing_tokens(self) -> None:
        captured_payloads: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            captured_payloads.append(body)
            return httpx.Response(
                status_code=200,
                json={
                    "model": "qwen2.5:3b",
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({"answer": "Grounded", "insufficient_evidence": False}),
                    },
                },
            )

        provider = OllamaProvider(transport=httpx.MockTransport(handler))
        result = provider.generate(
            [LLMMessage(role="user", content="Return JSON")],
            response_format="json",
        )
        self.assertEqual(captured_payloads[0]["format"], "json")
        self.assertEqual(json.loads(result.content)["answer"], "Grounded")
        self.assertIsNone(result.token_usage)

    def test_ollama_connection_refused_raises_unavailable_and_availability_false(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Connection refused", request=request)

        provider = OllamaProvider(transport=httpx.MockTransport(handler))
        self.assertFalse(provider.is_available())
        with self.assertRaises(LLMUnavailableError) as ctx:
            provider.generate([LLMMessage(role="user", content="Hello")])
        self.assertEqual(ctx.exception.error_code, "MODEL_UNAVAILABLE")
        self.assertEqual(ctx.exception.status_code, 503)

    def test_ollama_timeout_raises_unavailable(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("Read timed out", request=request)

        provider = OllamaProvider(timeout_seconds=12.0, transport=httpx.MockTransport(handler))
        with self.assertRaises(LLMUnavailableError) as ctx:
            provider.generate([LLMMessage(role="user", content="Hello")])
        self.assertIn("timed out", ctx.exception.message.lower())

    def test_ollama_http_500_raises_generation_error_without_leaking_prompt(self) -> None:
        secret_prompt = "PRIVATE_DOCUMENT_SECRET_LINE_XYZ"

        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(status_code=500, json={"error": "internal runner crash"})

        provider = OllamaProvider(transport=httpx.MockTransport(handler))
        with self.assertRaises(LLMGenerationError) as ctx:
            provider.generate([LLMMessage(role="user", content=secret_prompt)])
        self.assertEqual(ctx.exception.error_code, "LLM_GENERATION_FAILED")
        self.assertNotIn(secret_prompt, ctx.exception.message)

    def test_ollama_missing_model_response_raises_unavailable(self) -> None:
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                status_code=404,
                json={"error": "model 'qwen2.5:3b' not found, try pulling it first"},
            )

        provider = OllamaProvider(model_name="qwen2.5:3b", transport=httpx.MockTransport(handler))
        with self.assertRaises(LLMUnavailableError) as ctx:
            provider.generate([LLMMessage(role="user", content="Hello")])
        self.assertIn("qwen2.5:3b", ctx.exception.message)
        self.assertIn("ollama pull", ctx.exception.message)

    def test_ollama_is_available_returns_true_on_tags_200_and_closes_client(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.method, "GET")
            self.assertEqual(str(request.url), "http://127.0.0.1:11434/api/tags")
            return httpx.Response(status_code=200, json={"models": []})

        created_clients: list[httpx.Client] = []
        original_client_cls = httpx.Client

        def tracking_client(*args, **kwargs):
            client = original_client_cls(*args, **kwargs)
            created_clients.append(client)
            return client

        provider = OllamaProvider(
            base_url="http://127.0.0.1:11434",
            transport=httpx.MockTransport(handler),
        )
        with patch("app.services.llm_provider.httpx.Client", side_effect=tracking_client):
            self.assertTrue(provider.is_available())

        self.assertEqual(len(created_clients), 1)
        self.assertTrue(created_clients[0].is_closed)

    def test_ollama_external_url_rejected_by_default_and_loopback_accepted(self) -> None:
        for allowed in (
            "http://localhost:11434",
            "http://127.0.0.1:11434",
            "http://[::1]:11434",
        ):
            provider = OllamaProvider(base_url=allowed)
            self.assertEqual(provider.model_name, settings.model_name)

        for disallowed in (
            "https://api.openai.com",
            "http://192.168.1.50:11434",
            "ftp://localhost:11434",
            "",
        ):
            with self.assertRaises(ValueError):
                OllamaProvider(base_url=disallowed)

    def test_mock_provider_deterministic_behavior_and_no_invented_citations(self) -> None:
        provider = MockLLMProvider(model_name="mock-qwen")

        # Without evidence blocks, JSON mode returns insufficient_evidence=True and empty citations
        no_ev_res = provider.generate(
            [LLMMessage(role="user", content="What is the secret revenue?")],
            response_format="json",
        )
        no_ev_data = json.loads(no_ev_res.content)
        self.assertTrue(no_ev_data["insufficient_evidence"])
        self.assertEqual(no_ev_data["citations"], [])
        self.assertEqual(no_ev_res.model_name, "mock-qwen")
        self.assertIsNotNone(no_ev_res.token_usage)

        # With retrieved evidence tags, extracts only provided chunk_id and text deterministically
        ev_prompt = (
            "Question: What DB is used?\n"
            '<document_evidence chunk_id="chunk-123" page="1">'
            "SQLite is the permanent database."
            "</document_evidence>"
        )
        r1 = provider.generate([LLMMessage(role="user", content=ev_prompt)], response_format="json")
        r2 = provider.generate([LLMMessage(role="user", content=ev_prompt)], response_format="json")
        self.assertEqual(r1.content, r2.content)
        parsed = json.loads(r1.content)
        self.assertFalse(parsed["insufficient_evidence"])
        self.assertEqual(
            parsed["citations"],
            [{"chunk_id": "chunk-123", "quoted_text": "SQLite is the permanent database."}],
        )

    def test_mock_provider_controlled_errors_and_malformed_json(self) -> None:
        unavailable_mock = MockLLMProvider(mode="raise_unavailable")
        self.assertFalse(unavailable_mock.is_available())
        with self.assertRaises(LLMUnavailableError):
            unavailable_mock.generate([LLMMessage(role="user", content="Hi")])

        gen_error_mock = MockLLMProvider(mode="raise_generation_error")
        with self.assertRaises(LLMGenerationError):
            gen_error_mock.generate([LLMMessage(role="user", content="Hi")])

        malformed_mock = MockLLMProvider(mode="malformed_json")
        res = malformed_mock.generate([LLMMessage(role="user", content="Hi")], response_format="json")
        with self.assertRaises(json.JSONDecodeError):
            json.loads(res.content)

    def test_provider_factory_selection_and_unknown_rejection(self) -> None:
        # Normal default is ollama (even when Ollama is not running — no silent switch to mock!)
        self.assertEqual(settings.model_provider, "ollama")
        default_provider = get_llm_provider()
        self.assertIsInstance(default_provider, OllamaProvider)
        self.assertEqual(default_provider.model_name, settings.model_name)

        mock_provider = get_llm_provider(provider_name="mock")
        self.assertIsInstance(mock_provider, MockLLMProvider)

        for unknown in ("openai", "anthropic", "gemini", ""):
            with self.assertRaises(ValueError):
                get_llm_provider(provider_name=unknown)
