import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "worker"))
from detector import MIN_EVENTS, is_spike, threshold  # noqa: E402


def test_normal_traffic_is_not_a_spike():
    assert not is_spike(failed=3, total=600, baseline=0.021)      # 0.5%


def test_outage_is_a_spike():
    assert is_spike(failed=240, total=600, baseline=0.021)        # 40%


def test_too_few_events_never_opens_an_incident():
    assert not is_spike(failed=20, total=MIN_EVENTS - 1, baseline=0.021)


def test_limit_is_at_least_double_the_baseline():
    assert threshold(0.021, 100_000) >= 0.042


def test_limit_is_wider_with_less_data():
    assert threshold(0.021, 60) > threshold(0.021, 6000)


def test_just_above_double_but_within_noise_is_not_a_spike():
    # 4.5% of 60 payments is 2.7 failures: too few to be sure
    assert not is_spike(failed=3, total=60, baseline=0.021)
