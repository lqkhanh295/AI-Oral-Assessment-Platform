"""Context-aware terminology & vocabulary recognition for Software Testing (ISTQB) and English Major Speaking.

Pipeline:
1. Detect domain ("software_testing" vs "english_speaking") from exam snapshot / question / speech language.
2. Extract candidate term/collocation spans from STT transcripts (plus question expected_concepts/hotwords).
3. Classify into domain-standardized categories via configured LLM (when enabled) or deterministic
   glossary matching, gated by confidence threshold tau = 0.75.
"""

from __future__ import annotations

import re
import time
from typing import Literal

from pydantic import BaseModel, Field

from . import ai
from .runtime_settings import settings

CONFIDENCE_THRESHOLD = 0.75

ISTQB_CATEGORIES = (
    "Testing Techniques",
    "Test Levels/Phases",
    "Test Artifacts/Work Products",
    "Defect & Execution Management",
    "Quality Types/Metrics",
)

ENGLISH_CATEGORIES = (
    "Topic Key Concepts",
    "Academic & Business Vocabulary",
    "Discourse & Coherence Markers",
    "Collocations & Idioms",
)

CategoryLiteral = Literal[
    "Testing Techniques",
    "Test Levels/Phases",
    "Test Artifacts/Work Products",
    "Defect & Execution Management",
    "Quality Types/Metrics",
    "Topic Key Concepts",
    "Academic & Business Vocabulary",
    "Discourse & Coherence Markers",
    "Collocations & Idioms",
]

