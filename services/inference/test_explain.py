import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "ml"))
sys.path.insert(0, str(Path(__file__).parent))
from app import explain, factor_label, top_factors  # noqa: E402
from features import CATEGORY_INDEX, FEATURE_NAMES  # noqa: E402

QUIET = {"cnt_10m": 0, "category": CATEGORY_INDEX["W"], "email_match": None}


def test_quiet_transaction_has_only_the_default_reason():
    assert explain(QUIET) == ["model score only"]


def test_velocity_product_and_factors_are_named():
    reasons = explain({**QUIET, "cnt_10m": 4, "category": CATEGORY_INDEX["C"]}, ["C1", "amount"])
    assert reasons[0] == "velocity: 5 payments in 10 minutes"
    assert reasons[1].startswith("product C")
    assert reasons[-1] == "top model factors: Vesta counter C1, amount"


def test_top_factors_only_lists_features_that_raised_the_score():
    contribs = [0.0] * (len(FEATURE_NAMES) + 1)  # last entry is the bias term
    contribs[FEATURE_NAMES.index("C4")] = 0.9
    contribs[FEATURE_NAMES.index("D2")] = 0.4
    contribs[FEATURE_NAMES.index("amount")] = -2.0
    assert top_factors(contribs) == ["C4", "D2"]
    assert factor_label("D2") == "Vesta day gap D2" and factor_label("card_type") == "card type"
