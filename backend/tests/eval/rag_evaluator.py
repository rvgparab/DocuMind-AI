"""Deterministic RAG evaluation metrics, RSS profiling, and report formatters."""

from __future__ import annotations

from collections.abc import Sequence
import ctypes
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
from typing import Any

if sys.platform == "win32":
    import ctypes.wintypes as _wintypes


@dataclass(frozen=True)
class EvidenceTarget:
    """Canonical ground-truth or retrieved source location (document key + page)."""

    doc_key: str
    page_number: int

    def key(self) -> tuple[str, int]:
        return (self.doc_key, int(self.page_number))


@dataclass(frozen=True)
class CaseEvalResult:
    """Recorded metrics and behavioral outcomes for one evaluation query."""

    case_id: str
    category: str
    expected_insufficient: bool
    actual_insufficient: bool
    retrieved_targets: list[tuple[str, int]]
    expected_targets: list[tuple[str, int]]
    precision_at_k: float | None
    recall_at_k: float | None
    mrr: float | None
    ndcg_at_k: float | None
    citation_statuses: list[str]
    citation_valid: bool
    insufficient_correct: bool
    answer_terms_matched: bool
    forbidden_terms_clean: bool
    embedding_latency_ms: float
    retrieval_latency_ms: float
    llm_latency_ms: float
    total_latency_ms: float
    passed: bool
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SecurityCheckResult:
    """Recorded pass/fail outcome for citation verification and isolation checks."""

    check_name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class ThresholdSweepRow:
    """Aggregated retrieval and negative-query accuracy metrics for one threshold."""

    threshold: float
    mean_precision_at_k: float
    mean_recall_at_k: float
    mean_mrr: float
    mean_ndcg_at_k: float
    negative_retrieval_empty_rate: float
    answerable_non_empty_rate: float


def deduplicate_targets(targets: Sequence[tuple[str, int]]) -> list[tuple[str, int]]:
    """Preserve ranked order of retrieved (doc_key, page_number) pairs without duplicates."""
    seen: set[tuple[str, int]] = set()
    ordered: list[tuple[str, int]] = []
    for item in targets:
        normalized = (str(item[0]), int(item[1]))
        if normalized not in seen:
            seen.add(normalized)
            ordered.append(normalized)
    return ordered


def precision_at_k(
    retrieved_targets: Sequence[tuple[str, int]],
    relevant_targets: Sequence[tuple[str, int]],
    k: int,
) -> float | None:
    """Compute Precision@K over deduplicated top-K retrieved source pages.

    Returns None when relevant_targets is empty (insufficient-evidence queries).
    """
    relevant_set = {(str(d), int(p)) for d, p in relevant_targets}
    if not relevant_set:
        return None
    if k <= 0:
        return 0.0
    top_k = deduplicate_targets(retrieved_targets)[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for item in top_k if item in relevant_set)
    return hits / len(top_k)


def recall_at_k(
    retrieved_targets: Sequence[tuple[str, int]],
    relevant_targets: Sequence[tuple[str, int]],
    k: int,
) -> float | None:
    """Compute Recall@K over deduplicated top-K retrieved source pages."""
    relevant_set = {(str(d), int(p)) for d, p in relevant_targets}
    if not relevant_set:
        return None
    if k <= 0:
        return 0.0
    top_k = deduplicate_targets(retrieved_targets)[:k]
    hits = sum(1 for item in top_k if item in relevant_set)
    return hits / len(relevant_set)


def reciprocal_rank(
    retrieved_targets: Sequence[tuple[str, int]],
    relevant_targets: Sequence[tuple[str, int]],
) -> float | None:
    """Compute Reciprocal Rank (1 / rank of first relevant page, or 0.0)."""
    relevant_set = {(str(d), int(p)) for d, p in relevant_targets}
    if not relevant_set:
        return None
    for idx, item in enumerate(deduplicate_targets(retrieved_targets), start=1):
        if item in relevant_set:
            return 1.0 / idx
    return 0.0


def ndcg_at_k(
    retrieved_targets: Sequence[tuple[str, int]],
    relevant_targets: Sequence[tuple[str, int]],
    k: int,
) -> float | None:
    """Compute binary NDCG@K over deduplicated ranked source pages."""
    relevant_set = {(str(d), int(p)) for d, p in relevant_targets}
    if not relevant_set:
        return None
    if k <= 0:
        return 0.0
    top_k = deduplicate_targets(retrieved_targets)[:k]
    if not top_k:
        return 0.0

    dcg = 0.0
    for idx, item in enumerate(top_k, start=1):
        if item in relevant_set:
            dcg += 1.0 / math.log2(idx + 1)

    ideal_hits = min(len(relevant_set), k)
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
    return (dcg / idcg) if idcg > 0 else 0.0