# Core ISTQB CTFL v4.0.1 taxonomy aligned with LiemWhisper glossary_taxonomy_v1.json
ISTQB_GLOSSARY: dict[str, tuple[str, str]] = {
    # Testing Techniques
    "boundary value analysis": ("Boundary Value Analysis", "Testing Techniques"),
    "bva": ("Boundary Value Analysis", "Testing Techniques"),
    "equivalence partitioning": ("Equivalence Partitioning", "Testing Techniques"),
    "ep": ("Equivalence Partitioning", "Testing Techniques"),
    "decision table": ("Decision Table Testing", "Testing Techniques"),
    "decision table testing": ("Decision Table Testing", "Testing Techniques"),
    "state transition": ("State Transition Testing", "Testing Techniques"),
    "state transition testing": ("State Transition Testing", "Testing Techniques"),
    "use case testing": ("Use Case Testing", "Testing Techniques"),
    "exploratory testing": ("Exploratory Testing", "Testing Techniques"),
    "error guessing": ("Error Guessing", "Testing Techniques"),
    "pairwise testing": ("Pairwise Testing", "Testing Techniques"),
    "combinatorial testing": ("Combinatorial Testing", "Testing Techniques"),
    "mutation testing": ("Mutation Testing", "Testing Techniques"),
    "statement coverage": ("Statement Coverage", "Testing Techniques"),
    "branch coverage": ("Branch Coverage", "Testing Techniques"),
    "black-box": ("Black-box Testing", "Testing Techniques"),
    "white-box": ("White-box Testing", "Testing Techniques"),
    # Test Levels/Phases
    "unit test": ("Unit Testing", "Test Levels/Phases"),
    "unit testing": ("Unit Testing", "Test Levels/Phases"),
    "component testing": ("Component Testing", "Test Levels/Phases"),
    "integration testing": ("Integration Testing", "Test Levels/Phases"),
    "integration test": ("Integration Testing", "Test Levels/Phases"),
    "system testing": ("System Testing", "Test Levels/Phases"),
    "system test": ("System Testing", "Test Levels/Phases"),
    "acceptance testing": ("Acceptance Testing", "Test Levels/Phases"),
    "uat": ("User Acceptance Testing", "Test Levels/Phases"),
    "regression test": ("Regression Testing", "Test Levels/Phases"),
    "regression testing": ("Regression Testing", "Test Levels/Phases"),
    "smoke test": ("Smoke Testing", "Test Levels/Phases"),
    "smoke testing": ("Smoke Testing", "Test Levels/Phases"),
    "confirmation testing": ("Confirmation Testing", "Test Levels/Phases"),
    "re-testing": ("Confirmation Testing", "Test Levels/Phases"),
    "alpha testing": ("Alpha Testing", "Test Levels/Phases"),
    "beta testing": ("Beta Testing", "Test Levels/Phases"),
    # Test Artifacts/Work Products
    "test case": ("Test Case", "Test Artifacts/Work Products"),
    "test suite": ("Test Suite", "Test Artifacts/Work Products"),
    "test plan": ("Test Plan", "Test Artifacts/Work Products"),
    "test charter": ("Test Charter", "Test Artifacts/Work Products"),
    "test condition": ("Test Condition", "Test Artifacts/Work Products"),
    "test data": ("Test Data", "Test Artifacts/Work Products"),
    "test oracle": ("Test Oracle", "Test Artifacts/Work Products"),
    "test script": ("Test Script", "Test Artifacts/Work Products"),
    "test harness": ("Test Harness", "Test Artifacts/Work Products"),
    "test basis": ("Test Basis", "Test Artifacts/Work Products"),
    "traceability matrix": ("Traceability Matrix", "Test Artifacts/Work Products"),
    "expected result": ("Expected Result", "Test Artifacts/Work Products"),
    "stub": ("Test Stub", "Test Artifacts/Work Products"),
    "driver": ("Test Driver", "Test Artifacts/Work Products"),
    "mock": ("Mocking", "Test Artifacts/Work Products"),
    "mocking": ("Mocking", "Test Artifacts/Work Products"),
    # Defect & Execution Management
    "defect": ("Defect", "Defect & Execution Management"),
    "bug": ("Defect", "Defect & Execution Management"),
    "failure": ("Failure", "Defect & Execution Management"),
    "error": ("Error", "Defect & Execution Management"),
    "root cause": ("Root Cause", "Defect & Execution Management"),
    "defect lifecycle": ("Defect Lifecycle", "Defect & Execution Management"),
    "bug report": ("Defect Report", "Defect & Execution Management"),
    "defect report": ("Defect Report", "Defect & Execution Management"),
    "severity": ("Severity", "Defect & Execution Management"),
    "priority": ("Priority", "Defect & Execution Management"),
    "flaky test": ("Flaky Test", "Defect & Execution Management"),
    "assertion": ("Assertion", "Defect & Execution Management"),
    "entry criteria": ("Entry Criteria", "Defect & Execution Management"),
    "exit criteria": ("Exit Criteria", "Defect & Execution Management"),
    "incident": ("Test Incident", "Defect & Execution Management"),
    # Quality Types/Metrics
    "code coverage": ("Code Coverage", "Quality Types/Metrics"),
    "test coverage": ("Test Coverage", "Quality Types/Metrics"),
    "functional testing": ("Functional Testing", "Quality Types/Metrics"),
    "non-functional testing": ("Non-functional Testing", "Quality Types/Metrics"),
    "performance testing": ("Performance Testing", "Quality Types/Metrics"),
    "load testing": ("Load Testing", "Quality Types/Metrics"),
    "stress testing": ("Stress Testing", "Quality Types/Metrics"),
    "security testing": ("Security Testing", "Quality Types/Metrics"),
    "usability testing": ("Usability Testing", "Quality Types/Metrics"),
    "accessibility testing": ("Accessibility Testing", "Quality Types/Metrics"),
    "compatibility testing": ("Compatibility Testing", "Quality Types/Metrics"),
    "maintainability": ("Maintainability", "Quality Types/Metrics"),
    "reliability": ("Reliability", "Quality Types/Metrics"),
    "pass/fail": ("Pass/Fail Criteria", "Quality Types/Metrics"),
}

