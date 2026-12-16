import pytest
from fastapi.testclient import TestClient
from app import create_app

# test data from schema.sql on a fresh database:
#   users:    quail (id 1), wren (id 2), finch (id 3)
#   messages: 1 = wren "Anyone going to tea at the Ath?"
#             2 = quail "See you there!"
#             3 = wren "Meet by the Social Stairs at three."


@pytest.fixture
def client(tmp_path):
    """A fresh app on a throwaway database for every test."""
    app = create_app(tmp_path / "test.db")
    with TestClient(app, follow_redirects=False) as c:
        yield c


def login(client, username="quail", password="acorn"):
    return client.post("/login", data={"username": username, "password": password})



def feed(client):
    return client.get("/").text


# ---------- core ----------

def test_login_success_sets_cookie(client):
    r = login(client)
    assert r.status_code == 303
    assert "user_id" in client.cookies


def test_login_wrong_password_rejected(client):
    r = login(client, "quail", "wrong")
    assert r.status_code == 200
    assert "user_id" not in client.cookies


def test_sql_injection_rejected(client):
    r = client.post("/login", data={"username": "quail'--", "password": "x"})
    assert "user_id" not in client.cookies
    r = client.post("/login", data={"username": "x", "password": "' OR '1'='1"})
    assert "user_id" not in client.cookies


def test_signup_then_login(client):
    r = client.post("/create_user", data={
        "username": "robin", "age": 25, "password": "pw", "confirm": "pw"})
    assert r.status_code == 303
    login(client, "robin", "pw")
    assert "user_id" in client.cookies
    
def test_signup_blank_confirm_shows_error(client):
    r = client.post("/create_user", data={
        "username": "blank", "password": "pw", "confirm": ""})
    assert r.status_code == 200
    login(client, "blank", "pw")
    assert "user_id" not in client.cookies

def test_signup_under_18_rejected(client):
    client.post("/create_user", data={
        "username": "kid", "age": 17, "password": "pw", "confirm": "pw"})
    login(client, "kid", "pw")
    assert "user_id" not in client.cookies


def test_logged_out_cannot_post(client):
    client.post("/create_message", data={"message": "sneaky post"})
    assert "sneaky post" not in feed(client)


def test_logged_in_can_post(client):
    login(client)
    client.post("/create_message", data={"message": "hello from the test"})
    assert "hello from the test" in feed(client)


# ---------- edit / delete ----------

def test_owner_can_edit_and_it_is_marked(client):
    login(client)  # quail owns message 2
    client.post("/edit/2", data={"message": "Updated text"})
    page = feed(client)
    assert "Updated text" in page
    assert "(edited)" in page


def test_non_owner_cannot_edit(client):
    login(client)  # quail does NOT own message 1 (wren's)
    client.post("/edit/1", data={"message": "hacked"})
    page = feed(client)
    assert "hacked" not in page
    assert "Anyone going to tea at the Ath?" in page


def test_owner_can_delete(client):
    login(client)
    client.post("/delete/2")
    assert "See you there!" not in feed(client)


def test_non_owner_cannot_delete(client):
    login(client)
    client.post("/delete/1")
    assert "Anyone going to tea at the Ath?" in feed(client)


def test_logged_out_cannot_delete(client):
    client.post("/delete/1")
    assert "Anyone going to tea at the Ath?" in feed(client)


# ---------- search ----------

def test_search_finds_match(client):
    r = client.post("/search", data={"search": "tea"})
    assert "tea at the Ath" in r.text
    assert "See you there!" not in r.text


def test_search_no_match(client):
    r = client.post("/search", data={"search": "zzzzqqq"})
    assert "tea at the Ath" not in r.text
    assert "See you there!" not in r.text


# ---------- replies ----------

def test_reply_to_someone_elses_post(client):
    login(client)  # quail replies to wren's message 1
    r = client.post("/reply/1", data={"message": "Count me in"})
    assert r.status_code == 303
    page = feed(client)
    assert "Count me in" in page
    assert "reply to wren" in page


def test_reply_requires_login(client):
    r = client.post("/reply/1", data={"message": "anon reply"})
    assert r.status_code == 303
    assert "anon reply" not in feed(client)