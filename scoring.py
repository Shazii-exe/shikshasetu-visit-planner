"""All the scoring logic for ShikshaSetu Visit Planner.

This module is pure: no Flask, no database, no clock. Every function takes
plain values in and gives plain values back, so it is easy to test.
Money and points use Decimal so that 52.25 really is 52.25 (floats would
store it as 52.2499999... and round it the wrong way).
"""

from datetime import timedelta
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP

FACTORS = ["attendance", "score", "distance", "never"]
FACTOR_LABELS = {
    "attendance": "Attendance",
    "score": "Test score",
    "distance": "Distance",
    "never": "Never visited",
}
BASELINE_WEIGHTS = {"attendance": 50, "score": 25, "distance": 15, "never": 10}
DEFAULT_DISTANCE_CAP = 10
DEFAULT_CUTOFFS = {"high": 50, "medium": 35}
COOLDOWN_DAYS = 28
FOLLOW_UP_DAYS = 28

WEIGHT_SETS = [
    ("Baseline", {"attendance": 50, "score": 25, "distance": 15, "never": 10}),
    ("Attendance-heavy", {"attendance": 60, "score": 20, "distance": 10, "never": 10}),
    ("Score-heavy", {"attendance": 40, "score": 35, "distance": 15, "never": 10}),
    ("No distance", {"attendance": 55, "score": 30, "distance": 0, "never": 15}),
    ("Equal", {"attendance": 25, "score": 25, "distance": 25, "never": 25}),
]

ACTION_LABELS = {
    "rethink": "Rethink review",
    "learning": "Learning support",
    "monitor": "Monitor",
    "cooldown": "Cooldown",
    "visit": "Visit queue",
}

ONE_DECIMAL = Decimal("0.1")


def D(value):
    """Turn a number into an exact Decimal (via str, so 0.1 stays 0.1)."""
    return value if isinstance(value, Decimal) else Decimal(str(value))


def round_half_up(value, places=ONE_DECIMAL):
    """Round like at school: 52.25 becomes 52.3, not 52.2."""
    return D(value).quantize(places, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Step 1: share the weekly visits across schools
# ---------------------------------------------------------------------------

def days_missed(enrolled, attendance):
    """How many child-days a school loses in a day: enrolled x (100 - attendance) / 100."""
    return D(enrolled) * (100 - D(attendance)) / 100


def largest_remainder(values, total):
    """Share `total` whole units in proportion to `values`, summing exactly to `total`.

    Everyone first gets the whole part of their fair share. The units left
    over go one each to the biggest leftover fractions. Ties go to the
    earlier item in the list.
    """
    values = [D(v) for v in values]
    whole = sum(values)
    if whole == 0:
        raise ValueError("Cannot share when every value is zero")
    raw = [D(total) * v / whole for v in values]
    floors = [int(r.to_integral_value(rounding=ROUND_FLOOR)) for r in raw]
    left = int(total) - sum(floors)
    order = sorted(range(len(raw)), key=lambda i: (-(raw[i] - floors[i]), i))
    extra = set(order[:left])
    return [floors[i] + (1 if i in extra else 0) for i in range(len(raw))], raw, extra


def split_visits(schools, total=100):
    """Step 1 table: for each school, days missed, raw share, and final quota."""
    missed = [days_missed(s["enrolled"], s["attendance"]) for s in schools]
    quotas, raw, extra = largest_remainder(missed, total)
    rows = []
    for i, s in enumerate(schools):
        floor = int(raw[i].to_integral_value(rounding=ROUND_FLOOR))
        rows.append({
            "id": s["id"],
            "enrolled": s["enrolled"],
            "attendance": s["attendance"],
            "days_missed": round_half_up(missed[i]),
            "raw": raw[i].quantize(Decimal("0.001"), rounding=ROUND_HALF_UP),
            "floor": floor,
            "remainder": (raw[i] - floor).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP),
            "got_extra": i in extra,
            "quota": quotas[i],
        })
    return {"rows": rows, "total_days_missed": round_half_up(sum(missed)), "total": total}


def school_quotas(schools, total=100):
    """Just the answer of step 1: {school id: number of visits}."""
    return {r["id"]: r["quota"] for r in split_visits(schools, total)["rows"]}


# ---------------------------------------------------------------------------
# Step 2: risk score per child
# ---------------------------------------------------------------------------

