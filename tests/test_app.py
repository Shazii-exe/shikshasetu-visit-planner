"""Walk through the demo flow with Flask's test client, on a throwaway database."""

import os
import tempfile

import pytest

os.environ["SHIKSHASETU_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

import app as webapp  # noqa: E402
import db  # noqa: E402

EM_DASH = chr(0x2014)
PAGES = ["/", "/schools", "/ranking", "/ranking?school=10", "/approvals", "/log", "/review", "/settings", "/how"]


@pytest.fixture
def client():
    db.reset()
    webapp.app.config["TESTING"] = True
    with webapp.app.test_client() as c:
        yield c


def as_role(client, role):
    client.post("/role", data={"role": role})


def test_every_coordinator_page_loads(client):
    for page in PAGES:
        r = client.get(page)
        assert r.status_code == 200, page
        assert "Demo data, synthetic" in r.get_data(as_text=True)


def test_no_em_dashes_in_pages(client):
    for page in PAGES:
        assert EM_DASH not in client.get(page).get_data(as_text=True), page


def test_field_worker_cannot_open_ranking(client):
    as_role(client, "field")
    assert client.get("/ranking").status_code == 302
    assert client.get("/todo").status_code == 200


def test_cannot_approve_rethink_child(client):
    client.post("/approve", data={"student_id": "ST009", "decision": "approved"})
    assert "ST009" not in db.get_approvals()


def test_full_flow_approve_visit_cooldown_and_check(client):
    client.post("/approve", data={"student_id": "ST012", "decision": "approved"})
    assert db.get_approvals()["ST012"]["status"] == "approved"

    as_role(client, "field")
    assert "ST012" in client.get("/todo").get_data(as_text=True)
    today = db.today().isoformat()
    r = client.post("/log-visit", data={
        "student_id": "ST012", "found_home": "yes", "reason": "work",
        "action_taken": "Talked with parent or guardian", "follow_up": "yes",
        "note": "", "visit_date": today})
    assert r.status_code == 302
    assert len(db.get_visits()) == 1
    assert "ST012" not in db.get_approvals()

    as_role(client, "coordinator")
    st = webapp.current_state()
    row = next(r for r in st["rows"] if r["id"] == "ST012")
    assert row["student"]["past_visits"] == 1
    assert row["action"]["code"] == "cooldown"
    assert st["money"]["spent"] == 250

    csv_text = client.get("/log.csv").get_data(as_text=True)
    assert "ST012" in csv_text and "Work or earning" in csv_text

    client.post("/simulate")
    assert "New attendance for ST012" in client.get("/review").get_data(as_text=True)
    client.post("/check", data={"student_id": "ST012", "new_attendance": "61"})
    assert "44% to 61% (up 17 points)" in client.get("/review").get_data(as_text=True)


def test_live_ranking_endpoint_rebalances(client):
    d = client.get("/api/ranking?attendance=70&score=25&distance=15&never=10&changed=attendance").get_json()
    assert d["weights"]["attendance"] == 70
    assert sum(d["weights"].values()) == 100
    assert len(d["rows"]) == 12


def test_compare_endpoint(client):
    d = client.get("/api/compare?a=ST012&b=ST007").get_json()
    assert d["gap"] == "3.00"


def test_next_only_redirects_within_the_site(client):
    for bad in ["https://example.com", "//example.com", "/\\example.com"]:
        r = client.post("/approve", data={"student_id": "ST012", "decision": "undo", "next": bad})
        assert r.headers["Location"].endswith("/approvals"), bad
    r = client.post("/approve", data={"student_id": "ST012", "decision": "undo", "next": "/ranking?school=10"})
    assert r.headers["Location"].endswith("/ranking?school=10")


def test_school_page_differs_by_role(client):
    client.post("/approve", data={"student_id": "ST012", "decision": "approved"})
    coord = client.get("/schools/10").get_data(as_text=True)
    assert "Coordinator view" in coord and "Children in this school" in coord and "ST012" in coord
    as_role(client, "field")
    assert client.get("/schools").status_code == 200
    field = client.get("/schools/10").get_data(as_text=True)
    assert "Field worker view" in field and "Log this visit" in field and "ST012" in field
    assert "Children in this school" not in field
    assert "Budget" not in client.get("/schools").get_data(as_text=True)


def test_unknown_school_is_404(client):
    assert client.get("/schools/99").status_code == 404


def test_every_page_has_chibis_and_sidebar(client):
    for page in PAGES + ["/schools/5"]:
        html = client.get(page).get_data(as_text=True)
        assert 'class="side"' in html and "chibi" in html, page


def test_approval_survives_role_switch_and_app_restart(client):
    client.post("/approve", data={"student_id": "ST012", "decision": "approved"})
    as_role(client, "field")
    assert "ST012" in client.get("/todo").get_data(as_text=True)
    # Vercel can start a fresh copy of the app: forget everything held in memory.
    db._ready = False
    assert "ST012" in client.get("/todo").get_data(as_text=True)
    as_role(client, "coordinator")
    assert "Approved on" in client.get("/approvals").get_data(as_text=True)


def test_each_visitor_has_a_private_demo(client):
    client.post("/approve", data={"student_id": "ST012", "decision": "approved"})
    with webapp.app.test_client() as other:
        other.post("/role", data={"role": "field"})
        assert "ST012" not in other.get("/todo").get_data(as_text=True)
        assert "No approved visits yet" in other.get("/todo").get_data(as_text=True)
    as_role(client, "field")
    assert "ST012" in client.get("/todo").get_data(as_text=True)
    client.post("/reset")
    assert "No approved visits yet" in client.get("/todo").get_data(as_text=True)
