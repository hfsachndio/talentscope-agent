"""Evaluation suite: runs the blind scorer on the labelled sample pack and measures quality.

Metrics
  band_accuracy        recommendation falls in the case's accepted bands
  range_accuracy       overall score within the expected [min, max]
  knockout_accuracy    deterministic knockout result matches the label
  ranking_accuracy     per role, the labelled strongest candidate ranks #1 among knockout passers
  evidence_precision   share of quoted evidence that is verbatim in the CV (before we drop bad quotes)
  p50 / p95 latency    per scored case
"""
from __future__ import annotations

import asyncio
import statistics
import time

from .. import db, samples
from ..agent import domain
from ..llm import ModelConfig, RunUsage, UsageTracker, current_usage  # noqa: F401  (UsageTracker for symmetry)
from .redact import redact
from .screening import score_text


async def run_suite(cfg: ModelConfig, triggered_by: str | None) -> dict:
    ev = await db.fetchrow(
        "insert into public.eval_runs (triggered_by, model, prompt_version) values (%s,%s,%s) returning id",
        triggered_by, cfg.chat_model, cfg.prompt_version)
    eval_id = str(ev["id"])
    usage = RunUsage(primary_model=cfg.chat_model)
    token = current_usage.set(usage)
    results: list[dict] = []
    try:
        async def one(role: dict, cv: dict) -> dict:
            exp = cv["expected"]
            ko = domain.apply_knockouts(role["job"]["knockouts"], cv["facts"])
            red = redact(cv["text"], names=[cv["facts"]["full_name"]]).text
            t0 = time.perf_counter()
            base = {"role": role["key"], "role_title": role["job"]["title"], "case": cv["key"],
                    "name": cv["facts"]["full_name"], "strongest": bool(cv.get("strongest"))}
            try:
                res = await score_text(red, role["rubric"], cfg)
            except Exception as e:  # noqa: BLE001
                return {**base, "error": str(e)[:200], "expected": exp, "knockout_ok": ko.passed == exp["knockout"]}
            latency = int((time.perf_counter() - t0) * 1000)
            quotes_total = sum(len(c["evidence"]) for c in res["criteria"]) + res["quotes_dropped"]
            return {
                **base, "score": res["overall"],
                "recommendation": res["recommendation"], "expected": exp,
                "band_ok": res["recommendation"] in exp["bands"],
                "range_ok": exp["min"] <= res["overall"] <= exp["max"],
                "knockout_ok": ko.passed == exp["knockout"], "knockout_passed": ko.passed,
                "quotes_total": quotes_total, "quotes_dropped": res["quotes_dropped"], "latency_ms": latency,
                "detail": {k: res[k] for k in ("criteria", "strengths", "gaps", "summary", "llm_flags",
                                               "relevant_years", "relevant_experience")},
            }

        results = list(await asyncio.gather(*(one(role, cv) for role, cv in samples.all_cases())))
        scored = [r for r in results if "error" not in r]
        lat = sorted(r["latency_ms"] for r in scored) or [0]
        ranking: dict[str, bool] = {}
        for key in samples.SAMPLE_ROLES:
            passers = sorted([r for r in scored if r["role"] == key and r["knockout_passed"]],
                             key=lambda r: r["score"], reverse=True)
            ranking[key] = bool(passers and passers[0]["strongest"])
        qt = sum(r["quotes_total"] for r in scored)
        metrics = {
            "cases": len(results), "errors": len(results) - len(scored),
            "band_accuracy": round(sum(r["band_ok"] for r in scored) / max(1, len(scored)), 3),
            "range_accuracy": round(sum(r["range_ok"] for r in scored) / max(1, len(scored)), 3),
            "knockout_accuracy": round(sum(r["knockout_ok"] for r in results) / max(1, len(results)), 3),
            "roles": len(ranking),
            "ranking_accuracy": round(sum(ranking.values()) / max(1, len(ranking)), 3),
            "ranking_ok": all(ranking.values()),
            "ranking_by_role": ranking,
            "evidence_precision": round(1 - sum(r["quotes_dropped"] for r in scored) / qt, 3) if qt else None,
            "p50_latency_ms": int(statistics.median(lat)),
            "p95_latency_ms": lat[min(len(lat) - 1, int(round(0.95 * (len(lat) - 1))))],
            **usage.as_dict(),
        }
        status = "completed" if not metrics["errors"] else ("failed" if not scored else "completed")
    except Exception as e:  # noqa: BLE001
        metrics, status = {"error": str(e)[:300]}, "failed"
    finally:
        current_usage.reset(token)
    await db.execute("update public.eval_runs set status=%s, metrics=%s, results=%s, finished_at=now() where id=%s",
                     status, db.jb(metrics), db.jb(results), eval_id)
    return {"id": eval_id, "status": status, "metrics": metrics, "results": results}
