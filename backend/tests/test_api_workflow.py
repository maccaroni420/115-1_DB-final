"""WP6：合作申請與審核、員工啟用、本所動物建檔、領養移轉，以及併行控制。"""
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import add_breed, one


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def code(resp):
    return resp.json()["error"]["code"]


@pytest.fixture(scope="module")
def ctx(client):
    db = client.db
    c = {}
    db.execute("INSERT INTO area VALUES (2, '臺北市')")
    db.execute(
        "INSERT INTO shelter (shelter_id, shelter_name, area_id, partner_status) VALUES"
        " (49, '甲收容所', 2, 'NONE'), (50, '乙收容所', 2, 'NONE'), (51, '丙收容所', 2, 'APPROVED')")
    sync = one(db, "INSERT INTO sync_log (status, finished_at) VALUES ('SUCCESS', now()) RETURNING sync_id")
    animal = (
        "INSERT INTO shelter_animal (animal_id, animal_subid, shelter_id, kind, variety, sex, bodytype,"
        " age, sterilization, bacterin, status, source_updated_at, last_sync_id)"
        " VALUES (%s, %s, %s, %s, %s, 'M', 'MEDIUM', 'ADULT', 'T', 'F', %s, now(), %s)")
    db.execute(animal, (201, "A-201", 51, "狗", "混種犬", "OPEN", sync))
    db.execute(animal, (202, "A-202", 51, "貓", "混種貓", "OPEN", sync))
    db.execute(animal, (204, "B-204", 50, "狗", "混種犬", "OPEN", sync))
    db.execute(animal, (205, "A-205", 51, "狗", "柴犬", "NONE", sync))
    for species, name in [("DOG", "米克斯犬"), ("CAT", "米克斯貓")]:
        c[name] = add_breed(db, species, name)

    def register(email, **over):
        r = client.post("/api/auth/register", json={"name": email.split("@")[0], "email": email,
                                                    "password": "password123", **over})
        assert r.status_code == 201, r.text
        c[email.split("@")[0]] = r.json()["token"]
        c[email.split("@")[0] + "_id"] = r.json()["account"]["account_id"]

    register("alice@example.com")
    register("bob@example.com")
    register("staff_a@example.com", role="STAFF", shelter_id=49)      # 甲：尚未合作
    register("staff_a2@example.com", role="STAFF", shelter_id=49)
    register("staff_c@example.com", role="STAFF", shelter_id=51)      # 丙：已合作
    register("staff_c2@example.com", role="STAFF", shelter_id=51)
    db.execute("UPDATE account SET status = 'ACTIVE' WHERE email IN ('staff_c@example.com', 'staff_c2@example.com')")
    for name in ("admin1", "admin2"):
        register(f"{name}@example.com")
        db.execute("UPDATE account SET role = 'ADMIN' WHERE email = %s", (f"{name}@example.com",))
    # 丙收容所的兩位員工：註冊時自動送出的加入申請已被核准
    db.execute("UPDATE shelter_application SET result = 'APPROVED', reviewer_id = %s, reviewed_at = now()"
               " WHERE applicant_id IN (%s, %s)", (c["admin1_id"], c["staff_c_id"], c["staff_c2_id"]))
    return c


def account(client, ctx, name):
    """service 層需要的帳號 dict（與 deps.current_account 回傳的相同）。"""
    from app.db import transaction
    from app.repositories import accounts
    with transaction() as conn:
        return accounts.get_by_id(conn, ctx[name + "_id"])


def shelter_pet(client, ctx, name="小黑"):
    r = client.post("/api/pets", headers=auth(ctx["staff_c"]), json={
        "pet_name": name, "breed_id": ctx["米克斯犬"], "sex": "M", "birth_date": "2022-01-01",
        "neutered": "T", "activity_level": "MEDIUM"})
    assert r.status_code == 201, r.text
    return r.json()["pet_id"]


