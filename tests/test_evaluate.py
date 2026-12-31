"""The accuracy scoring rules, on hand-made reports."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import evaluate as ev  # noqa: E402

FACTS = {"confidence": {"label": "High"}, "key_statements": ["Cancellations: 1659."], "x": 1659}


def state(report, label="High", problems=None):
    return {"report": report, "facts": dict(FACTS, confidence={"label": label}), "docs": [],
            "problems": problems or [], "attempt": 1}


GOOD_OCT = ("**FINDING**\nCancellations rose to 1659, linked to the payment gateway problems after the "
            "October 1 release.\n**EVIDENCE**\n- See INC-007.\n**ANALYSIS**\nAssociation only.")
CALM = ("**FINDING**\nCancellations changed little and no clear cause was found.\n"
        "**EVIDENCE**\n- 1659.\n**ANALYSIS**\nNothing stands out.")


def test_a_correct_october_report_scores_100():
    row = ev.score("2026-10", state(GOOD_OCT), 10)
    assert row["score"] == 100 and row["source_ok"] is True


def test_a_calm_month_that_invents_the_gateway_story_fails_the_finding():
    row = ev.score("2026-06", state(GOOD_OCT, label="Low"), 10)
    assert row["finding_ok"] is False and row["confidence_ok"] is True and row["source_ok"] is None


def test_a_calm_month_report_that_stays_calm_passes():
    assert ev.score("2026-06", state(CALM, label="Low"), 10)["score"] == 100


def test_invented_numbers_and_causal_claims_are_caught():
    bad = GOOD_OCT.replace("1659", "1700") + " This was caused by the release."
    row = ev.score("2026-10", state(bad, problems=["x"]), 10)
    assert not row["numbers_ok"] and not row["no_causal_ok"] and not row["checks_ok"]


def test_a_calm_month_may_mention_payments_without_claiming_a_cause():
    # the June report that the first scorer wrongly failed
    calm = ("**FINDING**\nCancellations were 1169, against a normal 1176.6. The change is small, and the "
            "payment-ticket change was -4.3%.\n**EVIDENCE**\n- 1659.")
    assert ev.score("2026-06", state(calm, label="Low"), 10)["finding_ok"] is True


def test_a_calm_month_that_links_the_change_to_payments_fails():
    bad = "**FINDING**\nCancellations rose, linked to more failed payments.\n**EVIDENCE**\n- 1659."
    assert ev.score("2026-06", state(bad, label="Low"), 10)["finding_ok"] is False


def test_a_fall_written_without_a_minus_sign_counts_as_mentioned():
    facts = {"required_numbers": [-0.6, 1169]}
    assert ev.iv.missing_key_numbers("1169 cancellations, 0.6% lower than normal", facts) == []
    assert ev.iv.missing_key_numbers("1169 cancellations", facts) == [-0.6]