def check_weights(weights):
    """Weights must cover the four factors, be 0 or more, and add up to 100."""
    if set(weights) != set(FACTORS):
        raise ValueError("Weights need exactly: " + ", ".join(FACTORS))
    if any(D(w) < 0 for w in weights.values()):
        raise ValueError("Weights cannot be negative")
    # A tiny tolerance lets scaled weights like 100/85 through.
    if abs(sum(D(w) for w in weights.values()) - 100) > Decimal("0.000001"):
        raise ValueError("Weights must add up to 100")
    return {k: D(weights[k]) for k in FACTORS}


def score_parts(student, weights=None, distance_cap=DEFAULT_DISTANCE_CAP):
    """Points from each of the four factors (exact Decimals, before rounding)."""
    w = check_weights(weights or BASELINE_WEIGHTS)
    cap = D(distance_cap)
    if cap <= 0:
        raise ValueError("Distance cap must be more than 0")
    distance_share = min(D(student["distance_km"]) / cap, Decimal(1))
    return {
        "attendance": w["attendance"] * (100 - D(student["attendance"])) / 100,
        "score": w["score"] * (100 - D(student["prev_score"])) / 100,
        "distance": w["distance"] * distance_share,
        "never": w["never"] if student["past_visits"] == 0 else Decimal(0),
    }


def risk_score(student, weights=None, distance_cap=DEFAULT_DISTANCE_CAP):
    """Exact total risk score from 0 to 100 (not rounded)."""
    return sum(score_parts(student, weights, distance_cap).values())


def display_score(student, weights=None, distance_cap=DEFAULT_DISTANCE_CAP):
    """Risk score rounded half up to one decimal, the way the app shows it."""
    return round_half_up(risk_score(student, weights, distance_cap))


def risk_group(score, cutoffs=None):
    """High, Medium or Low, decided on the rounded score the user sees."""
    c = cutoffs or DEFAULT_CUTOFFS
    shown = round_half_up(score)
    if shown >= D(c["high"]):
        return "High"
    if shown >= D(c["medium"]):
        return "Medium"
    return "Low"


def reason_line(student, parts):
    """One plain-English line naming the two factors that add the most points."""
    phrases = {
        "attendance": f"misses {100 - student['attendance']}% of school days",
        "score": f"scored {student['prev_score']} on the last test",
        "distance": f"lives {student['distance_km']} km from school",
        "never": "has never had a home visit",
    }
    top = [k for k, v in sorted(parts.items(), key=lambda kv: (-kv[1], FACTORS.index(kv[0]))) if v > 0][:2]
    if not top:
        return "No factor adds points for this child."
    if len(top) == 1:
        return f"Mainly because this child {phrases[top[0]]}."
    return f"Mainly because this child {phrases[top[0]]} and {phrases[top[1]]}."


def worked_sum(student, weights=None, distance_cap=DEFAULT_DISTANCE_CAP):
    """The full calculation as lines of text, for the "Show the sum" button."""
    w = check_weights(weights or BASELINE_WEIGHTS)
    parts = score_parts(student, weights, distance_cap)
    cap = D(distance_cap)
    two = Decimal("0.01")
    dist_share = min(D(student["distance_km"]) / cap, Decimal(1))
    lines = [
        ("Attendance",
         f"{w['attendance']} x (100 - {student['attendance']}) / 100",
         parts["attendance"].quantize(two)),
        ("Test score",
         f"{w['score']} x (100 - {student['prev_score']}) / 100",
         parts["score"].quantize(two)),
        ("Distance",
         f"{w['distance']} x min({student['distance_km']} / {cap.normalize()}, 1) = "
         f"{w['distance']} x {dist_share.quantize(two)}",
         parts["distance"].quantize(two)),
        ("Never visited",
         f"{w['never']} x ({'yes, 1' if student['past_visits'] == 0 else 'no, 0'})",
         parts["never"].quantize(two)),
    ]
    exact = sum(parts.values())
    return {
        "lines": [{"label": a, "sum": b, "points": c} for a, b, c in lines],
        "exact": exact.quantize(two),
        "shown": round_half_up(exact),
    }


# ---------------------------------------------------------------------------
# Step 3: action rules
# ---------------------------------------------------------------------------

def cooldown_until(last_visit_date):
    """The first day a child can be queued again after a visit."""
    if last_visit_date is None:
        return None
    return last_visit_date + timedelta(days=COOLDOWN_DAYS)


def in_cooldown(last_visit_date, today):
    """True if the child was visited in the last 28 days."""
    until = cooldown_until(last_visit_date)
    return until is not None and today < until


