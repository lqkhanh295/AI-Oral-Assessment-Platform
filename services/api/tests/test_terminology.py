from app import terminology


def test_extracts_and_classifies_istqb_terms_in_vietnamese_transcript():
    text = (
        "Khi kiểm thử API tuổi 18 đến 65, em áp dụng equivalence partitioning và "
        "boundary value analysis để thiết kế test case, sau đó chạy regression testing."
    )
    res = terminology.analyze(text, use_llm=False)
    assert res["status"] == "COMPLETED"
    assert res["domain"] == "software_testing"
    assert res["threshold"] == 0.75
    by_canonical = {t["canonical_form"]: t for t in res["terms"]}
    assert by_canonical["Equivalence Partitioning"]["category"] == "Testing Techniques"
    assert by_canonical["Boundary Value Analysis"]["category"] == "Testing Techniques"
    assert by_canonical["Test Case"]["category"] == "Test Artifacts/Work Products"
    assert by_canonical["Regression Testing"]["category"] == "Test Levels/Phases"
    assert res["review_required"] is False


def test_confidence_gate_flags_polysemous_or_alias_terms_below_tau():
    text = "Em dùng driver và boundary value để chạy thử."
    res = terminology.analyze(text, use_llm=False)
    assert res["review_required"] is True
    assert all(t["needs_review"] is True for t in res["terms"])
    assert all(t["confidence"] < 0.75 for t in res["terms"])


def test_non_technical_vietnamese_speech_has_zero_hallucinated_terms():
    text = "Hôm nay trời mưa nên em đi học hơi trễ một chút ạ."
    res = terminology.analyze(text, use_llm=False)
    assert res["terms"] == []
    assert res["review_required"] is False


def test_english_major_speaking_extracts_discourse_collocations_and_topic_concepts():
    snapshot = {
        "speech_language": "en",
        "hotwords": ["cultural diversity", "eye contact"],
        "criteria": [{"name": "Pronunciation", "max_score": 2, "weight": 20}],
    }
    question = {
        "text": "Discuss workplace etiquette in an international team.",
        "expected_concepts": ["etiquette", "mutual respect"],
    }
    text = (
        "First of all, workplace etiquette is essential for collaboration. "
        "For example, maintaining eye contact and mutual respect helps us get acquainted faster."
    )
    res = terminology.analyze(text, question=question, exam_snapshot=snapshot, use_llm=False)
    assert res["domain"] == "english_speaking"
    by_canonical = {t["canonical_form"].lower(): t for t in res["terms"]}
    assert by_canonical["first of all"]["category"] == "Discourse & Coherence Markers"
    assert by_canonical["get acquainted"]["category"] == "Collocations & Idioms"
    assert by_canonical["collaboration"]["category"] == "Academic & Business Vocabulary"
    assert by_canonical["eye contact"]["category"] == "Topic Key Concepts"
    assert by_canonical["mutual respect"]["category"] == "Topic Key Concepts"