def _mean_non_none(values: Sequence[float | None]) -> float:
    present = [float(v) for v in values if v is not None]
    return (sum(present) / len(present)) if present else 0.0


def get_process_rss_bytes() -> tuple[int, int]:
    """Return (current_rss_bytes, peak_rss_bytes) using OS APIs with zero extra packages."""
    if sys.platform == "win32":
        try:
            class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", _wintypes.DWORD),
                    ("PageFaultCount", _wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            psapi = ctypes.WinDLL("psapi", use_last_error=True)
            kernel32.GetCurrentProcess.restype = _wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [
                _wintypes.HANDLE,
                ctypes.POINTER(_PROCESS_MEMORY_COUNTERS),
                _wintypes.DWORD,
            ]
            psapi.GetProcessMemoryInfo.restype = _wintypes.BOOL

            counters = _PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(counters)
            handle = kernel32.GetCurrentProcess()
            if psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                return int(counters.WorkingSetSize), int(counters.PeakWorkingSetSize)
        except Exception:
            pass

    try:
        import resource  # POSIX fallback

        rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        rss_bytes = int(rss_kb * (1 if sys.platform == "darwin" else 1024))
        return rss_bytes, rss_bytes
    except Exception:
        return 0, 0


def summarize_case_results(
    case_results: Sequence[CaseEvalResult],
    *,
    security_checks: Sequence[SecurityCheckResult],
    threshold_sweep: Sequence[ThresholdSweepRow],
    mode: str,
    model_name: str,
    embedding_model: str,
    top_k: int,
    max_context_chunks: int,
    similarity_threshold: float,
    total_duration_ms: float,
    peak_rss_mb: float,
) -> dict[str, Any]:
    """Build the structured JSON-serializable evaluation and benchmark report."""
    total_cases = len(case_results)
    passed_cases = sum(1 for item in case_results if item.passed)
    failed_cases = [item for item in case_results if not item.passed]

    citation_valid_count = sum(1 for item in case_results if item.citation_valid)
    insufficient_correct_count = sum(1 for item in case_results if item.insufficient_correct)
    negative_cases = [item for item in case_results if item.expected_insufficient]
    positive_cases = [item for item in case_results if not item.expected_insufficient]

    retrieval_latencies = [item.retrieval_latency_ms for item in case_results]
    llm_latencies = [item.llm_latency_ms for item in case_results if item.llm_latency_ms > 0]
    embedding_latencies = [item.embedding_latency_ms for item in case_results if item.embedding_latency_ms > 0]
    total_latencies = [item.total_latency_ms for item in case_results]

    categories: dict[str, int] = {}
    for item in case_results:
        categories[item.category] = categories.get(item.category, 0) + 1

    all_security_passed = all(chk.passed for chk in security_checks)

    known_limitations = [
        "Benchmark uses synthetic test documents (4 PDFs, 6 pages, 10 queries) rather than large external PDF corpora.",
        "On 8 GB DDR4 CPU-only hardware, qwen2.5:1.5b inference latency reflects single-process sequential CPU execution.",
        "Compact 1.5B models may include general prose inside answer on out-of-domain queries while returning insufficient_evidence=true and empty citations.",
    ]

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "configuration": {
            "model_name": model_name,
            "embedding_model": embedding_model,
            "vector_backend": "sqlite-vec",
            "top_k": top_k,
            "max_context_chunks": max_context_chunks,
            "similarity_threshold": similarity_threshold,
            "hardware_baseline": "Windows 11, 8 GB DDR4 RAM, CPU-first",
        },
        "dataset": {
            "total_cases": total_cases,
            "categories": categories,
            "answerable_cases": len(positive_cases),
            "insufficient_evidence_cases": len(negative_cases),
        },
        "retrieval_metrics": {
            "k": max_context_chunks,
            "mean_precision_at_k": round(_mean_non_none([c.precision_at_k for c in case_results]), 4),
            "mean_recall_at_k": round(_mean_non_none([c.recall_at_k for c in case_results]), 4),
            "mean_mrr": round(_mean_non_none([c.mrr for c in case_results]), 4),
            "mean_ndcg_at_k": round(_mean_non_none([c.ndcg_at_k for c in case_results]), 4),
        },
        "quality_metrics": {
            "citation_validity_accuracy": round(citation_valid_count / total_cases, 4) if total_cases else 0.0,
            "insufficient_evidence_accuracy": round(insufficient_correct_count / total_cases, 4) if total_cases else 0.0,
            "negative_refusal_accuracy": round(
                sum(1 for c in negative_cases if c.insufficient_correct) / len(negative_cases),
                4,
            ) if negative_cases else 0.0,
            "positive_grounded_rate": round(
                sum(1 for c in positive_cases if c.insufficient_correct) / len(positive_cases),
                4,
            ) if positive_cases else 0.0,
            "overall_case_pass_rate": round(passed_cases / total_cases, 4) if total_cases else 0.0,
            "passed_cases": passed_cases,
            "failed_cases_count": len(failed_cases),
        },
        "resource_and_latency": {
            "peak_process_rss_mb": round(peak_rss_mb, 2),
            "total_eval_duration_ms": round(total_duration_ms, 2),
            "mean_embedding_latency_ms": round(_mean_non_none(embedding_latencies), 2),
            "mean_retrieval_latency_ms": round(_mean_non_none(retrieval_latencies), 2),
            "mean_llm_latency_ms": round(_mean_non_none(llm_latencies), 2),
            "mean_case_total_latency_ms": round(_mean_non_none(total_latencies), 2),
            "max_case_total_latency_ms": round(max(total_latencies) if total_latencies else 0.0, 2),
        },
        "threshold_comparison": [
            {
                "threshold": row.threshold,
                "mean_precision_at_k": round(row.mean_precision_at_k, 4),
                "mean_recall_at_k": round(row.mean_recall_at_k, 4),
                "mean_mrr": round(row.mean_mrr, 4),
                "mean_ndcg_at_k": round(row.mean_ndcg_at_k, 4),
                "negative_retrieval_empty_rate": round(row.negative_retrieval_empty_rate, 4),
                "answerable_non_empty_rate": round(row.answerable_non_empty_rate, 4),
            }
            for row in threshold_sweep
        ],
        "security_and_citation_checks": {
            "all_passed": all_security_passed,
            "checks": [
                {"check_name": chk.check_name, "passed": chk.passed, "detail": chk.detail}
                for chk in security_checks
            ],
        },
        "failed_cases": [
            {
                "case_id": item.case_id,
                "category": item.category,
                "notes": item.notes,
                "expected_insufficient": item.expected_insufficient,
                "actual_insufficient": item.actual_insufficient,
                "citation_statuses": item.citation_statuses,
            }
            for item in failed_cases
        ],
        "cases": [
            {
                "case_id": item.case_id,
                "category": item.category,
                "passed": item.passed,
                "precision_at_k": item.precision_at_k,
                "recall_at_k": item.recall_at_k,
                "mrr": item.mrr,
                "ndcg_at_k": item.ndcg_at_k,
                "citation_statuses": item.citation_statuses,
                "citation_valid": item.citation_valid,
                "insufficient_correct": item.insufficient_correct,
                "retrieval_latency_ms": round(item.retrieval_latency_ms, 2),
                "llm_latency_ms": round(item.llm_latency_ms, 2),
                "total_latency_ms": round(item.total_latency_ms, 2),
                "notes": item.notes,
            }
            for item in case_results
        ],
        "known_limitations": known_limitations,
    }


