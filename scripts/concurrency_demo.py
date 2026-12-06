"""併行控制展示：對「正在執行的後端」同時送出多個請求，檢查每個情境都「恰好一個成功、其餘 409」。

用法（後端已啟動、資料庫已有 seed_demo 的展示帳號）：
    python scripts/concurrency_demo.py
    python scripts/concurrency_demo.py --base-url http://localhost:8000 -n 8 --rounds 5
    python scripts/concurrency_demo.py --only transfer_create,accept_cancel

情境（對應報告「交易管理與併行控制」）：
  transfer_create  同一隻寵物同時發起 N 筆移轉      → 部分唯一索引 uq_transfer_one_pending
  accept_cancel    領養人按接受、員工同時按取消      → SELECT … FOR UPDATE 鎖住移轉列再檢查狀態
  double_accept    領養人連點「接受」N 次             → 同上，只有第一次生效
  file_animal      兩位員工同時為同一隻政府動物建檔   → pet.source_animal_id UNIQUE
  review           兩位管理者同時審核同一筆申請       → FOR UPDATE 鎖住申請列再檢查 PENDING

所有請求先在 threading.Barrier 前集合，再同一瞬間送出。每個情境印出每個請求的
HTTP 狀態、耗時與錯誤訊息，最後印出 PASS／FAIL。後端若設了 DEMO_TX_DELAY，可以看到
敗方的耗時約等於暫停秒數（排隊等鎖 → 前一筆提交 → 發現狀態已改變 → 409）。

會寫入展示資料庫的資料（名稱都以「併行展示」開頭，結束時會軟刪除）：
  * 收容所寵物檔案（員工建立；接受移轉者由領養人刪除）
  * file_animal 會用掉一隻「尚未建檔」的政府資料動物（同一隻動物只能建檔一次，刪除後也不能再建）
  * review 會註冊一個臨時員工帳號（加入已合作的收容所），結束時由該帳號自行刪除
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

PASSWORD = "petfeed-demo-2026"
TAG = "併行展示"


class Api:
    def __init__(self, base_url, n):
        limits = httpx.Limits(max_connections=n * 2 + 4, max_keepalive_connections=n * 2 + 4)
        self.http = httpx.Client(base_url=base_url.rstrip("/") + "/api", timeout=60, limits=limits)

    def login(self, email, password):
        r = self.http.post("/auth/login", json={"email": email, "password": password})
        if r.status_code != 200:
            sys.exit(f"無法登入 {email}（HTTP {r.status_code}）：請確認後端已啟動且已執行 seed_demo.py")
        return r.json()["token"]

    def call(self, method, path, token=None, **kw):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return self.http.request(method, path, headers=headers, **kw)


def message(resp):
    try:
        body = resp.json()
    except ValueError:
        return resp.text[:80]
    if isinstance(body, dict) and "error" in body:
        return f'{body["error"]["code"]}：{body["error"]["message"]}'
    return ""


def race(calls):
    """calls: [(標籤, 無參數函式)]。全部在同一瞬間送出，回傳 [(標籤, response, 秒數)]。"""
    barrier = threading.Barrier(len(calls))

    def run(label, fn):
        barrier.wait()
        start = time.perf_counter()
        resp = fn()
        return label, resp, time.perf_counter() - start

    with ThreadPoolExecutor(len(calls)) as pool:
        futures = [pool.submit(run, label, fn) for label, fn in calls]
        return [f.result() for f in futures]


def report(results, ok_status):
    """印出每個請求的結果；回傳是否「恰好一個成功、其餘 409」。"""
    for label, resp, secs in sorted(results, key=lambda r: r[2]):
        mark = "成功" if resp.status_code == ok_status else "失敗"
        print(f"    {label:<14} HTTP {resp.status_code} {mark}  {secs:5.2f} 秒  {message(resp)}")
    wins = sum(r.status_code == ok_status for _, r, _ in results)
    conflicts = sum(r.status_code == 409 for _, r, _ in results)
    return wins == 1 and conflicts == len(results) - 1


class Demo:
    def __init__(self, api, args):
        self.api, self.n, self.rounds = api, args.n, args.rounds
        self.t = {k: api.login(email, args.password) for k, email in {
            "staff": "staff@petfeed.test", "staff2": "staff2@petfeed.test", "user": "user@petfeed.test",
            "admin": "admin@petfeed.test", "admin2": "admin2@petfeed.test"}.items()}
        breeds = api.call("GET", "/breeds", params={"species": "DOG"}).json()
        self.mixed_dog = next(b["breed_id"] for b in breeds if (b.get("breed_code") or "").startswith("mixed"))
        me = api.call("GET", "/me", self.t["staff"]).json()
        self.shelter_id = me["shelter_id"]
        self.stamp = dt.datetime.now().strftime("%m%d%H%M%S")

    # ---------------------------------------------------------------- 輔助

    def new_pet(self, suffix):
        r = self.api.call("POST", "/pets", self.t["staff"], json={
            "pet_name": f"{TAG}{suffix}"[:30], "breed_id": self.mixed_dog, "sex": "M",
            "birth_date": "2022-01-01", "neutered": "T", "activity_level": "MEDIUM", "adult_size": "MEDIUM"})
        r.raise_for_status()
        return r.json()["pet_id"]

    def new_transfer(self, pet_id):
        r = self.api.call("POST", "/staff/transfers", self.t["staff"],
                          json={"pet_id": pet_id, "adopter_email": "user@petfeed.test"})
        r.raise_for_status()
        return r.json()["transfer_id"]

    def delete_pet(self, pet_id):
        """由目前能存取這隻寵物的一方軟刪除（被接受者已屬於領養人）。"""
        for who in ("staff", "user"):
            if self.api.call("DELETE", f"/pets/{pet_id}", self.t[who]).status_code == 204:
                return

    def holder(self, pet_id):
        for who in ("staff", "user"):
            if self.api.call("GET", f"/pets/{pet_id}", self.t[who]).status_code == 200:
                return who
        return None

    # ---------------------------------------------------------------- 情境

    def transfer_create(self):
        print(f"  同一隻寵物，{self.n} 個請求同時發起移轉（員工兩人輪流）")
        pet_id = self.new_pet(f"發起{self.stamp}")
        calls = [(f"員工{'甲乙'[i % 2]}#{i + 1}",
                  lambda i=i: self.api.call("POST", "/staff/transfers", self.t["staff" if i % 2 == 0 else "staff2"],
                                            json={"pet_id": pet_id, "adopter_email": "user@petfeed.test"}))
                 for i in range(self.n)]
        results = race(calls)
        ok = report(results, 201)
        pending = [r.json()["transfer_id"] for _, r, _ in results if r.status_code == 201]
        for tid in pending:
            self.api.call("POST", f"/staff/transfers/{tid}/cancel", self.t["staff"])
        self.delete_pet(pet_id)
        return ok

    def accept_cancel(self):
        ok_all, winners = True, []
        for k in range(self.rounds):
            print(f"  第 {k + 1}/{self.rounds} 輪：領養人按「接受」、員工同時按「取消」")
            pet_id = self.new_pet(f"搶先{self.stamp}{k}")
            tid = self.new_transfer(pet_id)
            results = race([
                ("領養人接受", lambda: self.api.call("POST", f"/transfers/{tid}/accept", self.t["user"])),
                ("員工取消", lambda: self.api.call("POST", f"/staff/transfers/{tid}/cancel", self.t["staff"])),
            ])
            ok = report(results, 200)
            winner = next((label for label, r, _ in results if r.status_code == 200), None)
            holder = self.holder(pet_id)
            consistent = (winner, holder) in {("領養人接受", "user"), ("員工取消", "staff")}
            print(f"    → 勝方：{winner}；寵物目前屬於：{ {'user': '領養人', 'staff': '收容所'}.get(holder, '?') }"
                  f"（{'一致' if consistent else '不一致！'}）")
            ok_all &= ok and consistent
            winners.append(winner)
            self.delete_pet(pet_id)
        print(f"  各輪勝方：{'、'.join(str(w) for w in winners)}")
        return ok_all

    def double_accept(self):
        print(f"  領養人連點「接受」{self.n} 次")
        pet_id = self.new_pet(f"連點{self.stamp}")
        tid = self.new_transfer(pet_id)
        results = race([(f"接受#{i + 1}", lambda: self.api.call("POST", f"/transfers/{tid}/accept", self.t["user"]))
                        for i in range(self.n)])
        ok = report(results, 200) and self.holder(pet_id) == "user"
        self.delete_pet(pet_id)
        return ok

    def file_animal(self):
        r = self.api.call("GET", "/staff/animals", self.t["staff"], params={"only_unfiled": True, "page_size": 1})
        items = r.json()["items"] if r.status_code == 200 else []
        if not items:
            print("  （略過：本收容所已沒有尚未建檔的政府資料動物）")
            return True
        animal_id = items[0]["animal_id"]
        print(f"  政府資料動物 {animal_id}：兩位員工共 {self.n} 個請求同時建檔")
        calls = [(f"員工{'甲乙'[i % 2]}#{i + 1}",
                  lambda i=i: self.api.call("POST", "/staff/animals/pet", self.t["staff" if i % 2 == 0 else "staff2"],
                                            json={"animal_id": animal_id, "pet_name": f"{TAG}建檔{self.stamp}"[:30]}))
                 for i in range(self.n)]
        results = race(calls)
        ok = report(results, 201)
        for _, resp, _ in results:
            if resp.status_code == 201:
                self.delete_pet(resp.json()["pet_id"])
        return ok

    def review(self):
        email = f"concurrency-{self.stamp}@demo.petfeed.test"
        r = self.api.call("POST", "/auth/register", json={
            "name": f"{TAG}員工", "email": email, "password": "password123",
            "role": "STAFF", "shelter_id": self.shelter_id})
        r.raise_for_status()
        temp_token, temp_id = r.json()["token"], r.json()["account"]["account_id"]
        apps = self.api.call("GET", "/admin/applications", self.t["admin"],
                             params={"result": "PENDING", "page_size": 100}).json()["items"]
        app_id = next(a["app_id"] for a in apps if a["applicant_id"] == temp_id)
        print(f"  申請 {app_id}：兩位管理者共 {self.n} 個請求同時審核（核准、駁回交錯）")
        calls = [(f"管理者{'甲乙'[i % 2]}{'核准' if i % 2 == 0 else '駁回'}",
                  lambda i=i: self.api.call("POST", f"/admin/applications/{app_id}/review",
                                            self.t["admin" if i % 2 == 0 else "admin2"],
                                            json={"result": "APPROVED" if i % 2 == 0 else "REJECTED",
                                                  "note": TAG}))
                 for i in range(self.n)]
        ok = report(race(calls), 200)
        self.api.call("DELETE", "/me", temp_token)
        return ok


SCENARIOS = {
    "transfer_create": "同時發起移轉",
    "accept_cancel": "接受 vs 取消",
    "double_accept": "連點接受",
    "file_animal": "同時建檔同一隻政府動物",
    "review": "同時審核同一筆申請",
}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("-n", type=int, default=6, help="每個情境同時送出的請求數（≥2）")
    ap.add_argument("--rounds", type=int, default=3, help="「接受 vs 取消」重複幾輪")
    ap.add_argument("--password", default=PASSWORD, help="展示帳號密碼")
    ap.add_argument("--only", help="只跑指定情境，逗號分隔：" + ",".join(SCENARIOS))
    args = ap.parse_args()
    args.n = max(args.n, 2)
    names = args.only.split(",") if args.only else list(SCENARIOS)
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        sys.exit(f"不認得的情境：{', '.join(unknown)}")

    demo = Demo(Api(args.base_url, args.n), args)
    summary = []
    for name in names:
        print(f"\n== {SCENARIOS[name]}（{name}）")
        ok = getattr(demo, name)()
        summary.append((name, ok))
        print(f"  {'PASS' if ok else 'FAIL'}")

    print("\n== 結果")
    for name, ok in summary:
        print(f"  {'PASS' if ok else 'FAIL'}  {SCENARIOS[name]}")
    sys.exit(0 if all(ok for _, ok in summary) else 1)


if __name__ == "__main__":
    main()
