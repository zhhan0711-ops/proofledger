from types import SimpleNamespace
from app.services.triage import evaluate_candidate

def score(value, missing=None):
    return SimpleNamespace(score=value, missing_components_json=missing or [])

def test_triage_categories_are_deterministic_and_explained():
    active=SimpleNamespace(status="active")
    assert evaluate_candidate(active, score(90), "low")["triage_category"] == "quick_review"
    missing=evaluate_candidate(active, score(70,["item_condition_evidence"]), "medium")
    assert missing["triage_category"] == "needs_evidence"
    assert missing["suggested_next_action"]
    blocked=SimpleNamespace(status="blocked")
    assert evaluate_candidate(blocked, score(50), "high")["triage_category"] == "data_resolution"