def new_transfer(client, ctx, pet_id, email="alice@example.com", staff="staff_c"):
    return client.post("/api/staff/transfers", headers=auth(ctx[staff]),
                       json={"pet_id": pet_id, "adopter_email": email})


def race(*calls):
    """讓多個呼叫在同一瞬間開始，回傳各自的結果或例外。"""
    barrier = threading.Barrier(len(calls))

    def run(fn):
        barrier.wait()
        try:
            return ("ok", fn())
        except Exception as exc:  # noqa: BLE001 - 測試要檢查例外本身
            return ("error", exc)
    with ThreadPoolExecutor(len(calls)) as pool:
        return [f.result() for f in [pool.submit(run, fn) for fn in calls]]


# ================================================================ 員工申請與審核

def my_apps(client, token):
    return client.get("/api/staff/applications", headers=auth(token)).json()


def pending_app_id(client, account_id):
    return one(client.db, "SELECT app_id FROM shelter_application WHERE applicant_id = %s AND result = 'PENDING'",
               (account_id,))


def test_registration_files_application_and_marks_shelter_pending(client, ctx):
    staff = auth(ctx["staff_a"])
    r = client.get("/api/staff/animals", headers=staff)
    assert (r.status_code, code(r)) == (403, "STAFF_PENDING")
    apps = my_apps(client, ctx["staff_a"])
    assert {a["applicant_name"] for a in apps} == {"staff_a", "staff_a2"}           # 同所兩位員工各一筆
    assert {a["result"] for a in apps} == {"PENDING"} and apps[0]["partner_status"] == "PENDING"
    pending = client.get("/api/admin/applications?result=PENDING", headers=auth(ctx["admin1"])).json()
    assert {a["applicant_name"] for a in pending["items"]} >= {"staff_a", "staff_a2"}


def test_approve_activates_applicant_and_shelter_then_join_requests(client, ctx):
    admin = auth(ctx["admin1"])
    app_a = pending_app_id(client, ctx["staff_a_id"])
    r = client.post(f"/api/admin/applications/{app_a}/review", headers=admin, json={"result": "APPROVED", "note": " 文件齊全 "})
    reviewed = r.json()
    assert r.status_code == 200, r.text
    assert (reviewed["result"], reviewed["review_note"], reviewed["reviewer_name"], reviewed["partner_status"]) == (
        "APPROVED", "文件齊全", "admin1", "APPROVED")
    # 同一個交易內：收容所成為合作夥伴、申請人帳號啟用；同所另一位員工仍待審核
    assert client.get("/api/me", headers=auth(ctx["staff_a"])).json()["status"] == "ACTIVE"
    assert client.get("/api/staff/animals", headers=auth(ctx["staff_a"])).status_code == 200
    assert client.get("/api/me", headers=auth(ctx["staff_a2"])).json()["status"] == "PENDING"
    r = client.post(f"/api/admin/applications/{app_a}/review", headers=admin, json={"result": "REJECTED"})
    assert (r.status_code, code(r)) == (409, "ALREADY_REVIEWED")
    # 收容所已合作後，第二位員工的申請就是加入申請：核准只啟用帳號
    app_a2 = pending_app_id(client, ctx["staff_a2_id"])
    r = client.post(f"/api/admin/applications/{app_a2}/review", headers=admin, json={"result": "APPROVED"})
    assert r.json()["partner_status"] == "APPROVED"
    assert client.get("/api/me", headers=auth(ctx["staff_a2"])).json()["status"] == "ACTIVE"
    # 已啟用的員工不需要再申請
    assert code(client.post("/api/staff/applications", headers=auth(ctx["staff_a2"]), json={})) == "NOT_PENDING"