def decide_action(student, group, last_visit_date=None, today=None):
    """Pick what should happen next for one child. Rules are checked in order."""
    if student["past_visits"] >= 2 and student["attendance"] < 50:
        return {"code": "rethink", "label": ACTION_LABELS["rethink"],
                "why": f"{student['past_visits']} visits already and attendance still under 50%. "
                       "No third visit. A person should review why visits are not working."}
    if student["attendance"] >= 75 and student["prev_score"] < 50:
        return {"code": "learning", "label": ACTION_LABELS["learning"],
                "why": "Comes to school but struggles with learning. Needs help in class, not a home visit."}
    if group == "Low":
        return {"code": "monitor", "label": ACTION_LABELS["monitor"],
                "why": "Low risk right now. Keep watching attendance."}
    if today is not None and in_cooldown(last_visit_date, today):
        return {"code": "cooldown", "label": ACTION_LABELS["cooldown"],
                "why": f"Visited recently. Can be queued again from {cooldown_until(last_visit_date).isoformat()}."}
    return {"code": "visit", "label": ACTION_LABELS["visit"],
            "why": "Suggest a home visit. A coordinator must approve it first."}


# ---------------------------------------------------------------------------
# Putting it together: the ranking
# ---------------------------------------------------------------------------

def rank_students(students, weights=None, distance_cap=DEFAULT_DISTANCE_CAP, cutoffs=None,
                  quotas=None, last_visits=None, today=None):
    """Score, group and rank every child, highest risk first.

    Ties are broken by child id so the order never jumps around.
    If quotas are given, each "Visit queue" child is marked as inside or
    outside its school's quota (counting down the ranking within that school).
    """
    weights = weights or BASELINE_WEIGHTS
    last_visits = last_visits or {}
    rows = []
    for s in students:
        parts = score_parts(s, weights, distance_cap)
        exact = sum(parts.values())
        group = risk_group(exact, cutoffs)
        rows.append({
            "student": s,
            "id": s["id"],
            "school": s["school"],
            "parts": parts,
            "parts_shown": {k: round_half_up(v) for k, v in parts.items()},
            "exact": exact,
            "score": round_half_up(exact),
            "group": group,
            "reason": reason_line(s, parts),
            "action": decide_action(s, group, last_visits.get(s["id"]), today),
            "sum": worked_sum(s, weights, distance_cap),
        })
    rows.sort(key=lambda r: (-r["exact"], r["id"]))
    used = {}
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
        r["queue_position"] = None
        r["inside_quota"] = None
        if quotas is not None and r["action"]["code"] == "visit":
            used[r["school"]] = used.get(r["school"], 0) + 1
            r["queue_position"] = used[r["school"]]
            r["inside_quota"] = used[r["school"]] <= quotas.get(r["school"], 0)
    return rows


def cut_line(rows, quota):
    """Where the quota runs out in a list of ranked rows (one school).

    Returns the rank after which the line falls, or None if every queued
    child fits inside the quota, plus counts for an honest note.
    """
    queued = [r for r in rows if r["action"]["code"] == "visit"]
    if len(queued) > quota:
        return {"after_rank": queued[quota - 1]["rank"] if quota > 0 else 0,
                "queued": len(queued), "quota": quota, "reached": True}
    return {"after_rank": None, "queued": len(queued), "quota": quota, "reached": False}


def compare(row_a, row_b):
    """Put two ranked children side by side and say where the gap comes from."""
    factors = []
    for k in FACTORS:
        a, b = row_a["parts"][k], row_b["parts"][k]
        factors.append({"key": k, "label": FACTOR_LABELS[k], "a": round_half_up(a, Decimal("0.01")),
                        "b": round_half_up(b, Decimal("0.01")), "diff": round_half_up(a - b, Decimal("0.01"))})
    gap = row_a["exact"] - row_b["exact"]
    biggest = max(factors, key=lambda f: (abs(f["diff"]), -FACTORS.index(f["key"])))
    if gap == 0:
        summary = f"{row_a['id']} and {row_b['id']} have the same score."
    else:
        hi, lo = (row_a, row_b) if gap > 0 else (row_b, row_a)
        summary = (f"{hi['id']} is {round_half_up(abs(gap), Decimal('0.01'))} points higher than {lo['id']}. "
                   f"The biggest difference is {biggest['label'].lower()} "
                   f"({abs(biggest['diff'])} points).")
    return {"a": row_a["id"], "b": row_b["id"], "factors": factors,
            "gap": round_half_up(gap, Decimal("0.01")), "summary": summary}


