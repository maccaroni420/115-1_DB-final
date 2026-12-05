"""WP3：註冊、登入、權限與帳號自助管理。"""
import datetime as dt

import jwt
import pytest

from conftest import one


@pytest.fixture(scope="module", autouse=True)
def shelters(client):
    client.db.execute("INSERT INTO area VALUES (2, '臺北市')")
    client.db.execute(
        "INSERT INTO shelter (shelter_id, shelter_name, area_id, partner_status) VALUES"
        " (49, '臺北市動物之家', 2, 'APPROVED'), (50, '測試收容所', 2, 'NONE')")


def register(client, email, **over):
    body = {"name": "小明", "email": email, "password": "password123", **over}
    return client.post("/api/auth/register", json=body)


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def error_code(resp):
    return resp.json()["error"]["code"]


# ---------------------------------------------------------------- 註冊

def test_register_user_is_active_and_gets_token(client):
    r = register(client, "User1@Example.com", phone="0912345678")
    assert r.status_code == 201
    account = r.json()["account"]
    assert (account["role"], account["status"], account["shelter_id"]) == ("USER", "ACTIVE", None)
    assert account["email"] == "user1@example.com"          # 信箱一律轉小寫
    assert "password_hash" not in account
    stored = one(client.db, "SELECT password_hash FROM account WHERE email = 'user1@example.com'")
    assert stored.startswith("$argon2") and "password123" not in stored
    assert client.get("/api/me", headers=auth(r.json()["token"])).json()["email"] == "user1@example.com"


def test_register_staff_is_pending_with_shelter(client):
    r = register(client, "staff1@example.com", role="STAFF", shelter_id=49)
    account = r.json()["account"]
    assert r.status_code == 201
    assert (account["role"], account["status"], account["shelter_id"]) == ("STAFF", "PENDING", 49)
    assert (account["shelter_name"], account["partner_status"]) == ("臺北市動物之家", "APPROVED")


def test_register_user_ignores_shelter_id(client):
    r = register(client, "user2@example.com", shelter_id=49)
    assert r.status_code == 201 and r.json()["account"]["shelter_id"] is None


@pytest.mark.parametrize("over,status,code", [
    ({"role": "STAFF"}, 422, "SHELTER_REQUIRED"),
    ({"role": "STAFF", "shelter_id": 9999}, 422, "SHELTER_NOT_FOUND"),
    ({"role": "ADMIN"}, 422, "INVALID"),                 # 管理者不可自行註冊
    ({"password": "short"}, 422, "INVALID"),
    ({"name": ""}, 422, "INVALID"),
])
def test_register_validation(client, over, status, code):
    r = register(client, "bad@example.com", **over)
    assert (r.status_code, error_code(r)) == (status, code)


def test_register_rejects_malformed_email(client):
    assert register(client, "not-an-email").status_code == 422


def test_register_duplicate_email_conflicts(client):
    register(client, "dup@example.com")
    r = register(client, "DUP@example.com")
    assert r.status_code == 409 and r.json()["error"]["message"] == "此電子信箱已被註冊"


# ---------------------------------------------------------------- 登入

def test_login_success_and_wrong_password(client):
    register(client, "login@example.com")
    ok = client.post("/api/auth/login", json={"email": "LOGIN@example.com", "password": "password123"})
    assert ok.status_code == 200 and ok.json()["account"]["email"] == "login@example.com"
    bad = client.post("/api/auth/login", json={"email": "login@example.com", "password": "wrong-pass"})
    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "password123"})
    # 兩種失敗回應完全相同，不洩漏信箱是否存在
    assert bad.status_code == unknown.status_code == 401 and bad.json() == unknown.json()


def test_suspended_account_cannot_login_and_token_stops_working(client):
    token = register(client, "sus@example.com").json()["token"]
    assert client.get("/api/me", headers=auth(token)).status_code == 200
    client.db.execute("UPDATE account SET status = 'SUSPENDED' WHERE email = 'sus@example.com'")
    assert client.get("/api/me", headers=auth(token)).status_code == 401   # 停權立即生效
    r = client.post("/api/auth/login", json={"email": "sus@example.com", "password": "password123"})
    assert (r.status_code, error_code(r)) == (403, "SUSPENDED")