def test_join_partner_shelter_keeps_it_approved(client, ctx):
    r = client.post("/api/auth/register", json={"name": "丙新員工", "email": "staff_c3@example.com", "password": "password123",
                                                "role": "STAFF", "shelter_id": 51, "proof_url": "https://example.com/id.pdf"})
    token, account_id = r.json()["token"], r.json()["account"]["account_id"]
    assert r.json()["account"]["partner_status"] == "APPROVED"            # 不會被改回 PENDING
    app = pending_app_id(client, account_id)
    assert one(client.db, "SELECT proof_url FROM shelter_application WHERE app_id = %s", (app,)) == "https://example.com/id.pdf"
    client.post(f"/api/admin/applications/{app}/review", headers=auth(ctx["admin1"]), json={"result": "APPROVED"})
    assert client.get("/api/me", headers=auth(token)).json()["status"] == "ACTIVE"


def test_reject_then_reapply(client, ctx):
    admin = auth(ctx["admin1"])
    r = client.post("/api/auth/register", json={"name": "乙員工", "email": "staff_b@example.com",
                                                "password": "password123", "role": "STAFF", "shelter_id": 50})
    token, staff_id = r.json()["token"], r.json()["account"]["account_id"]
    app = pending_app_id(client, staff_id)
    r = client.post(f"/api/admin/applications/{app}/review", headers=admin, json={"result": "REJECTED", "note": "資料不足"})
    assert r.json()["partner_status"] == "REJECTED"
    assert client.get("/api/me", headers=auth(token)).json()["status"] == "PENDING"
    # 被駁回的員工可重新申請（收容所回到 PENDING），歷次紀錄都保留；同時只能有一筆審核中
    again = client.post("/api/staff/applications", headers=auth(token), json={"proof_url": "https://example.com/new.pdf"})
    assert again.status_code == 201 and again.json()["partner_status"] == "PENDING"
    assert code(client.post("/api/staff/applications", headers=auth(token), json={})) == "APPLICATION_PENDING"
    assert [a["result"] for a in my_apps(client, token)] == ["PENDING", "REJECTED"]


def test_application_permissions(client, ctx):
    assert client.post("/api/staff/applications", headers=auth(ctx["alice"]), json={}).status_code == 403
    assert client.get("/api/admin/applications", headers=auth(ctx["alice"])).status_code == 403
    assert client.get("/api/admin/applications", headers=auth(ctx["staff_c"])).status_code == 403
    assert client.get("/api/admin/applications").status_code == 401
    assert client.post("/api/staff/applications", headers=auth(ctx["staff_c"]), json={"proof_url": "ftp://x"}).status_code == 422
    r = client.post("/api/auth/register", json={"name": "x", "email": "bad-proof@example.com", "password": "password123",
                                                "role": "STAFF", "shelter_id": 50, "proof_url": "not-a-url"})
    assert r.status_code == 422


def test_concurrent_reviews_only_one_wins(client, ctx):
    """C4：兩位管理者同時審核同一筆申請，一位核准、一位退件。"""
    from app.errors import AppError
    from app.services import application
    r = client.post("/api/auth/register", json={"name": "乙員工二", "email": "staff_b2@example.com",
                                                "password": "password123", "role": "STAFF", "shelter_id": 50})
    staff_id = r.json()["account"]["account_id"]
    # 乙所只留這一筆待審（前一個測試重新申請的那筆先處理掉）
    client.db.execute("UPDATE shelter_application SET result = 'REJECTED', reviewer_id = %s, reviewed_at = now()"
                      " WHERE shelter_id = 50 AND result = 'PENDING' AND applicant_id <> %s", (ctx["admin1_id"], staff_id))
    app_id = pending_app_id(client, staff_id)
    a1, a2 = account(client, ctx, "admin1"), account(client, ctx, "admin2")

    results = race(lambda: application.review(a1, app_id, "APPROVED", None),
                   lambda: application.review(a2, app_id, "REJECTED", None))
    winners = [r for kind, r in results if kind == "ok"]
    losers = [r for kind, r in results if kind == "error"]
    assert len(winners) == 1 and len(losers) == 1
    assert isinstance(losers[0], AppError) and losers[0].code == "ALREADY_REVIEWED"
    # 最終狀態與勝出的那一筆一致，不會混在一起
    result, partner, staff_status = client.db.execute(
        "SELECT a.result, s.partner_status, ac.status FROM shelter_application a"
        " JOIN shelter s USING (shelter_id) JOIN account ac ON ac.account_id = a.applicant_id"
        " WHERE a.app_id = %s", (app_id,)).fetchone()
    assert result == winners[0]["result"]
    assert (partner, staff_status) == (("APPROVED", "ACTIVE") if result == "APPROVED" else ("REJECTED", "PENDING"))