# English Major Speaking lexicon (ENT001-ENT503, TOEIC, Academic Speaking)
ENGLISH_SPEAKING_GLOSSARY: dict[str, tuple[str, str]] = {
    # Discourse & Coherence Markers (Fluency and Coherence)
    "first of all": ("first of all", "Discourse & Coherence Markers"),
    "in addition": ("in addition", "Discourse & Coherence Markers"),
    "moreover": ("moreover", "Discourse & Coherence Markers"),
    "furthermore": ("furthermore", "Discourse & Coherence Markers"),
    "on the other hand": ("on the other hand", "Discourse & Coherence Markers"),
    "for example": ("for example", "Discourse & Coherence Markers"),
    "for instance": ("for instance", "Discourse & Coherence Markers"),
    "as a result": ("as a result", "Discourse & Coherence Markers"),
    "consequently": ("consequently", "Discourse & Coherence Markers"),
    "in conclusion": ("in conclusion", "Discourse & Coherence Markers"),
    "from my perspective": ("from my perspective", "Discourse & Coherence Markers"),
    "to be honest": ("to be honest", "Discourse & Coherence Markers"),
    "however": ("however", "Discourse & Coherence Markers"),
    "therefore": ("therefore", "Discourse & Coherence Markers"),
    "meanwhile": ("meanwhile", "Discourse & Coherence Markers"),
    "nevertheless": ("nevertheless", "Discourse & Coherence Markers"),
    # Collocations & Idioms (Vocabulary Range and Accuracy)
    "get acquainted": ("get acquainted", "Collocations & Idioms"),
    "make friends": ("make friends", "Collocations & Idioms"),
    "take part in": ("take part in", "Collocations & Idioms"),
    "look forward to": ("look forward to", "Collocations & Idioms"),
    "achieve a goal": ("achieve a goal", "Collocations & Idioms"),
    "set a goal": ("set a goal", "Collocations & Idioms"),
    "make progress": ("make progress", "Collocations & Idioms"),
    "pay attention": ("pay attention", "Collocations & Idioms"),
    "keep in touch": ("keep in touch", "Collocations & Idioms"),
    "in the long run": ("in the long run", "Collocations & Idioms"),
    "on the whole": ("on the whole", "Collocations & Idioms"),
    "make up my mind": ("make up one's mind", "Collocations & Idioms"),
    # Academic & Business Vocabulary
    "etiquette": ("etiquette", "Academic & Business Vocabulary"),
    "personality": ("personality", "Academic & Business Vocabulary"),
    "extrovert": ("extrovert", "Academic & Business Vocabulary"),
    "introvert": ("introvert", "Academic & Business Vocabulary"),
    "motivation": ("motivation", "Academic & Business Vocabulary"),
    "milestone": ("milestone", "Academic & Business Vocabulary"),
    "responsibility": ("responsibility", "Academic & Business Vocabulary"),
    "collaboration": ("collaboration", "Academic & Business Vocabulary"),
    "communication": ("communication", "Academic & Business Vocabulary"),
    "opportunity": ("opportunity", "Academic & Business Vocabulary"),
    "perspective": ("perspective", "Academic & Business Vocabulary"),
    "experience": ("experience", "Academic & Business Vocabulary"),
    "beneficial": ("beneficial", "Academic & Business Vocabulary"),
    "significant": ("significant", "Academic & Business Vocabulary"),
    "essential": ("essential", "Academic & Business Vocabulary"),
    "challenging": ("challenging", "Academic & Business Vocabulary"),
    "confident": ("confident", "Academic & Business Vocabulary"),
    "itinerary": ("itinerary", "Academic & Business Vocabulary"),
    "reservation": ("reservation", "Academic & Business Vocabulary"),
    "accommodation": ("accommodation", "Academic & Business Vocabulary"),
    "demonstrate": ("demonstrate", "Academic & Business Vocabulary"),
    "strategy": ("strategy", "Academic & Business Vocabulary"),
}

PHONETIC_ALIASES: dict[str, str] = {
    "boundary value": "boundary value analysis",
    "equivalence partition": "equivalence partitioning",
    "regression": "regression testing",
    "smoke": "smoke testing",
    "unit": "unit testing",
}

POLYSEMOUS_TERMS = {"driver", "stub", "smoke", "pass/fail", "error", "failure", "regression", "unit"}

_ENGLISH_SPAN_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9_/-]*(?:\s+[A-Za-z][A-Za-z0-9_/-]*){0,3}\b")
_STOPWORDS = {
    "api", "app", "web", "test", "ok", "file", "json", "http", "url", "id", "the", "and", "or",
    "for", "with", "in", "on", "to", "of", "is", "are", "was", "were", "it", "this", "that",
}