def render_markdown_report(summary: dict[str, Any]) -> str:
    """Format the evaluation summary dictionary as a clean human-readable Markdown report."""
    cfg = summary["configuration"]
    ds = summary["dataset"]
    ret = summary["retrieval_metrics"]
    qual = summary["quality_metrics"]
    res = summary["resource_and_latency"]
    sec = summary["security_and_citation_checks"]

    lines = [
        f"# DocuMind AI — RAG Evaluation Report ({summary['mode'].upper()} Mode)",
        "",
        f"- **Generated (UTC):** {summary['generated_at_utc']}",
        f"- **Model:** `{cfg['model_name']}` | **Embeddings:** `{cfg['embedding_model']}` | **Vector:** `{cfg['vector_backend']}`",
        f"- **Retrieval Config:** `top_k={cfg['top_k']}`, `max_context_chunks={cfg['max_context_chunks']}`, `similarity_threshold={cfg['similarity_threshold']}`",
        f"- **Hardware Baseline:** {cfg['hardware_baseline']}",
        "",
        "## 1. Dataset Summary",
        f"- Total cases: **{ds['total_cases']}** (Answerable: {ds['answerable_cases']}, Insufficient-evidence: {ds['insufficient_evidence_cases']})",
        f"- Categories: `{json.dumps(ds['categories'])}`",
        "",
        "## 2. Retrieval & Grounding Metrics",
        "| Metric | Value |",
        "|---|---|",
        f"| Precision@{ret['k']} | {ret['mean_precision_at_k']:.4f} |",
        f"| Recall@{ret['k']} | {ret['mean_recall_at_k']:.4f} |",
        f"| MRR | {ret['mean_mrr']:.4f} |",
        f"| NDCG@{ret['k']} | {ret['mean_ndcg_at_k']:.4f} |",
        f"| Citation Validity Accuracy | {qual['citation_validity_accuracy']:.4f} |",
        f"| Insufficient-Evidence Accuracy | {qual['insufficient_evidence_accuracy']:.4f} |",
        f"| Overall Case Pass Rate | {qual['passed_cases']}/{ds['total_cases']} ({qual['overall_case_pass_rate']:.2%}) |",
        "",
        "## 3. Resource & Latency Benchmark",
        f"- **Peak Process RSS:** {res['peak_process_rss_mb']:.2f} MB",
        f"- **Mean Embedding Latency:** {res['mean_embedding_latency_ms']:.2f} ms",
        f"- **Mean Retrieval Latency:** {res['mean_retrieval_latency_ms']:.2f} ms",
        f"- **Mean LLM Latency:** {res['mean_llm_latency_ms']:.2f} ms",
        f"- **Total Evaluation Duration:** {res['total_eval_duration_ms']:.2f} ms",
        "",
        "## 4. Similarity Threshold Comparison",
        "| Threshold | Precision@K | Recall@K | MRR | NDCG@K | Negative Empty Rate | Answerable Hit Rate |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in summary["threshold_comparison"]:
        lines.append(
            f"| {row['threshold']:.2f} | {row['mean_precision_at_k']:.4f} | {row['mean_recall_at_k']:.4f} "
            f"| {row['mean_mrr']:.4f} | {row['mean_ndcg_at_k']:.4f} "
            f"| {row['negative_retrieval_empty_rate']:.2%} | {row['answerable_non_empty_rate']:.2%} |"
        )

    lines.extend(["", "## 5. Citation & Security Verification Checks"])
    for chk in sec["checks"]:
        mark = "PASS" if chk["passed"] else "FAIL"
        lines.append(f"- **[{mark}] {chk['check_name']}**: {chk['detail']}")

    lines.extend(["", "## 6. Failed Evaluation Cases"])
    if not summary["failed_cases"]:
        lines.append("- None (0 failed cases).")
    else:
        for fc in summary["failed_cases"]:
            lines.append(f"- **{fc['case_id']}** ({fc['category']}): {'; '.join(fc['notes'])}")

    lines.extend(["", "## 7. Known Limitations"])
    for lim in summary["known_limitations"]:
        lines.append(f"- {lim}")

    return "\n".join(lines) + "\n"


def save_evaluation_reports(
    summary: dict[str, Any],
    *,
    output_dir: Path,
    mode: str,
) -> tuple[Path, Path]:
    """Write timestamped JSON and Markdown reports without ever overwriting prior artifacts."""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    base_name = f"rag_eval_{mode}_{stamp}"

    suffix_idx = 0
    while True:
        candidate = base_name if suffix_idx == 0 else f"{base_name}_{suffix_idx}"
        json_path = output_dir / f"{candidate}.json"
        md_path = output_dir / f"{candidate}.md"
        if not json_path.exists() and not md_path.exists():
            break
        suffix_idx += 1

    # Write exclusively via os.O_CREAT | os.O_EXCL to prevent accidental overwrite.
    json_bytes = (json.dumps(summary, indent=2) + "\n").encode("utf-8")
    md_bytes = render_markdown_report(summary).encode("utf-8")
    for target_path, raw_bytes in ((json_path, json_bytes), (md_path, md_bytes)):
        fd = os.open(str(target_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw_bytes)

    return json_path, md_path
