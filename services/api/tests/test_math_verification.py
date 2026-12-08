"""Objective O5: Hand-checkable mathematical verification test suite.

Verifies core equations with round-number inputs before full-scale experiments:
1. Cosine similarity (orthogonal, collinear, opposite, 3-4-5 vector check)
2. Confusion matrix metrics (Precision, Recall, F1, Macro-averaged F1 across 5 ISTQB categories)
3. Latency decomposition L = L_span + L_embed + L_retrieve + L_infer and mean/std
4. Operational cost sum separating direct API cost from electricity and amortized hardware cost
"""

import math
import statistics


def approx(a: float, b: float, tol: float = 1e-9) -> bool:
    return math.isclose(a, b, rel_tol=tol, abs_tol=tol)


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def prf1(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return precision, recall, f1


def test_cosine_similarity_hand_checkable():
    # Orthogonal -> 0.0
    assert approx(cosine_similarity([1.0, 0.0], [0.0, 1.0]), 0.0)
    # Collinear -> 1.0
    assert approx(cosine_similarity([3.0, 4.0], [6.0, 8.0]), 1.0)
    # Opposite -> -1.0
    assert approx(cosine_similarity([1.0, 0.0], [-1.0, 0.0]), -1.0)
    # (3, 4) . (4, 3) / (5 * 5) = 24 / 25 = 0.96
    assert approx(cosine_similarity([3.0, 4.0], [4.0, 3.0]), 0.96)


def test_confusion_matrix_and_macro_f1_five_istqb_categories():
    # Synthetic 5-category counts (TP, FP, FN) with exact hand-checkable F1 values
    categories = [
        (8, 2, 2),  # P=0.8, R=0.8, F1=0.8
        (9, 1, 1),  # P=0.9, R=0.9, F1=0.9
        (6, 2, 2),  # P=0.75, R=0.75, F1=0.75
        (10, 0, 0),  # P=1.0, R=1.0, F1=1.0
        (4, 1, 1),  # P=0.8, R=0.8, F1=0.8
    ]
    f1_scores = [prf1(tp, fp, fn)[2] for tp, fp, fn in categories]
    for got, exp in zip(f1_scores, [0.8, 0.9, 0.75, 1.0, 0.8], strict=True):
        assert approx(got, exp)
    macro_f1 = sum(f1_scores) / len(categories)
    assert approx(macro_f1, 0.85)


def test_latency_decomposition_mean_and_std():
    # L = L_span + L_embed + L_retrieve + L_infer (in ms)
    trials = [
        (100.0, 50.0, 50.0, 800.0),   # 1000 ms
        (120.0, 60.0, 40.0, 980.0),   # 1200 ms
        (110.0, 55.0, 45.0, 890.0),   # 1100 ms
    ]
    totals = [sum(t) for t in trials]
    for got, exp in zip(totals, [1000.0, 1200.0, 1100.0], strict=True):
        assert approx(got, exp)
    assert approx(statistics.mean(totals), 1100.0)
    assert approx(statistics.stdev(totals), 100.0)


def test_operational_cost_separation():
    # Local quantized pipeline: direct API cost = 0, electricity + amortized hardware > 0
    kwh_used = 0.5
    price_per_kwh = 3000.0  # VND
    amortized_hw_vnd = 2000.0
    local_total = 0.0 + (kwh_used * price_per_kwh) + amortized_hw_vnd
    assert approx(local_total, 3500.0)

    # Cloud API baseline: direct API cost separated from local electricity/hardware
    api_calls = 1000
    cost_per_call_vnd = 25.0
    cloud_direct_api = api_calls * cost_per_call_vnd
    assert approx(cloud_direct_api, 25000.0)