def detect_domain(exam_snapshot: dict | None = None, question: dict | None = None) -> Literal["software_testing", "english_speaking"]:
    """Determine whether the exam/question belongs to English Speaking or Software Testing."""
    snap = exam_snapshot or {}
    q = question or {}
    if snap.get("speech_language") == "en":
        return "english_speaking"
    for c in snap.get("criteria", []) + q.get("criteria", []):
        name = str(c.get("name", "")).lower()
        if any(k in name for k in ("pronunciation", "grammar range", "vocabulary range", "fluency and coherence", "phát âm")):
            return "english_speaking"
    qtext = str(q.get("text", "")).lower()
    if any(k in qtext for k in ("istqb", "boundary", "equivalence", "decision table", "regression", "kiểm thử")):
        return "software_testing"
    return "software_testing"


def _build_glossary(domain: str, exam_snapshot: dict | None, question: dict | None) -> dict[str, tuple[str, str]]:
    if domain == "english_speaking":
        glossary = dict(ENGLISH_SPEAKING_GLOSSARY)
        q = question or {}
        snap = exam_snapshot or {}
        dynamic_terms: list[str] = []
        for item in q.get("expected_concepts", []) or []:
            if isinstance(item, str) and item.strip():
                dynamic_terms.append(item.strip())
        for item in q.get("english_terms", []) or []:
            if isinstance(item, dict) and item.get("term"):
                dynamic_terms.append(str(item["term"]).strip())
            elif isinstance(item, str) and item.strip():
                dynamic_terms.append(item.strip())
        for item in snap.get("hotwords", []) or []:
            if isinstance(item, str) and item.strip():
                dynamic_terms.append(item.strip())
        for term in dynamic_terms:
            key = term.lower()
            if len(key) >= 3 and key not in glossary:
                glossary[key] = (term, "Topic Key Concepts")
        return glossary
    return ISTQB_GLOSSARY


def _glossary_candidates(span: str, glossary: dict[str, tuple[str, str]], top_k: int = 5) -> list[dict[str, str]]:
    norm = span.lower().strip()
    norm = PHONETIC_ALIASES.get(norm, norm)
    tokens = set(re.findall(r"[a-z0-9]+", norm))
    scored: list[tuple[float, str, str, str]] = []
    for key, (canonical, cat) in glossary.items():
        if key == norm:
            scored.append((1.0, key, canonical, cat))
            continue
        ktoks = set(re.findall(r"[a-z0-9]+", key))
        if not ktoks or not tokens:
            continue
        overlap = len(tokens & ktoks) / len(tokens | ktoks)
        if overlap > 0:
            scored.append((overlap, key, canonical, cat))
    scored.sort(key=lambda item: item[0], reverse=True)
    seen = set()
    results = []
    for _, key, canonical, cat in scored:
        if canonical in seen:
            continue
        seen.add(canonical)
        results.append({"key": key, "canonical_form": canonical, "category": cat})
        if len(results) >= top_k:
            break
    return results


def extract_spans(
    transcript: str,
    *,
    domain: str = "software_testing",
    exam_snapshot: dict | None = None,
    question: dict | None = None,
) -> list[dict]:
    """Extract non-overlapping candidate term spans with character offsets."""
    if not transcript or not transcript.strip():
        return []
    glossary = _build_glossary(domain, exam_snapshot, question)
    aliases = PHONETIC_ALIASES if domain == "software_testing" else {}
    lower = transcript.lower()
    matches: list[dict] = []
    occupied: list[tuple[int, int]] = []

    def overlaps(s: int, e: int) -> bool:
        return any(not (e <= os_ or s >= oe_) for os_, oe_ in occupied)

    keys = sorted(list(glossary.keys()) + list(aliases.keys()), key=len, reverse=True)
    for key in keys:
        pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(key)}(?![A-Za-z0-9])", re.I)
        for m in pattern.finditer(lower):
            s, e = m.start(), m.end()
            if overlaps(s, e):
                continue
            target_key = aliases.get(key, key)
            canonical, category = glossary[target_key]
            conf = 0.72 if (domain == "software_testing" and (target_key in POLYSEMOUS_TERMS or key in aliases)) else 0.90
            occupied.append((s, e))
            matches.append({
                "term": transcript[s:e],
                "start": s,
                "end": e,
                "canonical_form": canonical,
                "category": category,
                "confidence": conf,
                "source": "glossary",
                "candidates": _glossary_candidates(transcript[s:e], glossary, top_k=5),
            })

    if domain == "software_testing":
        for m in _ENGLISH_SPAN_RE.finditer(transcript):
            s, e = m.start(), m.end()
            if overlaps(s, e):
                continue
            raw = m.group(0).strip()
            if len(raw) < 3 or raw.lower() in _STOPWORDS:
                continue
            cands = _glossary_candidates(raw, glossary, top_k=5)
            if not cands:
                continue
            occupied.append((s, e))
            matches.append({
                "term": raw,
                "start": s,
                "end": e,
                "canonical_form": cands[0]["canonical_form"],
                "category": cands[0]["category"],
                "confidence": 0.65,
                "source": "fuzzy",
                "candidates": cands,
            })

    matches.sort(key=lambda x: x["start"])
    return matches[:30]


