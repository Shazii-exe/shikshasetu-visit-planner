from datetime import date, timedelta
from decimal import Decimal

import pytest

import scoring
from data import SCHOOLS, STUDENTS

BY_ID = {s["id"]: s for s in STUDENTS}


# Step 1 -------------------------------------------------------------------

def test_school_quotas_match_case_study():
    q = scoring.school_quotas(SCHOOLS, 100)
    assert [q[i] for i in range(1, 11)] == [7, 9, 10, 10, 13, 6, 14, 9, 10, 12]


def test_quotas_add_up_to_exactly_100():
    assert sum(scoring.school_quotas(SCHOOLS, 100).values()) == 100


def test_days_missed_example():
    assert scoring.days_missed(100, 65) == Decimal("35")
    assert scoring.days_missed(95, 76) == Decimal("22.8")


def test_largest_remainder_gives_leftovers_to_biggest_fractions():
    shares, _, _ = scoring.largest_remainder([1, 1, 1], 10)
    assert shares == [4, 3, 3]
    assert sum(shares) == 10


# Step 2 -------------------------------------------------------------------

EXPECTED = {
    "ST012": "60.0", "ST009": "59.8", "ST007": "57.0", "ST004": "52.3",
    "ST006": "40.0", "ST002": "38.5", "ST003": "37.8", "ST011": "37.5",
    "ST010": "36.5", "ST005": "26.3", "ST008": "21.3", "ST001": "21.0",
}


@pytest.mark.parametrize("sid,expected", sorted(EXPECTED.items()))
def test_risk_scores_match_case_study(sid, expected):
    assert scoring.display_score(BY_ID[sid]) == Decimal(expected)


def test_st004_is_exactly_52_25_and_rounds_up():
    assert scoring.risk_score(BY_ID["ST004"]) == Decimal("52.25")
    assert str(scoring.display_score(BY_ID["ST004"])) == "52.3"


def test_ranking_order():
    rows = scoring.rank_students(STUDENTS)
    assert [r["id"] for r in rows] == list(EXPECTED.keys())


def test_groups():
    groups = {r["id"]: r["group"] for r in scoring.rank_students(STUDENTS)}
    assert [k for k, g in groups.items() if g == "High"] == ["ST012", "ST009", "ST007", "ST004"]
    assert sorted(k for k, g in groups.items() if g == "Low") == ["ST001", "ST005", "ST008"]


def test_parts_add_up_to_total():
    for s in STUDENTS:
        assert sum(scoring.score_parts(s).values()) == scoring.risk_score(s)


def test_distance_is_capped():
    far = dict(BY_ID["ST009"], distance_km=40)
    assert scoring.score_parts(far)["distance"] == Decimal(15)


def test_bad_weights_are_refused():
    with pytest.raises(ValueError):
        scoring.score_parts(BY_ID["ST001"], {"attendance": 50, "score": 25, "distance": 15, "never": 5})


# Step 3 -------------------------------------------------------------------

def test_action_rules_on_sample():
    actions = {r["id"]: r["action"]["code"] for r in scoring.rank_students(STUDENTS)}
    assert sorted(k for k, a in actions.items() if a == "rethink") == ["ST004", "ST009"]
    assert [k for k, a in actions.items() if a == "learning"] == []
    assert sorted(k for k, a in actions.items() if a == "monitor") == ["ST001", "ST005", "ST008"]
    assert sorted(k for k, a in actions.items() if a == "visit") == [
        "ST002", "ST003", "ST006", "ST007", "ST010", "ST011", "ST012"]


def test_learning_support_rule():
    child = {"id": "X", "school": 1, "attendance": 80, "prev_score": 40, "distance_km": 1, "past_visits": 0}
    assert scoring.decide_action(child, "Low")["code"] == "learning"


def test_cooldown_blocks_queue_for_28_days():
    today = date(2026, 11, 25)
    child = BY_ID["ST012"]
    assert scoring.decide_action(child, "High", today - timedelta(days=27), today)["code"] == "cooldown"
    assert scoring.decide_action(child, "High", today - timedelta(days=28), today)["code"] == "visit"


def test_quota_marks_inside_line():
    rows = scoring.rank_students(STUDENTS, quotas={i: 1 for i in range(1, 11)})
    school1 = [r for r in rows if r["school"] == 1]
    # ST002 is the only queued child at school 1, so it sits inside a quota of 1.
    assert [(r["id"], r["inside_quota"]) for r in school1] == [("ST002", True), ("ST001", None)]
    assert scoring.cut_line(school1, 1)["reached"] is False


def test_compare_two_children():
    rows = {r["id"]: r for r in scoring.rank_students(STUDENTS)}
    result = scoring.compare(rows["ST012"], rows["ST007"])
    assert result["gap"] == Decimal("3.00")
    assert result["summary"].startswith("ST012 is 3.00 points higher than ST007")


# Settings, stability, fairness ---------------------------------------------

def test_rebalance_keeps_total_100():
    w = scoring.rebalance_weights(scoring.BASELINE_WEIGHTS, "attendance", 70)
    assert w["attendance"] == 70
    assert sum(w.values()) == 100


def test_stability_reports_five_runs():
    result = scoring.stability_test(STUDENTS)
    assert result["total_runs"] == 5
    assert all(len(run["top"]) == 4 for run in result["runs"])


def test_fairness_without_distance_has_zero_distance_points():
    w = scoring.without_distance(scoring.BASELINE_WEIGHTS)
    assert w["distance"] == 0
    result = scoring.fairness_check(STUDENTS)
    assert len(result["rows"]) == 12


def test_follow_up_due_after_28_days():
    visit = date(2026, 10, 1)
    assert not scoring.due_for_check(visit, None, visit + timedelta(days=27))
    assert scoring.due_for_check(visit, None, visit + timedelta(days=28))
    assert not scoring.due_for_check(visit, visit + timedelta(days=30), visit + timedelta(days=40))


def test_attendance_change_text():
    assert scoring.attendance_change(44, 61)["text"] == "44% to 61% (up 17 points)"


def test_week_money():
    assert scoring.week_money(10, 250, 25000) == {"spent": 2500, "left": 22500, "budget": 25000}