def test_admin_can_suspend_and_restore_partner_shelter(client, ctx):
    admin, staff = auth(ctx["admin1"]), auth(ctx["staff_c"])
    r = client.patch("/api/admin/shelters/51/partner", headers=admin, json={"status": "SUSPENDED"})
    assert r.status_code == 200 and r.json()["partner_status"] == "SUSPENDED"
    r = client.get("/api/staff/animals", headers=staff)
    assert (r.status_code, code(r)) == (403, "SHELTER_NOT_PARTNER")      # 停用期間不能使用員工功能
    r = client.patch("/api/admin/shelters/51/partner", headers=admin, json={"status": "SUSPENDED"})
    assert code(r) == "INVALID_PARTNER_TRANSITION"
    r = client.patch("/api/admin/shelters/51/partner", headers=admin, json={"status": "APPROVED"})
    assert r.json()["partner_status"] == "APPROVED"
    assert client.get("/api/staff/animals", headers=staff).status_code == 200
    assert client.patch("/api/admin/shelters/51/partner", headers=admin, json={"status": "NONE"}).status_code == 422
    assert client.patch("/api/admin/shelters/999/partner", headers=admin, json={"status": "SUSPENDED"}).status_code == 404
    assert client.patch("/api/admin/shelters/51/partner", headers=staff, json={"status": "SUSPENDED"}).status_code == 403


# ================================================================ 本所動物建檔

def test_staff_sees_own_shelter_animals_and_files_them(client, ctx):
    h = auth(ctx["staff_c"])
    listing = client.get("/api/staff/animals", headers=h).json()
    assert {a["animal_id"] for a in listing["items"]} == {201, 202}             # 只有本所、公告中的
    assert all(a["pet_id"] is None for a in listing["items"])

    r = client.post("/api/staff/animals/pet", headers=h, json={"animal_id": 201, "pet_name": "來福"})
    p = r.json()
    assert r.status_code == 201, r.text
    assert (p["shelter_id"], p["owner_id"], p["source_animal_id"], p["breed_name"], p["pet_name"]) == (51, None, 201, "米克斯犬", "來福")
    assert p["birth_estimated"] is True and p["neutered"] == "T"

    after = client.get("/api/staff/animals?only_unfiled=true", headers=h).json()
    assert {a["animal_id"] for a in after["items"]} == {202}
    filed = next(a for a in client.get("/api/staff/animals?q=A-201", headers=h).json()["items"])
    assert filed["pet_id"] == p["pet_id"] and filed["pet_name"] == "來福"

    r = client.post("/api/staff/animals/pet", headers=auth(ctx["staff_c2"]), json={"animal_id": 201})
    assert r.status_code == 409 and r.json()["error"]["message"] == "此動物已有平台寵物檔案"
    assert client.post("/api/staff/animals/pet", headers=h, json={"animal_id": 204}).status_code == 404   # 別間收容所
    assert client.post("/api/staff/animals/pet", headers=auth(ctx["alice"]), json={"animal_id": 202}).status_code == 403


