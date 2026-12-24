"""Unit tests for the reusable deterministic Brand Safety validator."""

from marketpilot.validation import check_prohibited_claims


def test_clean_text_passes_brand_safety() -> None:
    report = check_prohibited_claims(
        {"asset_1": "Smooth cold brew ready in your fridge all week."},
        ("cures fatigue", "guaranteed weight loss"),
    )
    assert report.passed is True
    assert report.findings == ()
    assert report.risk_flags == ()


def test_detects_case_insensitive_phrases_and_deduplicates_claims() -> None:
    report = check_prohibited_claims(
        {
            "asset_1": "Coffee that CURES FATIGUE every morning.",
            "asset_2": "Clean brew with no exaggerated health pitch.",
            "asset_3": "Guaranteed Weight Loss in 7 days!",
        },
        ("cures fatigue", " Cures Fatigue ", "", "guaranteed weight loss"),
    )
    assert report.passed is False
    assert report.risk_flags == (
        "prohibited_claim:asset_1:cures fatigue",
        "prohibited_claim:asset_3:guaranteed weight loss",
    )