class ClassifiedTermItem(BaseModel):
    term: str = Field(min_length=1, max_length=120)
    canonical_form: str = Field(min_length=1, max_length=120)
    category: CategoryLiteral
    reasoning: str = Field(min_length=1, max_length=300)
    confidence: float = Field(ge=0.0, le=1.0)


class TerminologyLLMOutput(BaseModel):
    terms: list[ClassifiedTermItem] = Field(default_factory=list, max_length=40)


def analyze(
    transcript: str,
    question: dict | None = None,
    *,
    exam_snapshot: dict | None = None,
    domain: str | None = None,
    use_llm: bool = True,
) -> dict:
    """Recognize, normalize, and classify domain terms in a candidate transcript."""
    started = time.perf_counter()
    resolved_domain = domain or detect_domain(exam_snapshot, question)
    spans = extract_spans(
        transcript,
        domain=resolved_domain,
        exam_snapshot=exam_snapshot,
        question=question,
    )
    if not spans:
        return {
            "status": "COMPLETED",
            "domain": resolved_domain,
            "threshold": CONFIDENCE_THRESHOLD,
            "terms": [],
            "counts_by_category": {},
            "review_required": False,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "engine": "deterministic",
        }

    cfg = settings()
    llm_by_term: dict[str, dict] = {}
    engine = "deterministic"

    if use_llm and cfg.ai_provider != "demo":
        try:
            allowed_cats = (
                ", ".join(ENGLISH_CATEGORIES)
                if resolved_domain == "english_speaking"
                else ", ".join(ISTQB_CATEGORIES)
            )
            payload = {
                "domain": resolved_domain,
                "question": (question or {}).get("text", ""),
                "transcript": transcript[:4000],
                "candidates": [{"term": s["term"], "top_glossary": s["candidates"]} for s in spans],
            }
            out = ai.structured(
                f"Classify each extracted term in the transcript into exactly one category: {allowed_cats}. "
                "Return canonical_form, category, brief Vietnamese/English reasoning, and calibrated confidence (0..1). "
                "Do not invent terms not present in candidates.",
                payload,
                TerminologyLLMOutput,
            ).model_dump(mode="json")
            llm_by_term = {item["term"].lower(): item for item in out.get("terms", [])}
            engine = f"llm:{cfg.llm_model}"
        except Exception:
            engine = "deterministic-fallback"

    terms: list[dict] = []
    counts: dict[str, int] = {}
    any_review = False
    ref_label = "English Speaking Rubric" if resolved_domain == "english_speaking" else "ISTQB CTFL v4.0.1"

    for span in spans:
        llm = llm_by_term.get(span["term"].lower())
        canonical = llm["canonical_form"] if llm else span["canonical_form"]
        category = llm["category"] if llm else span["category"]
        confidence = round(float(llm["confidence"] if llm else span["confidence"]), 3)
        reasoning = (
            llm["reasoning"]
            if llm
            else f"Đối chiếu {ref_label} ({span['source']}): chuẩn hóa thành '{canonical}'."
        )
        needs_review = confidence < CONFIDENCE_THRESHOLD
        if needs_review:
            any_review = True
        counts[category] = counts.get(category, 0) + 1
        terms.append({
            "term": span["term"],
            "start": span["start"],
            "end": span["end"],
            "canonical_form": canonical,
            "category": category,
            "reasoning": reasoning,
            "confidence": confidence,
            "needs_review": needs_review,
        })

    return {
        "status": "COMPLETED",
        "domain": resolved_domain,
        "threshold": CONFIDENCE_THRESHOLD,
        "terms": terms,
        "counts_by_category": counts,
        "review_required": any_review,
        "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        "engine": engine,
    }