def test_concurrent_filing_of_same_animal_creates_one_pet(client, ctx):
    """C3：兩位員工同時為同一隻動物建檔，UNIQUE(source_animal_id) 只讓一筆成功。"""
    from psycopg import errors
    from app.schemas.pets import ImportIn
    from app.services import pets
    s1, s2 = account(client, ctx, "staff_c"), account(client, ctx, "staff_c2")
    results = race(lambda: pets.create_from_shelter_animal(s1, ImportIn(animal_id=202)),
                   lambda: pets.create_from_shelter_animal(s2, ImportIn(animal_id=202)))
    assert sorted(kind for kind, _ in results) == ["error", "ok"]
    assert isinstance(next(r for kind, r in results if kind == "error"), errors.UniqueViolation)
    assert one(client.db, "SELECT count(*) FROM pet WHERE source_animal_id = 202") == 1


# ================================================================ 領養移轉

def test_transfer_accept_moves_pet_with_its_history(client, ctx):
    staff, alice = auth(ctx["staff_c"]), auth(ctx["alice"])
    pet_id = shelter_pet(client, ctx)
    client.post(f"/api/pets/{pet_id}/records", headers=staff, json={"weight_kg": 11.5, "note": "收容期間量測"})
    client.post(f"/api/pets/{pet_id}/diets", headers=staff,
                json={"food_name": "收容所飼料", "start_date": "2026-01-01", "daily_grams": 150})

    r = new_transfer(client, ctx, pet_id, email=" Alice@Example.com ")
    t = r.json()
    assert r.status_code == 201, r.text
    assert (t["status"], t["shelter_id"], t["adopter_name"], t["staff_name"], t["responded_at"]) == (
        "PENDING", 51, "alice", "staff_c", None)
    # 領養人接受前還看不到這隻寵物
    assert client.get(f"/api/pets/{pet_id}", headers=alice).status_code == 404
    incoming = client.get("/api/transfers/incoming", headers=alice).json()
    assert incoming[0]["transfer_id"] == t["transfer_id"] and incoming[0]["pet_name"] == "小黑"

    r = client.post(f"/api/transfers/{t['transfer_id']}/accept", headers=alice)
    assert r.status_code == 200 and r.json()["status"] == "ACCEPTED" and r.json()["responded_at"]
    pet = client.get(f"/api/pets/{pet_id}", headers=alice).json()
    assert (pet["owner_id"], pet["shelter_id"], pet["latest_weight_kg"]) == (ctx["alice_id"], None, 11.5)
    # 收容期間的紀錄跟著同一個 pet_id，並標示是收容所留下的
    assert client.get(f"/api/pets/{pet_id}/records", headers=alice).json()[0]["recorded_by_role"] == "STAFF"
    assert client.get(f"/api/pets/{pet_id}/diets", headers=alice).json()[0]["food_name"] == "收容所飼料"
    # 原收容所員工不再能存取
    assert client.get(f"/api/pets/{pet_id}", headers=staff).status_code == 404
    # 移轉紀錄保留送養當時的收容所
    listing = client.get("/api/staff/transfers?status=ACCEPTED", headers=staff).json()
    assert t["transfer_id"] in [x["transfer_id"] for x in listing["items"]]
    assert code(client.post(f"/api/transfers/{t['transfer_id']}/accept", headers=alice)) == "TRANSFER_NOT_PENDING"


def test_transfer_reject_and_cancel_keep_pet_in_shelter(client, ctx):
    staff, alice = auth(ctx["staff_c"]), auth(ctx["alice"])
    pet_id = shelter_pet(client, ctx, "小白")
    t1 = new_transfer(client, ctx, pet_id).json()["transfer_id"]
    assert client.post(f"/api/transfers/{t1}/reject", headers=alice).json()["status"] == "REJECTED"
    assert client.get(f"/api/pets/{pet_id}", headers=staff).json()["shelter_id"] == 51
    # 拒絕後可以再發起；這次由員工取消
    t2 = new_transfer(client, ctx, pet_id, email="bob@example.com").json()["transfer_id"]
    assert client.post(f"/api/staff/transfers/{t2}/cancel", headers=auth(ctx["staff_c2"])).json()["status"] == "CANCELLED"
    r = client.post(f"/api/transfers/{t2}/accept", headers=auth(ctx["bob"]))
    assert (r.status_code, code(r)) == (409, "TRANSFER_NOT_PENDING")
    assert one(client.db, "SELECT shelter_id FROM pet WHERE pet_id = %s", (pet_id,)) == 51


