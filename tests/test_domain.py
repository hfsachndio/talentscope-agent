from app.agent import domain
from app.samples import CSM

GOLD_RUBRIC = CSM["rubric"]

R = [{"id": "a", "name": "A", "kind": "must", "weight": 5}, {"id": "b", "name": "B", "kind": "nice", "weight": 1},
     {"id": "rf", "name": "Fluff", "kind": "red_flag", "weight": 2}]


def test_overall_score_weighted_and_banded():
    score, band, notes = domain.overall_score(R, {"a": 5, "b": 5, "rf": 0})
    assert score == 100 and band == "strong_yes" and notes == []
    score, band, _ = domain.overall_score(R, {"a": 3, "b": 0})
    assert score == 50.0 and band == "maybe"
    score, band, _ = domain.overall_score(R, {"a": 2, "b": 2})  # related work everywhere = 40
    assert score == 40.0 and band == "maybe"
    assert domain.overall_score(R, {"a": 2, "b": 1})[1] == "no"


def test_red_flag_penalty_and_must_have_cap():
    score, band, notes = domain.overall_score(R, {"a": 5, "b": 5, "rf": 4})
    assert score == 88.0 and any("Red flag" in n for n in notes)
    crit = [{"id": "m", "name": "Must", "kind": "must", "weight": 5},
            {"id": "n", "name": "Nice", "kind": "nice", "weight": 5}]
    score, band, notes = domain.overall_score(crit, {"m": 1, "n": 5})
    assert band in ("maybe", "no") and any("caps" in n for n in notes)


def test_score_is_bounded_and_ignores_unknown_ids():
    score, _, _ = domain.overall_score(GOLD_RUBRIC, {"retention_track_record": 99, "nope": 5})
    assert 0 <= score <= 100


def test_verify_evidence_drops_hallucinated_quotes():
    text = "Shipped a LangGraph agent used by 140 finance teams.\nBuilt Next.js storefront features."
    scores = [{"criterion_id": "a", "score": 4, "evidence": ["Shipped a LangGraph agent used by 140 finance teams"],
               "rationale": "ok"},
              {"criterion_id": "b", "score": 4, "evidence": ["Led a team of 50 engineers at Google"], "rationale": "x"}]
    out, dropped = domain.verify_evidence(scores, text)
    assert dropped == 1
    assert out[0]["score"] == 4 and out[0]["evidence"]
    assert out[1]["score"] == 2 and out[1]["evidence"] == [] and "reduced" in out[1]["rationale"]


def test_quote_matching_tolerates_pdf_line_breaks():
    assert domain.quote_in_text("cutting month-end close time by 38%",
                                "used by 140 finance teams, cutting month-end\nclose time by 38%.")


def test_knockouts():
    rules = {"min_years": 2, "required_skills": ["python", "typescript"], "max_notice_weeks": 8}
    ok = domain.apply_knockouts(rules, {"years_experience": 4, "skills": ["Python", "TypeScript"], "notice_period_weeks": 4})
    assert ok.passed and not ok.reasons
    bad = domain.apply_knockouts(rules, {"years_experience": 1, "skills": ["python"], "notice_period_weeks": 12})
    assert not bad.passed and len(bad.reasons) == 3
    unknown = domain.apply_knockouts({"max_notice_weeks": 8}, {})
    assert unknown.passed and unknown.checks[0]["ok"] is None  # unstated ≠ rejected


def test_work_authorization_rules():
    rules = {"work_authorization": ["Pakistan"]}
    assert domain.apply_knockouts(rules, {"work_authorization": ["Pakistan"]}).passed
    assert not domain.apply_knockouts(rules, {"work_authorization": ["Germany"]}).passed
    assert not domain.apply_knockouts(rules, {"needs_sponsorship": True}).passed
    assert domain.apply_knockouts(rules, {}).checks[0]["ok"] is None


def test_timeline_flags_overlap_gap_hopping():
    tl = [{"title": "Lead", "company": "A", "start": "2021-01", "end": "2023-12", "employment_type": "full_time"},
          {"title": "Senior", "company": "B", "start": "2021-06", "end": "2024-06", "employment_type": "full_time"},
          {"title": "Dev", "company": "C", "start": "2018-01", "end": "2019-01", "employment_type": "full_time"}]
    kinds = {f["kind"] for f in domain.timeline_flags(tl)}
    assert {"inconsistent_dates", "employment_gap"} <= kinds
    hop = [{"title": f"R{i}", "company": "X", "start": f"20{20 + i}-01", "end": f"20{20 + i}-06"} for i in range(3)]
    assert any(f["kind"] == "job_hopping" for f in domain.timeline_flags(hop))
    assert domain.timeline_flags([{"title": "x", "start": "garbage", "end": ""}]) == []
