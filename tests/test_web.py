"""The web app's server, called over HTTP."""

import pytest
from starlette.testclient import TestClient

from bonterra import web

HOME = "http://bridge.test"
REQUEST = {
    "participant_id": "part-harbor-1",
    "fund_id": "fund-harbor-rent",
    "purpose": "May rent",
    "amount_cents": 30_000,
}


@pytest.fixture
def browser(desk, monkeypatch):
    """browser(staff_id) is a new browser, signed in if a staff_id is given."""
    monkeypatch.setattr(web, "DB_PATH", desk.path)
    web.failures.clear()

    def browser(staff_id=None):
        client = TestClient(web.app, base_url=HOME, headers={"Origin": HOME})
        if staff_id:
            assert sign_in(client, staff_id).status_code == 200
        return client

    return browser


def sign_in(client, staff_id, password="community-demo"):
    return client.post("/api/sign-in", json={"staff_id": staff_id, "password": password})


def use(client, tool, **arguments):
    return client.post(f"/api/tools/{tool}", json=arguments)


def test_ac28_the_300_dollar_story_in_the_browser(desk, browser):
    created = use(browser("harbor-caseworker"), "create_assistance_request", **REQUEST).json()
    manager, finance = browser("harbor-manager"), browser("harbor-finance")
    assert use(manager, "approve_assistance_request", request_id=created["id"]).json()["status"] == "Approved"
    assert desk.balance() == (30_000, 0, 970_000)
    assert use(finance, "record_payment", request_id=created["id"]).json()["status"] == "Paid"
    assert desk.balance() == (0, 30_000, 970_000)


def test_ac28_refusals_keep_their_code_and_change_nothing(desk, browser):
    request_id = desk.request()
    big = desk.request(cents=50_001, fund="fund-harbor-transit")
    before = desk.rows()
    for staff_id, tool, arguments, status, code in [
        ("harbor-caseworker", "approve_assistance_request", {"request_id": request_id}, 403, "FORBIDDEN"),
        ("river-manager", "approve_assistance_request", {"request_id": request_id}, 404, "NOT_FOUND"),
        ("harbor-manager", "approve_assistance_request", {"request_id": big}, 409, "INSUFFICIENT_FUNDS"),
        ("harbor-finance", "record_payment", {"request_id": request_id}, 409, "INVALID_STATE"),
        (
            "harbor-caseworker",
            "create_assistance_request",
            {**REQUEST, "amount_cents": "300"},
            422,
            "INVALID_INPUT",
        ),
        ("harbor-manager", "delete_everything", {}, 422, "INVALID_INPUT"),
    ]:
        answer = use(browser(staff_id), tool, **arguments)
        assert (answer.status_code, answer.json()["code"]) == (status, code)
    assert desk.rows() == before


def test_ac25_wrong_password_and_unknown_id_look_the_same(browser):
    wrong, unknown = sign_in(browser(), "harbor-manager", "guess"), sign_in(browser(), "nobody", "guess")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() and not wrong.cookies


def test_ac25_five_failures_pause_that_id_only(browser):
    for _ in range(5):
        sign_in(browser(), "harbor-manager", "guess")
    assert "Wait a minute" in sign_in(browser(), "harbor-manager").json()["message"]
    assert sign_in(browser(), "harbor-finance").status_code == 200
    web.failures["harbor-manager"] = [at - web.LOCKOUT_SECONDS for at in web.failures["harbor-manager"]]
    assert sign_in(browser(), "harbor-manager").status_code == 200


def test_ac26_no_session_a_signed_out_one_or_an_expired_one_is_refused(desk, browser):
    request_id, client = desk.request(), browser("harbor-manager")
    stolen = client.cookies[web.COOKIE]
    client.post("/api/sign-out", json={})
    reused = browser()
    reused.cookies.set(web.COOKIE, stolen)
    assert reused.get("/api/me").status_code == 401  # sign-out ended the session, not only the cookie
    expired = browser("harbor-manager")
    desk.manager.db.execute("UPDATE sessions SET expires_at = 1")
    for visitor in (browser(), client, reused, expired):
        assert visitor.get("/api/me").status_code == 401
        assert use(visitor, "approve_assistance_request", request_id=request_id).status_code == 401
    assert desk.rows()[0]["status"] == "Pending"


@pytest.mark.parametrize("origin", ["http://evil.test", "null", ""])
def test_ac27_other_web_sites_cannot_act_for_a_signed_in_person(desk, browser, origin):
    request_id, client = desk.request(), browser("harbor-manager")
    answer = client.post(
        "/api/tools/approve_assistance_request", json={"request_id": request_id}, headers={"Origin": origin}
    )
    assert answer.status_code == 403
    assert desk.rows()[0]["status"] == "Pending"


@pytest.mark.parametrize("body", [b"not json", b"[1]", b"\xff", b'{"x": "' + b"x" * 70_000 + b'"}'])
def test_malformed_or_huge_messages_are_refused(browser, body):
    for path in ("/api/sign-in", "/api/tools/list_funds"):
        assert browser("harbor-manager").post(path, content=body).status_code == 422


def test_secrets_stay_secret(desk, browser):
    client = browser()
    cookie = sign_in(client, "harbor-manager").headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert client.cookies[web.COOKIE] not in str(desk.manager.db.execute("SELECT * FROM sessions").fetchall())
    person = client.get("/api/me").json()
    assert person["colleagues"].keys() == {"harbor-caseworker", "harbor-manager", "harbor-finance"}
    assert "password" not in str(person)


def test_the_page_loads_and_runs_only_its_own_scripts(browser):
    page = browser().get("/")
    assert "<title>Community Bridge</title>" in page.text
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert "<script>" not in page.text and " style=" not in page.text
