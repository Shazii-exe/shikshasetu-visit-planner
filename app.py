"""ShikshaSetu Visit Planner: Flask routes.

Routes only collect data, call scoring.py, and hand the results to templates.
No scoring maths happens here.
"""

import csv
import io
import os
import uuid
from datetime import date, timedelta
from decimal import Decimal
from functools import wraps

from flask import (Flask, Response, abort, flash, jsonify, redirect, render_template, request,
                   session, url_for)

import chibi
import data
import db
import scoring

app = Flask(__name__)
app.secret_key = os.environ.get("SHIKSHASETU_SECRET", "demo-only-not-secret")

ROLES = {"coordinator": "Coordinator", "field": "Field worker"}
REASONS = dict(data.REASON_CODES)
SCHOOLS_BY_ID = {s["id"]: s for s in data.SCHOOLS}


# Helpers --------------------------------------------------------------------

def role():
    return session.get("role", "coordinator")


def needs(wanted):
    """Only let one role open a page; send the other role somewhere useful."""
    def wrap(view):
        @wraps(view)
        def inner(*args, **kwargs):
            if role() != wanted:
                flash(f"That page is for the {ROLES[wanted].lower()}. "
                      f"You are viewing as {ROLES[role()].lower()}.")
                return redirect(url_for("home"))
            return view(*args, **kwargs)
        return inner
    return wrap


def back_to(fallback):
    """Where to go after a form: the form's `next` page, but only if it is a page on this site."""
    target = request.form.get("next", "")
    if target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return redirect(target)
    return redirect(fallback)


def week_start(day):
    return day - timedelta(days=day.weekday())


def parse_date(text):
    return date.fromisoformat(text) if text else None


def current_state():
    """Everything a page needs: today's demo date, settings, and the children as they are now.

    A child's visit count = visits in data.py + visits logged in the app.
    A child's attendance = the latest 4-week check, if there is one.
    """
    today = db.today()
    settings = db.get_settings()
    visits = db.get_visits()
    checks = db.get_checks()
    approvals = db.get_approvals()

    logged = {}
    last_visit = {}
    for v in visits:
        logged[v["student_id"]] = logged.get(v["student_id"], 0) + 1
        d = parse_date(v["visit_date"])
        if v["student_id"] not in last_visit or d > last_visit[v["student_id"]]:
            last_visit[v["student_id"]] = d
    latest_check = {}
    for c in sorted(checks, key=lambda c: (c["check_date"], c["id"])):
        latest_check[c["student_id"]] = c

    students = []
    for s in data.STUDENTS:
        now = dict(s)
        now["base_attendance"] = s["attendance"]
        now["past_visits"] = s["past_visits"] + logged.get(s["id"], 0)
        if s["id"] in latest_check:
            now["attendance"] = latest_check[s["id"]]["after_attendance"]
        students.append(now)

    quotas = scoring.school_quotas(data.SCHOOLS, data.WEEKLY_VISITS)
    rows = scoring.rank_students(students, settings["weights"], settings["distance_cap"],
                                 settings["cutoffs"], quotas, last_visit, today)
    for r in rows:
        r["approval"] = approvals.get(r["id"])
        r["last_visit"] = last_visit.get(r["id"])

    this_week = [v for v in visits if parse_date(v["visit_date"]) >= week_start(today)
                 and parse_date(v["visit_date"]) <= today]
    return {
        "today": today, "settings": settings, "visits": visits, "checks": checks,
        "approvals": approvals, "students": students, "rows": rows, "quotas": quotas,
        "last_visit": last_visit, "latest_check": latest_check, "this_week": this_week,
        "money": scoring.week_money(len(this_week), data.COST_PER_VISIT, data.WEEKLY_BUDGET),
    }


def row_json(r):
    """A ranked row in a form the browser can read (numbers as plain strings/floats)."""
    return {
        "rank": r["rank"], "id": r["id"], "school": r["school"],
        "score": str(r["score"]), "group": r["group"], "action": r["action"]["label"],
        "parts": {k: float(v) for k, v in r["parts"].items()},
        "parts_shown": {k: str(v) for k, v in r["parts_shown"].items()},
    }


@app.before_request
def pick_this_visitors_demo():
    """Give each visitor a private demo (kept in their cookie) and make sure the tables exist."""
    if "demo" not in session:
        session["demo"] = uuid.uuid4().hex
    db.use_demo(session["demo"])
    db.ensure()


app.jinja_env.globals.update(chibi=chibi.chibi, icon=chibi.icon, kid_for=chibi.kid_for)


@app.context_processor
def inject():
    return {"role": role(), "roles": ROLES, "demo_today": db.today(), "reasons": REASONS,
            "factor_labels": scoring.FACTOR_LABELS}