# ---------------------------------------------------------------- Token

def test_me_requires_valid_token(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers=auth("garbage")).status_code == 401
    forged = jwt.encode({"sub": "1", "role": "ADMIN"}, "another-secret-that-is-long-enough-0000", algorithm="HS256")
    assert client.get("/api/me", headers=auth(forged)).status_code == 401
    expired = jwt.encode({"sub": "1", "exp": dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc)},
                         "test-secret-at-least-32-bytes-long-000", algorithm="HS256")
    assert client.get("/api/me", headers=auth(expired)).status_code == 401


# ---------------------------------------------------------------- 自助管理

def test_update_profile(client):
    token = register(client, "profile@example.com").json()["token"]
    r = client.patch("/api/me", headers=auth(token), json={"name": " 小華 ", "phone": "02-12345678"})
    assert r.status_code == 200 and (r.json()["name"], r.json()["phone"]) == ("小華", "02-12345678")


def test_change_password(client):
    token = register(client, "pw@example.com").json()["token"]
    wrong = client.post("/api/me/password", headers=auth(token),
                        json={"current_password": "nope-nope", "new_password": "newpassword1"})
    assert wrong.status_code == 401
    ok = client.post("/api/me/password", headers=auth(token),
                     json={"current_password": "password123", "new_password": "newpassword1"})
    assert ok.status_code == 204
    login = lambda pw: client.post("/api/auth/login", json={"email": "pw@example.com", "password": pw})
    assert login("password123").status_code == 401 and login("newpassword1").status_code == 200


def test_delete_account_is_soft_and_blocks_login(client):
    token = register(client, "bye@example.com").json()["token"]
    assert client.delete("/api/me", headers=auth(token)).status_code == 204
    assert one(client.db, "SELECT status FROM account WHERE email = 'bye@example.com'") == "DELETED"
    assert client.get("/api/me", headers=auth(token)).status_code == 401
    r = client.post("/api/auth/login", json={"email": "bye@example.com", "password": "password123"})
    assert r.status_code == 401


def test_delete_account_blocked_while_owning_pets(client):
    r = register(client, "owner@example.com").json()
    breed = one(client.db, "INSERT INTO breed (breed_code, species, breed_name) VALUES ('mixed_dog', 'DOG', '米克斯犬') RETURNING breed_id")
    client.db.execute(
        "INSERT INTO pet (breed_id, owner_id, pet_name, sex, birth_date, neutered, activity_level)"
        " VALUES (%s, %s, '阿福', 'M', '2022-01-01', 'T', 'LOW')", (breed, r["account"]["account_id"]))
    resp = client.delete("/api/me", headers=auth(r["token"]))
    assert (resp.status_code, error_code(resp)) == (409, "HAS_PETS")


# ---------------------------------------------------------------- 權限 dependency

def test_require_active_staff_states(client):
    """require_active_staff 的四種結果（WP6 的 Staff 端點會用到）。"""
    from app import deps
    from app.errors import AppError

    def check(email):
        role, status, partner_status = client.db.execute(
            "SELECT a.role, a.status, s.partner_status FROM account a"
            " LEFT JOIN shelter s USING (shelter_id) WHERE a.email = %s", (email,)).fetchone()
        account = {"role": role, "status": status, "partner_status": partner_status}
        try:
            deps.require_active_staff(account)
            return "OK"
        except AppError as exc:
            return exc.code

    register(client, "s-pending@example.com", role="STAFF", shelter_id=49)
    register(client, "s-nopartner@example.com", role="STAFF", shelter_id=50)
    register(client, "s-ok@example.com", role="STAFF", shelter_id=49)
    client.db.execute("UPDATE account SET status = 'ACTIVE' WHERE email IN ('s-nopartner@example.com', 's-ok@example.com')")
    assert check("user1@example.com") == "FORBIDDEN"
    assert check("s-pending@example.com") == "STAFF_PENDING"
    assert check("s-nopartner@example.com") == "SHELTER_NOT_PARTNER"
    assert check("s-ok@example.com") == "OK"
