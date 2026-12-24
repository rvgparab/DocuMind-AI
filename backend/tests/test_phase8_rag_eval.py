"""Automated tests for Phase 8 Milestone 3 RAG evaluation framework and runner."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import tempfile
import unittest

from app.core.config import BACKEND_DIR
from app.services.llm_provider import MockLLMProvider
from scripts.run_rag_eval import DEFAULT_DATASET_PATH, run_evaluation
from tests.eval.rag_evaluator import (
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
    render_markdown_report,
    save_evaluation_reports,
)


class _DeterministicTopicTestEmbedder:
    """Fast CPU-free topic embedder for instant offline unit testing of run_rag_eval."""

    model_name = "test-eval-topic-384"
    dimensions = 384

    def _encode(self, text: str) -> list[float]:
        lower = (text or "").lower()
        vec = [0.0] * 384
        # Map distinct synthetic benchmark topics onto orthogonal axes so retrieval metrics
        # and negative threshold behavior stay deterministic without running ONNX in unit tests.
        topic_keywords = (
            (0, ("aurora", "bus voltage", "failover", "inverter", "24 khz", "120 kwh")),
            (1, ("dust filter", "90 days", "cooling fan", "35,000", "warranty", "maintenance")),
            (2, ("fido2", "gateway", "idle session", "15 minutes", "tls 1.3", "hardware key")),
            (3, ("quarantine", "vlan", "5 minutes", "audit logs", "7 years", "worm")),
            (4, ("6061-t6", "enclosure", "thermal", "vendor", "override", "nema")),
            (5, ("helios", "pilot allocation", "42,500", "irradiance", "calibration")),
        )
        for idx, keywords in topic_keywords:
            hits = sum(1 for kw in keywords if kw in lower)
            if hits:
                vec[idx] = float(hits)

        if not any(vec[:6]):
            # Out-of-domain queries get hashed onto distant orthogonal dimensions (low cosine to docs)
            digest = hashlib.sha256(lower.encode("utf-8")).digest()
            for i in range(6, 14):
                vec[i] = float(digest[i] + 1)

        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_texts(self, texts, batch_size=None):
        return [self._encode(t) for t in texts]

    def embed_query(self, text):
        return self._encode(text)


class EvaluationMetricsUnitTests(unittest.TestCase):
    """Tests deterministic IR ranking formulas, empty sets, and non-overwriting reports."""

    def test_empty_relevant_and_empty_retrieved_handling(self) -> None:
        self.assertIsNone(precision_at_k([("d1", 1)], [], 4))
        self.assertIsNone(recall_at_k([("d1", 1)], [], 4))
        self.assertIsNone(reciprocal_rank([("d1", 1)], []))
        self.assertIsNone(ndcg_at_k([("d1", 1)], [], 4))

        self.assertEqual(precision_at_k([], [("d1", 1)], 4), 0.0)
        self.assertEqual(recall_at_k([], [("d1", 1)], 4), 0.0)
        self.assertEqual(reciprocal_rank([], [("d1", 1)]), 0.0)
        self.assertEqual(ndcg_at_k([], [("d1", 1)], 4), 0.0)

    def test_exact_ranking_metrics_and_deduplication(self) -> None:
        retrieved = [("doc_a", 2), ("doc_a", 2), ("doc_b", 1), ("doc_a", 1)]
        relevant = [("doc_a", 1), ("doc_b", 1)]

        # Deduplicated top-3 order: [(doc_a, 2), (doc_b, 1), (doc_a, 1)] -> 2 relevant hits
        self.assertAlmostEqual(precision_at_k(retrieved, relevant, 3) or 0.0, 2.0 / 3.0, places=6)
        self.assertAlmostEqual(recall_at_k(retrieved, relevant, 3) or 0.0, 1.0, places=6)
        self.assertAlmostEqual(reciprocal_rank(retrieved, relevant) or 0.0, 0.5, places=6)

        expected_dcg = (1.0 / math.log2(3)) + (1.0 / math.log2(4))
        expected_idcg = (1.0 / math.log2(2)) + (1.0 / math.log2(3))
        self.assertAlmostEqual(
            ndcg_at_k(retrieved, relevant, 3) or 0.0,
            expected_dcg / expected_idcg,
            places=6,
        )

    def test_save_evaluation_reports_never_overwrites_existing_files(self) -> None:
        sample = {
            "generated_at_utc": "2026-12-22T00:00:00+00:00",
            "mode": "mock",
            "configuration": {
                "model_name": "mock-llm",
                "embedding_model": "BAAI/bge-small-en-v1.5",
                "vector_backend": "sqlite-vec",
                "top_k": 5,
                "max_context_chunks": 4,
                "similarity_threshold": 0.35,
                "hardware_baseline": "Windows 11, 8 GB DDR4 RAM, CPU-first",
            },
            "dataset": {"total_cases": 1, "categories": {"factual": 1}, "answerable_cases": 1, "insufficient_evidence_cases": 0},
            "retrieval_metrics": {"k": 4, "mean_precision_at_k": 1.0, "mean_recall_at_k": 1.0, "mean_mrr": 1.0, "mean_ndcg_at_k": 1.0},
            "quality_metrics": {"citation_validity_accuracy": 1.0, "insufficient_evidence_accuracy": 1.0, "passed_cases": 1, "overall_case_pass_rate": 1.0},
            "resource_and_latency": {"peak_process_rss_mb": 100.0, "mean_embedding_latency_ms": 1.0, "mean_retrieval_latency_ms": 2.0, "mean_llm_latency_ms": 3.0, "total_eval_duration_ms": 10.0},
            "threshold_comparison": [],
            "security_and_citation_checks": {"all_passed": True, "checks": []},
            "failed_cases": [],
            "known_limitations": [],
        }
        with tempfile.TemporaryDirectory() as tmp_name:
            out_dir = Path(tmp_name)
            j1, m1 = save_evaluation_reports(sample, output_dir=out_dir, mode="mock")
            j2, m2 = save_evaluation_reports(sample, output_dir=out_dir, mode="mock")
            self.assertTrue(j1.exists() and m1.exists())
            self.assertTrue(j2.exists() and m2.exists())
            self.assertNotEqual(j1, j2)
            self.assertNotEqual(m1, m2)
            self.assertIn("RAG Evaluation Report (MOCK Mode)", render_markdown_report(sample))


class MockEvaluationRunnerIntegrationTests(unittest.TestCase):
    """Tests deterministic mock evaluation execution, threshold comparison, and dev DB isolation."""

    def test_mock_evaluation_reproducible_and_isolated_from_real_dev_db(self) -> None:
        dev_db_path = BACKEND_DIR / "data" / "documind.db"
        dev_db_exists_before = dev_db_path.exists()
        dev_db_stat_before = (
            (dev_db_path.stat().st_size, dev_db_path.stat().st_mtime_ns)
            if dev_db_exists_before
            else None
        )

        with tempfile.TemporaryDirectory() as tmp_out:
            summary_1, json_1, md_1 = run_evaluation(
                mode="mock",
                dataset_path=DEFAULT_DATASET_PATH,
                output_dir=Path(tmp_out),
                embedder=_DeterministicTopicTestEmbedder(),
                llm_provider=MockLLMProvider(),
                run_threshold_sweep=True,
            )
            summary_2, _, _ = run_evaluation(
                mode="mock",
                dataset_path=DEFAULT_DATASET_PATH,
                output_dir=Path(tmp_out),
                embedder=_DeterministicTopicTestEmbedder(),
                llm_provider=MockLLMProvider(),
                run_threshold_sweep=True,
            )

            self.assertTrue(json_1 is not None and json_1.exists())
            self.assertTrue(md_1 is not None and md_1.exists())

            # Reproducibility on metrics & threshold sweep
            self.assertEqual(summary_1["retrieval_metrics"], summary_2["retrieval_metrics"])
            self.assertEqual(summary_1["threshold_comparison"], summary_2["threshold_comparison"])
            self.assertEqual(summary_1["quality_metrics"], summary_2["quality_metrics"])
            self.assertTrue(summary_1["security_and_citation_checks"]["all_passed"])

            # Verify thresholds evaluated match required 4 values
            thresholds = [row["threshold"] for row in summary_1["threshold_comparison"]]
            self.assertEqual(thresholds, [0.25, 0.30, 0.35, 0.40])

            # High retrieval quality on deterministic corpus + full citation validity on factual hits
            self.assertGreater(summary_1["retrieval_metrics"]["mean_mrr"], 0.8)
            self.assertGreater(summary_1["retrieval_metrics"]["mean_ndcg_at_k"], 0.8)
            self.assertGreater(summary_1["resource_and_latency"]["peak_process_rss_mb"], 0.0)
            self.assertEqual(summary_1["dataset"]["total_cases"], 10)

        # Real development database must never be touched
        if dev_db_exists_before:
            self.assertEqual(
                (dev_db_path.stat().st_size, dev_db_path.stat().st_mtime_ns),
                dev_db_stat_before,
            )