@app.template_filter("rupees")
def rupees(n):
    return "Rs " + f"{int(n):,}"


@app.template_filter("nice_date")
def nice_date(d):
    if isinstance(d, str):
        d = parse_date(d)
    return d.strftime("%d %b %Y") if d else ""


# Role and demo controls -----------------------------------------------------

@app.route("/")
def home():
    st = current_state()
    stability = scoring.stability_test(st["students"], scoring.WEIGHT_SETS, st["settings"]["distance_cap"])
    counts = {}
    for r in st["rows"]:
        counts[r["action"]["code"]] = counts.get(r["action"]["code"], 0) + 1
    approved = sum(1 for r in st["rows"] if r["approval"] and r["approval"]["status"] == "approved")
    return render_template("home.html", st=st, top=st["rows"][:4], counts=counts, approved=approved,
                           stability=stability, enrolled=sum(s["enrolled"] for s in data.SCHOOLS),
                           busiest=max(st["quotas"].items(), key=lambda kv: kv[1]))


@app.post("/role")
def switch_role():
    wanted = request.form.get("role")
    if wanted in ROLES:
        session["role"] = wanted
        flash(f"Now viewing as {ROLES[wanted].lower()}.")
    return redirect(url_for("home"))


@app.post("/reset")
def reset_demo():
    db.reset()
    flash("Demo reset. All approvals, visits and checks are cleared and weights are back to baseline.")
    return redirect(url_for("home"))


# 1. Share visits ------------------------------------------------------------

@app.route("/schools")
def schools():
    st = current_state()
    split = scoring.split_visits(data.SCHOOLS, data.WEEKLY_VISITS)
    done = {}
    for v in st["this_week"]:
        done[v["school"]] = done.get(v["school"], 0) + 1
    in_sample = {}
    for s in data.STUDENTS:
        in_sample.setdefault(s["school"], []).append(s["id"])
    cards = []
    for r in split["rows"]:
        here = [x for x in st["rows"] if x["school"] == r["id"]]
        cards.append(dict(r, done=done.get(r["id"], 0), sample=in_sample.get(r["id"], []),
                          missed_pct=100 - r["attendance"],
                          high=sum(1 for x in here if x["group"] == "High"),
                          waiting=sum(1 for x in here if x["action"]["code"] == "visit" and not x["approval"]),
                          approved=sum(1 for x in here if x["approval"] and x["approval"]["status"] == "approved")))
    return render_template("schools.html", st=st, split=split, cards=cards,
                           enrolled=sum(s["enrolled"] for s in data.SCHOOLS))


@app.route("/schools/<int:sid>")
def school_detail(sid):
    """One school, seen by the coordinator (decide) or the field worker (go and visit)."""
    if sid not in SCHOOLS_BY_ID:
        abort(404)
    st = current_state()
    split = {r["id"]: r for r in scoring.split_visits(data.SCHOOLS, data.WEEKLY_VISITS)["rows"]}[sid]
    rows = [r for r in st["rows"] if r["school"] == sid]
    approved = sorted((r for r in rows if r["approval"] and r["approval"]["status"] == "approved"),
                      key=lambda r: r["student"]["distance_km"])
    visits = [v for v in st["visits"] if v["school"] == sid]
    done = sum(1 for v in st["this_week"] if v["school"] == sid)
    ids = sorted(SCHOOLS_BY_ID)
    pos = ids.index(sid)
    return render_template("school.html", st=st, school=SCHOOLS_BY_ID[sid], split=split, rows=rows,
                           approved=approved, visits=visits, done=done,
                           prev_id=ids[pos - 1] if pos else None,
                           next_id=ids[pos + 1] if pos + 1 < len(ids) else None)


# 2. Rank children -----------------------------------------------------------

@app.route("/ranking")
@needs("coordinator")
def ranking():
    st = current_state()
    school = request.args.get("school", type=int)
    rows = [r for r in st["rows"] if school is None or r["school"] == school]
    cut = scoring.cut_line(rows, st["quotas"][school]) if school else None
    return render_template("ranking.html", st=st, rows=rows, school=school, cut=cut,
                           schools=data.SCHOOLS)


@app.get("/api/compare")
@needs("coordinator")
def api_compare():
    st = current_state()
    by_id = {r["id"]: r for r in st["rows"]}
    a, b = request.args.get("a"), request.args.get("b")
    if a not in by_id or b not in by_id or a == b:
        return jsonify({"error": "Pick two different children."}), 400
    result = scoring.compare(by_id[a], by_id[b])
    return jsonify({
        "a": a, "b": b, "summary": result["summary"], "gap": str(result["gap"]),
        "score_a": str(by_id[a]["score"]), "score_b": str(by_id[b]["score"]),
        "factors": [{k: (str(v) if isinstance(v, Decimal) else v) for k, v in f.items()}
                    for f in result["factors"]],
    })


