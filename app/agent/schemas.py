"""Typed contracts between the LLM and the rest of the system."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

CriterionKind = Literal["must", "nice", "red_flag"]
Recommendation = Literal["strong_yes", "yes", "maybe", "no"]


class Criterion(BaseModel):
    id: str = Field(description="short snake_case id, e.g. 'langgraph_production'")
    name: str = Field(description="3-6 word human label")
    description: str = Field(description="what the recruiter is looking for, one sentence")
    weight: int = Field(ge=1, le=5, description="importance 1 (low) to 5 (critical)")
    kind: CriterionKind = Field(description="must = required, nice = bonus, red_flag = penalise if present")
    signals: list[str] = Field(default_factory=list, description="2-4 concrete things in a CV that count as evidence")


class Rubric(BaseModel):
    criteria: list[Criterion] = Field(min_length=3, max_length=10)
    rationale: str = Field(description="one short paragraph on how the rubric maps to the job")


class Role(BaseModel):
    title: str
    company: str = ""
    start: str = Field(default="", description="YYYY-MM or YYYY")
    end: str = Field(default="", description="YYYY-MM, YYYY, or 'present'")
    employment_type: Literal["full_time", "part_time", "contract", "internship", "unknown"] = "unknown"


class CandidateFacts(BaseModel):
    full_name: str = ""
    email: str = ""
    location: str = ""
    years_experience: float = 0
    current_title: str = ""
    work_authorization: list[str] = Field(default_factory=list,
                                          description="countries the candidate says they can work in without sponsorship")
    needs_sponsorship: bool | None = None
    notice_period_weeks: int | None = None
    skills: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    timeline: list[Role] = Field(default_factory=list)


class CriterionScore(BaseModel):
    criterion_id: str
    score: int = Field(ge=0, le=5, description="0 = no evidence, 3 = solid, 5 = exceptional")
    evidence: list[str] = Field(default_factory=list,
                                description="verbatim quotes (max 25 words each) copied from the CV; empty if none")
    rationale: str = Field(description="one sentence")


class FlagOut(BaseModel):
    kind: Literal["keyword_stuffing", "inflated_title", "inconsistent_dates", "unverifiable_claim",
                  "ai_generated_text", "job_hopping", "employment_gap", "other"]
    severity: Literal["low", "medium", "high"]
    detail: str
    evidence: str = ""


class ScreenResult(BaseModel):
    scores: list[CriterionScore]
    strengths: list[str] = Field(max_length=4)
    gaps: list[str] = Field(max_length=4)
    red_flags: list[FlagOut] = Field(default_factory=list)
    summary: str = Field(description="2 sentences, neutral tone, refers to 'the candidate'")
    recommendation: Recommendation
    relevant_years: float | None = Field(default=None, ge=0, le=60,
                                         description="years of experience directly relevant to THIS role, "
                                                     "from the CV's dates; null if it cannot be told")
    relevant_experience: str = Field(default="", max_length=200,
                                     description="one short line: which experience counts as relevant and where")


class PoolAnswer(BaseModel):
    answer: str
    candidates: list[str] = Field(default_factory=list, description="candidate ids, best match first")