def rebalance_weights(weights, changed, new_value):
    """Move one slider and nudge the other three so the total stays 100.

    The other weights keep their proportions to each other. Whole numbers only.
    """
    if changed not in FACTORS:
        raise ValueError("Unknown weight: " + str(changed))
    new_value = max(0, min(100, int(new_value)))
    others = [k for k in FACTORS if k != changed]
    left = 100 - new_value
    current = [D(weights[k]) for k in others]
    if sum(current) == 0:
        current = [Decimal(1)] * len(others)
    shares, _, _ = largest_remainder(current, left) if left > 0 else ([0] * len(others), None, None)
    result = {changed: new_value}
    result.update(dict(zip(others, shares)))
    return {k: result[k] for k in FACTORS}


# ---------------------------------------------------------------------------
# Checking the method: stability and fairness
# ---------------------------------------------------------------------------

def top_ids(students, weights, distance_cap=DEFAULT_DISTANCE_CAP, n=4):
    """Ids of the n highest-scoring children for one set of weights."""
    rows = rank_students(students, weights, distance_cap)
    return [r["id"] for r in rows[:n]]


def stability_test(students, weight_sets=None, distance_cap=DEFAULT_DISTANCE_CAP, n=4):
    """Run several weight sets and see who stays in the top n every time.

    This reports what it finds. It does not force any child to stay on top.
    """
    weight_sets = weight_sets or WEIGHT_SETS
    runs = [{"name": name, "weights": w, "top": top_ids(students, w, distance_cap, n)}
            for name, w in weight_sets]
    counts = {}
    for run in runs:
        for sid in run["top"]:
            counts[sid] = counts.get(sid, 0) + 1
    always = sorted(sid for sid, c in counts.items() if c == len(runs))
    return {
        "runs": runs,
        "counts": dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "always": always,
        "n": n,
        "total_runs": len(runs),
    }


def without_distance(weights):
    """Same weights with distance set to 0, the other three scaled back up to 100."""
    w = check_weights(weights)
    rest = w["attendance"] + w["score"] + w["never"]
    if rest == 0:
        raise ValueError("Need some weight outside distance")
    out = {k: w[k] * 100 / rest for k in ("attendance", "score", "never")}
    out["distance"] = Decimal(0)
    return {k: out[k] for k in FACTORS}


def fairness_check(students, weights=None, distance_cap=DEFAULT_DISTANCE_CAP, cutoffs=None):
    """Compare the normal ranking with one where distance counts for nothing.

    Distance gives extra points to children who live far away. This shows
    exactly who moves, and by how much, if we switch that off.
    """
    weights = weights or BASELINE_WEIGHTS
    normal = rank_students(students, weights, distance_cap, cutoffs)
    nodist = rank_students(students, without_distance(weights), distance_cap, cutoffs)
    nd = {r["id"]: r for r in nodist}
    rows = []
    for r in normal:
        other = nd[r["id"]]
        rows.append({
            "id": r["id"],
            "distance_km": r["student"]["distance_km"],
            "normal_rank": r["rank"],
            "normal_score": r["score"],
            "normal_group": r["group"],
            "nodist_rank": other["rank"],
            "nodist_score": other["score"],
            "nodist_group": other["group"],
            "moved": r["rank"] - other["rank"],  # positive = moves up without distance
        })
    moved = [x for x in rows if x["moved"] != 0]
    group_changes = [x for x in rows if x["normal_group"] != x["nodist_group"]]
    return {"rows": rows, "moved": moved, "group_changes": group_changes,
            "nodist_weights": {k: round_half_up(v) for k, v in without_distance(weights).items()}}


# ---------------------------------------------------------------------------
# Follow-up and money
# ---------------------------------------------------------------------------

def due_for_check(last_visit_date, last_check_date, today):
    """A visited child is due a 4-week check once 28 days pass, if not checked since."""
    if last_visit_date is None:
        return False
    if last_check_date is not None and last_check_date >= last_visit_date:
        return False
    return today >= last_visit_date + timedelta(days=FOLLOW_UP_DAYS)


def attendance_change(before, after):
    """Describe a change like '44% to 61% (up 17 points)'."""
    diff = int(after) - int(before)
    if diff > 0:
        word = f"up {diff} points"
    elif diff < 0:
        word = f"down {-diff} points"
    else:
        word = "no change"
    return {"before": int(before), "after": int(after), "diff": diff,
            "text": f"{int(before)}% to {int(after)}% ({word})"}


def week_money(visits_done, cost_per_visit, budget):
    """Spent and left this week, in rupees."""
    spent = int(visits_done) * int(cost_per_visit)
    return {"spent": spent, "left": int(budget) - spent, "budget": int(budget)}