# 3. Decide and visit --------------------------------------------------------

@app.post("/approve")
@needs("coordinator")
def approve():
    st = current_state()
    sid = request.form.get("student_id")
    decision = request.form.get("decision")
    row = next((r for r in st["rows"] if r["id"] == sid), None)
    if row is None or decision not in ("approved", "rejected", "undo"):
        abort(400)
    if decision != "undo" and row["action"]["code"] != "visit":
        flash(f"{sid} is not in the visit queue ({row['action']['label']}), so there is nothing to approve.")
    else:
        db.set_approval(sid, None if decision == "undo" else decision, st["today"])
        word = {"approved": "approved. It is now on the field worker's list",
                "rejected": "rejected", "undo": "set back to waiting"}[decision]
        flash(f"Visit for {sid} {word}.")
    return back_to(url_for("approvals"))


@app.route("/approvals")
@needs("coordinator")
def approvals():
    st = current_state()
    queue = [r for r in st["rows"] if r["action"]["code"] == "visit"]
    return render_template("approvals.html", st=st, queue=queue)


@app.route("/todo")
@needs("field")
def todo():
    st = current_state()
    approved = [r for r in st["rows"]
                if r["approval"] and r["approval"]["status"] == "approved"]
    return render_template("todo.html", st=st, approved=approved)


@app.route("/log-visit", methods=["GET", "POST"])
@needs("field")
def log_visit():
    st = current_state()
    approved = {r["id"]: r for r in st["rows"]
                if r["approval"] and r["approval"]["status"] == "approved"}
    errors = []
    form = request.form if request.method == "POST" else {}
    if request.method == "POST":
        sid = form.get("student_id")
        if sid not in approved:
            errors.append("Pick a child whose visit has been approved.")
        if form.get("found_home") not in ("yes", "no"):
            errors.append("Say whether the child was found at home.")
        if form.get("reason") not in REASONS:
            errors.append("Pick a reason code.")
        if form.get("action_taken") not in data.ACTIONS_TAKEN:
            errors.append("Pick the action you took.")
        if form.get("follow_up") not in ("yes", "no"):
            errors.append("Say whether a follow-up is needed.")
        try:
            visit_date = date.fromisoformat(form.get("visit_date", ""))
            if visit_date > st["today"]:
                errors.append("The visit date cannot be in the future.")
        except ValueError:
            errors.append("Enter the visit date.")
        if not errors:
            child = approved[sid]
            db.add_visit(sid, child["school"], visit_date, form["found_home"] == "yes", form["reason"],
                         form["action_taken"], form["follow_up"] == "yes", form.get("note", "").strip()[:500])
            until = scoring.cooldown_until(visit_date)
            flash(f"Visit for {sid} saved. Visit count is now {child['student']['past_visits'] + 1}. "
                  f"Not queued again until {nice_date(until)}. Cost added: Rs {data.COST_PER_VISIT}.")
            return redirect(url_for("todo"))
    return render_template("log_visit.html", st=st, approved=list(approved.values()), errors=errors,
                           form=form, preselect=request.args.get("child"), actions=data.ACTIONS_TAKEN)


# 4. Review ------------------------------------------------------------------

def filtered_visits():
    school = request.args.get("school", type=int)
    reason = request.args.get("reason") or None
    if reason not in REASONS:
        reason = None
    return db.get_visits(school, reason), school, reason


@app.route("/log")
@needs("coordinator")
def visit_log():
    st = current_state()
    visits, school, reason = filtered_visits()
    return render_template("log.html", st=st, visits=visits, school=school, reason=reason,
                           schools=data.SCHOOLS)


@app.route("/log.csv")
@needs("coordinator")
def visit_log_csv():
    visits, _, _ = filtered_visits()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date", "child", "school", "found_at_home", "reason", "action_taken", "follow_up_needed", "note"])
    for v in visits:
        w.writerow([v["visit_date"], v["student_id"], v["school"], "yes" if v["found_home"] else "no",
                    REASONS[v["reason"]], v["action_taken"], "yes" if v["follow_up"] else "no", v["note"]])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=visit_log.csv"})