def test_transfer_rules(client, ctx):
    pet_id = shelter_pet(client, ctx, "規則測試")
    assert code(new_transfer(client, ctx, pet_id, email="nobody@example.com")) == "ADOPTER_NOT_FOUND"
    assert code(new_transfer(client, ctx, pet_id, email="staff_c2@example.com")) == "ADOPTER_NOT_FOUND"   # 不是飼主帳號
    assert new_transfer(client, ctx, 999999).status_code == 404
    assert new_transfer(client, ctx, pet_id, staff="staff_a").status_code == 404                           # 別間收容所的員工
    assert client.post("/api/staff/transfers", headers=auth(ctx["alice"]),
                       json={"pet_id": pet_id, "adopter_email": "bob@example.com"}).status_code == 403

    t = new_transfer(client, ctx, pet_id).json()["transfer_id"]
    r = new_transfer(client, ctx, pet_id, email="bob@example.com")
    assert r.status_code == 409 and r.json()["error"]["message"] == "此寵物已有一筆待確認的移轉"
    # 只有指定的領養人能回覆
    assert client.post(f"/api/transfers/{t}/accept", headers=auth(ctx["bob"])).status_code == 404
    assert client.post(f"/api/transfers/{t}/reject", headers=auth(ctx["staff_c"])).status_code == 403
    assert client.post(f"/api/staff/transfers/{t}/cancel", headers=auth(ctx["staff_a"])).status_code == 404
    assert client.get("/api/transfers/incoming", headers=auth(ctx["staff_c"])).status_code == 403
    assert client.post("/api/transfers/999999/accept", headers=auth(ctx["alice"])).status_code == 404


def test_owned_pet_cannot_be_transferred(client, ctx):
    r = client.post("/api/pets", headers=auth(ctx["alice"]), json={
        "pet_name": "自己的", "breed_id": ctx["米克斯犬"], "sex": "F", "birth_date": "2023-01-01",
        "neutered": "F", "activity_level": "LOW"})
    assert new_transfer(client, ctx, r.json()["pet_id"], email="bob@example.com").status_code == 404


def test_concurrent_transfer_creation_only_one_pending(client, ctx):
    """C2：兩位員工同時為同一隻寵物發起移轉。"""
    from psycopg import errors
    from app.services import transfer
    pet_id = shelter_pet(client, ctx, "同時發起")
    s1, s2 = account(client, ctx, "staff_c"), account(client, ctx, "staff_c2")
    results = race(lambda: transfer.create(s1, pet_id, "alice@example.com"),
                   lambda: transfer.create(s2, pet_id, "bob@example.com"))
    assert sorted(kind for kind, _ in results) == ["error", "ok"]
    error = next(r for kind, r in results if kind == "error")
    assert isinstance(error, errors.UniqueViolation) and error.diag.constraint_name == "uq_transfer_one_pending"
    assert one(client.db, "SELECT count(*) FROM adoption_transfer WHERE pet_id = %s AND status = 'PENDING'", (pet_id,)) == 1