@app.route("/review")
@needs("coordinator")
def review():
    st = current_state()
    rethink = [r for r in st["rows"] if r["action"]["code"] == "rethink"]
    due, waiting = [], []
    for s in st["students"]:
        lv = st["last_visit"].get(s["id"])
        if lv is None:
            continue
        lc = st["latest_check"].get(s["id"])
        lc_date = parse_date(lc["check_date"]) if lc else None
        if scoring.due_for_check(lv, lc_date, st["today"]):
            due.append({"student": s, "last_visit": lv})
        elif lc_date is None or lc_date < lv:
            waiting.append({"student": s, "last_visit": lv, "due_on": lv + timedelta(days=scoring.FOLLOW_UP_DAYS)})
    results = [dict(c, change=scoring.attendance_change(c["before_attendance"], c["after_attendance"]))
               for c in st["checks"]]
    return render_template("review.html", st=st, rethink=rethink, due=due, waiting=waiting, results=results)


@app.post("/check")
@needs("coordinator")
def record_check():
    st = current_state()
    sid = request.form.get("student_id")
    child = next((s for s in st["students"] if s["id"] == sid), None)
    new_att = request.form.get("new_attendance", type=int)
    if child is None or new_att is None or not 0 <= new_att <= 100:
        flash("Enter a new attendance between 0 and 100.")
        return redirect(url_for("review"))
    db.add_check(sid, st["today"], child["attendance"], new_att)
    change = scoring.attendance_change(child["attendance"], new_att)
    flash(f"{sid}: attendance {change['text']}. The ranking now uses {new_att}%.")
    return redirect(url_for("review"))


@app.post("/simulate")
@needs("coordinator")
def simulate():
    offset = int(db.get_settings()["day_offset"]) + 28
    db.set_setting("day_offset", offset)
    flash(f"Demo clock moved 4 weeks ahead. Today is now {nice_date(db.today())}.")
    return back_to(url_for("review"))


# Settings and fairness ------------------------------------------------------

def read_weights(args):
    try:
        return {k: int(args.get(k, scoring.BASELINE_WEIGHTS[k])) for k in scoring.FACTORS}
    except ValueError:
        abort(400)


@app.route("/settings", methods=["GET", "POST"])
@needs("coordinator")
def settings():
    if request.method == "POST":
        if request.form.get("baseline"):
            db.set_setting("weights", scoring.BASELINE_WEIGHTS)
            db.set_setting("distance_cap", scoring.DEFAULT_DISTANCE_CAP)
            db.set_setting("cutoffs", scoring.DEFAULT_CUTOFFS)
            flash("Settings set back to the baseline 50 / 25 / 15 / 10.")
            return redirect(url_for("settings"))
        weights = read_weights(request.form)
        cap = request.form.get("distance_cap", type=int)
        high = request.form.get("high", type=int)
        medium = request.form.get("medium", type=int)
        try:
            scoring.check_weights(weights)
            if cap is None or cap < 1:
                raise ValueError("Distance cap must be 1 km or more.")
            if high is None or medium is None or not 0 < medium < high <= 100:
                raise ValueError("Cutoffs need 0 < Medium < High <= 100.")
        except ValueError as e:
            flash(f"Not saved: {e}")
            return redirect(url_for("settings"))
        db.set_setting("weights", weights)
        db.set_setting("distance_cap", cap)
        db.set_setting("cutoffs", {"high": high, "medium": medium})
        flash("Settings saved. The ranking page now uses them.")
        return redirect(url_for("settings"))

    st = current_state()
    s = st["settings"]
    stability = scoring.stability_test(st["students"], scoring.WEIGHT_SETS, s["distance_cap"])
    fairness = scoring.fairness_check(st["students"], s["weights"], s["distance_cap"], s["cutoffs"])
    return render_template("settings.html", st=st, s=s, stability=stability, fairness=fairness,
                           factors=scoring.FACTORS)


@app.get("/api/ranking")
@needs("coordinator")
def api_ranking():
    """Live ranking for the sliders. Moving one slider rebalances the others in scoring.py."""
    st = current_state()
    weights = read_weights(request.args)
    changed = request.args.get("changed")
    if changed in scoring.FACTORS:
        weights = scoring.rebalance_weights(weights, changed, weights[changed])
    cap = request.args.get("distance_cap", type=int) or st["settings"]["distance_cap"]
    cutoffs = {"high": request.args.get("high", type=int) or st["settings"]["cutoffs"]["high"],
               "medium": request.args.get("medium", type=int) or st["settings"]["cutoffs"]["medium"]}
    try:
        rows = scoring.rank_students(st["students"], weights, max(cap, 1), cutoffs,
                                     st["quotas"], st["last_visit"], st["today"])
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    saved_rank = {r["id"]: r["rank"] for r in st["rows"]}
    return jsonify({
        "weights": weights,
        "rows": [dict(row_json(r), saved_rank=saved_rank[r["id"]]) for r in rows],
    })


@app.route("/how")
def how():
    return render_template("how.html", st=current_state(), quotas=scoring.school_quotas(data.SCHOOLS))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