@pytest.mark.parametrize("round_no", range(5))
def test_concurrent_accept_and_cancel_only_one_wins(client, ctx, round_no):
    """C1：領養人按接受、員工同時按取消。重複多輪，兩種先後順序都要成立。"""
    from app.errors import AppError
    from app.services import transfer
    pet_id = shelter_pet(client, ctx, f"搶先{round_no}")
    transfer_id = new_transfer(client, ctx, pet_id).json()["transfer_id"]
    alice, staff = account(client, ctx, "alice"), account(client, ctx, "staff_c")

    results = race(lambda: transfer.accept(alice, transfer_id), lambda: transfer.cancel(staff, transfer_id))
    assert sorted(kind for kind, _ in results) == ["error", "ok"]
    loser = next(r for kind, r in results if kind == "error")
    assert isinstance(loser, AppError) and loser.code == "TRANSFER_NOT_PENDING"

    status, owner, shelter = client.db.execute(
        "SELECT t.status, p.owner_id, p.shelter_id FROM adoption_transfer t JOIN pet p USING (pet_id)"
        " WHERE t.transfer_id = %s", (transfer_id,)).fetchone()
    # 移轉狀態與寵物歸屬必須一致：接受 -> 屬於領養人；取消 -> 仍在收容所
    assert (status, owner, shelter) in {("ACCEPTED", ctx["alice_id"], None), ("CANCELLED", None, 51)}


def test_double_click_accept_is_idempotent_in_effect(client, ctx):
    from app.services import transfer
    pet_id = shelter_pet(client, ctx, "連點")
    transfer_id = new_transfer(client, ctx, pet_id).json()["transfer_id"]
    alice = account(client, ctx, "alice")
    results = race(*[lambda: transfer.accept(alice, transfer_id)] * 4)
    assert [kind for kind, _ in results].count("ok") == 1
    assert one(client.db, "SELECT owner_id FROM pet WHERE pet_id = %s", (pet_id,)) == ctx["alice_id"]


def test_accept_rolls_back_entirely_if_handover_fails(client, ctx, monkeypatch):
    from app.repositories import transfers as repo
    pet_id = shelter_pet(client, ctx, "交易回復")
    transfer_id = new_transfer(client, ctx, pet_id).json()["transfer_id"]

    def boom(*args, **kwargs):
        raise RuntimeError("更新寵物時失敗")
    monkeypatch.setattr(repo, "hand_over_pet", boom)
    with pytest.raises(RuntimeError):
        client.post(f"/api/transfers/{transfer_id}/accept", headers=auth(ctx["alice"]))
    # 移轉狀態也回復為 PENDING，不會出現「已接受但寵物還在收容所」
    assert one(client.db, "SELECT status FROM adoption_transfer WHERE transfer_id = %s", (transfer_id,)) == "PENDING"
    assert one(client.db, "SELECT shelter_id FROM pet WHERE pet_id = %s", (pet_id,)) == 51


def test_demo_tx_delay_makes_loser_wait_then_conflict(client, ctx, monkeypatch):
    """DEMO_TX_DELAY（現場展示用）：先取得鎖的一方暫停再提交，後到的一方排隊等鎖，
    等前一筆提交後看到狀態已改變而得到 409「已被處理」，而不是等鎖逾時。"""
    import time
    from app.config import settings
    from app.errors import AppError
    from app.services import transfer
    monkeypatch.setattr(settings, "demo_tx_delay", 1.0)
    pet_id = shelter_pet(client, ctx, "展示暫停")
    transfer_id = new_transfer(client, ctx, pet_id).json()["transfer_id"]
    alice, staff = account(client, ctx, "alice"), account(client, ctx, "staff_c")

    def timed(fn):
        start = time.perf_counter()
        try:
            return ("ok", fn(), time.perf_counter() - start)
        except AppError as exc:
            return ("error", exc, time.perf_counter() - start)
    results = race(lambda: timed(lambda: transfer.accept(alice, transfer_id)),
                   lambda: timed(lambda: transfer.cancel(staff, transfer_id)))
    outcomes = sorted((r[1] for r in results), key=lambda x: x[0])
    (lose_kind, loser, lose_secs), (win_kind, _, win_secs) = outcomes
    assert (lose_kind, win_kind) == ("error", "ok")
    assert loser.code == "TRANSFER_NOT_PENDING"
    assert win_secs >= 1.0 and lose_secs >= 0.9   # 後到者確實等了前一筆的暫停時間
