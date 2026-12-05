"""產生壓力測試用的合成資料（SPEC §5.6 的 stress profile）。

在 demo 資料庫上（init_db --reset → load_clean → seed_demo）加上大量合成資料：
帳號、寵物、體重與觀察紀錄、健康狀況、飲食、回饋、領養移轉、推薦、飼料總結與 MongoDB 行為事件。

原則
  * 全部是虛構資料，報告中一律標示為合成資料。帳號信箱都是 …@synthetic.petfeed.test，
    MongoDB 事件都有 synthetic: true，可辨識、可移除。
  * 固定亂數種子（--seed）→ 同樣的起點資料庫與基準日（--anchor）產生同樣的內容。
    推薦用多執行緒呼叫引擎，所以 rec_id 的編號順序可能不同，但內容相同。
  * 大量資料用 COPY 寫入；有 trigger 的表照常觸發（不關閉 trigger），所以寫入順序遵守業務規則：
    寵物在收容所時建立移轉與收容期間的推薦 → 移轉接受後改飼主 → 飼主期間的推薦。
  * 推薦一律呼叫真正的推薦引擎（in-process：services.recommendation.create，帶 as_of 產生
    「過去某天」的推薦），飼料總結呼叫真正的總結服務；不隨機指定產品。
  * 只在資料庫還沒有合成資料時執行；要重產請先重建資料庫（init_db --reset → load_clean → seed_demo）。

MongoDB 事件寫進設定的資料庫（環境變數 MONGO_DB，預設 petfeed）；先刪掉同一個資料庫裡舊的合成事件。
建議壓力測試用獨立的資料庫：DATABASE_URL=…/petfeed_stress、MONGO_DB=petfeed_stress。

用法：
  python etl/gen_synthetic.py --profile stress --seed 115
  python etl/gen_synthetic.py --profile small  --seed 1      （小量，快速檢查用）
"""
import argparse
import bisect
import datetime as dt
import math
import os
import random
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import APP_DIR, CURATED_DIR, DATABASE_URL, read_json

EMAIL_DOMAIN = "synthetic.petfeed.test"
TZ = dt.timezone(dt.timedelta(hours=8))  # 臺灣沒有日光節約時間，固定 +08:00

PROFILES = {
    # 目標量見 SPEC §5.6；實際筆數會印在最後並寫進 docs/worklog/WP5.md
    "stress": dict(partner_shelters=20, staff=200, pending_staff=12, users=6000,
                   shelter_pets=30000, user_pets=20000, record_interval=(5, 15), adopt_ratio=0.45,
                   recs=24000, household_summaries=1900, shelter_summaries=100, events=320000, workers=8),
    "small": dict(partner_shelters=3, staff=9, pending_staff=2, users=60,
                  shelter_pets=150, user_pets=90, record_interval=(10, 30), adopt_ratio=0.45,
                  recs=150, household_summaries=12, shelter_summaries=3, events=3000, workers=4),
}

SURNAMES = "陳林黃張李王吳劉蔡楊許鄭謝洪郭邱曾廖賴徐周葉蘇莊呂江何蕭羅高潘簡朱鍾彭游詹胡施沈余盧梁趙顏柯翁魏孫戴"
GIVEN = "怡君雅婷家豪志明淑芬建宏美玲俊傑宗翰佳穎冠宇欣怡承恩品妤柏翰思妤宇軒子晴偉倫惠如育誠詩涵哲瑋筱涵"
PET_NAMES = ["小白", "小黑", "Lucky", "Momo", "旺財", "豆豆", "奶茶", "布丁", "咪咪", "球球", "可樂", "皮皮", "花花",
             "Coco", "Lucy", "麻糬", "饅頭", "黑糖", "阿福", "妞妞", "毛毛", "胖胖", "QQ", "Bella", "Max", "小橘",
             "虎斑", "雪球", "嘟嘟", "芝麻", "湯圓", "米漿", "Kiki", "Lulu", "大福", "樂樂", "Toby", "小花", "阿金", "黑輪"]
OTHER_FOODS = ["其他品牌乾糧", "其他品牌濕糧", "自製鮮食", "收容所大包裝飼料", "處方飼料（獸醫開立）", "其他品牌幼犬貓糧"]
RECORD_NOTES = ["精神良好", "食慾普通", "換糧中，觀察糞便", "剛洗完澡", "回診後記錄", "活動量比平常多",
                "天氣熱，喝水量增加", "毛色有光澤", "有點挑食", "排便正常"]
FEEDBACK_COMMENTS = ["吃得很開心", "前幾天不太吃，後來習慣了", "便便比較成形", "顆粒大小剛好", "會挑著吃",
                     "吃完會吐", "毛色變好了", "價格有點高", "很快就吃完", "混舊飼料才肯吃"]

# 犬的成年體型（官網類別）與成犬體重範圍（kg）；品種沒有列出的（米克斯、其他）依權重抽
BREED_SIZE = {
    "chihuahua": "XSMALL", "yorkshire_terrier": "XSMALL", "pomeranian": "XSMALL", "maltese": "XSMALL",
    "poodle": "SMALL", "shih_tzu": "SMALL", "dachshund": "SMALL", "bichon_frise": "SMALL", "pug": "SMALL",
    "jack_russell_terrier": "SMALL", "miniature_schnauzer": "SMALL", "west_highland_white_terrier": "SMALL",
    "french_bulldog": "SMALL", "beagle": "MEDIUM", "shiba": "MEDIUM", "welsh_corgi": "MEDIUM", "bulldog": "MEDIUM",
    "american_bully": "MEDIUM", "pit_bull": "MEDIUM", "husky": "MEDIUM", "golden_retriever": "LARGE",
    "labrador_retriever": "LARGE", "german_shepherd": "LARGE", "dogo_argentino": "LARGE", "mastiff": "GIANT",
}
SIZE_WEIGHT_KG = {"XSMALL": (2.0, 3.9), "SMALL": (4.5, 9.5), "MEDIUM": (11, 24), "LARGE": (26, 42), "GIANT": (46, 65)}
MIXED_SIZE = [("XSMALL", 5), ("SMALL", 30), ("MEDIUM", 50), ("LARGE", 14), ("GIANT", 1)]
CAT_ADJUST = {"ragdoll": 1.2, "british_shorthair": 0.8, "british_longhair": 0.8, "siamese": -0.5, "bengal": 0.4}

# 特殊需求與健康狀況的盛行率（相對權重；合成資料，只求分布合理）
CONDITION_WEIGHT = {
    "weight_management": 20, "digestive_support": 18, "skin_and_coat_support": 16, "urinary_support": 9,
    "hairballs": 10, "oral_dental_hygiene": 8, "appetite_stimulation": 6, "tendency_to_beg_for_food": 6,
    "pregnant": 3, "allergy_poultry": 5, "allergy_beef": 4, "allergy_fish": 2, "allergy_dairy": 2,
    "allergy_wheat": 3, "allergy_soy": 1.5, "allergy_corn": 1.5, "allergy_egg": 1, "allergy_pork": 1,
    "kidney_disease": 1.2, "diabetes": 0.6, "heart_disease": 0.6, "liver_disease": 0.4, "hyperthyroidism": 0.4,
    "cancer": 0.3, "pancreatitis": 0.4, "urinary_obstruction": 0.4,
}
CAT_ONLY = {"hairballs", "hyperthyroidism"}


# ================================================================ 小工具

def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def weighted(rng, pairs):
    """pairs: [(值, 權重)]"""
    total = sum(w for _, w in pairs)
    x = rng.random() * total
    for value, w in pairs:
        x -= w
        if x <= 0:
            return value
    return pairs[-1][0]


class Picker:
    """固定的加權抽樣表（累積權重 + 二分搜尋），大量抽樣時比 weighted() 快。"""

    def __init__(self, pairs):
        self.values = [v for v, _ in pairs]
        acc, self.cum = 0.0, []
        for _, w in pairs:
            acc += w
            self.cum.append(acc)

    def pick(self, rng):
        return self.values[bisect.bisect_left(self.cum, rng.random() * self.cum[-1])]


class Zipf:
    """長尾分布：第 k 名被抽中的機率 ∝ 1 / k^s。"""

    def __init__(self, items, s=1.1):
        self.items = list(items)
        acc, self.cum = 0.0, []
        for k in range(1, len(self.items) + 1):
            acc += 1 / k ** s
            self.cum.append(acc)

    def pick(self, rng):
        return self.items[bisect.bisect_left(self.cum, rng.random() * self.cum[-1])]


def months_between(birth: dt.date, day: dt.date) -> int:
    m = (day.year - birth.year) * 12 + day.month - birth.month
    return m - (1 if day.day < birth.day else 0)


def rand_time(rng, start: dt.datetime, end: dt.datetime) -> dt.datetime:
    span = max(1, int((end - start).total_seconds()))
    return start + dt.timedelta(seconds=rng.randrange(span))


def daytime(rng, day: dt.datetime) -> dt.datetime:
    """把時間放到當天 7–23 點（人記錄體重、看網站的時間）。"""
    return day.replace(hour=rng.randrange(7, 23), minute=rng.randrange(60), second=rng.randrange(60), microsecond=0)


def copy_rows(conn, table, columns, rows):
    with conn.cursor() as cur:
        with cur.copy(f"COPY {table} ({', '.join(columns)}) FROM STDIN") as cp:
            n = 0
            for row in rows:
                cp.write_row(row)
                n += 1
    return n


def next_id(conn, table, column):
    return conn.execute(f"SELECT COALESCE(max({column}), 0) + 1 FROM {table}").fetchone()[0]


def sync_sequence(conn, table, column):
    conn.execute(f"SELECT setval(pg_get_serial_sequence('{table}', '{column}'),"
                 f" (SELECT COALESCE(max({column}), 1) FROM {table}))")


# ================================================================ 讀取起點資料

def load_world(conn):
    from psycopg.rows import dict_row
    q = conn.cursor(row_factory=dict_row)
    w = {}
    w["shelters"] = q.execute(
        """SELECT s.shelter_id, s.shelter_name, s.partner_status,
                  (SELECT count(*) FROM shelter_animal a WHERE a.shelter_id = s.shelter_id) AS animals
             FROM shelter s ORDER BY s.shelter_id""").fetchall()
    w["breeds"] = q.execute("SELECT breed_id, breed_code, species FROM breed ORDER BY breed_id").fetchall()
    w["conditions"] = {r["condition_code"]: r for r in q.execute(
        "SELECT condition_code, condition_id, category, vet_referral FROM condition").fetchall()}
    w["products"] = conn.execute(
        """SELECT p.product_id, p.species, p.category, p.age_min_month, p.age_max_month, p.neutered_target,
                  p.kcal_per_kg::float,
                  COALESCE((SELECT array_agg(breed_id) FROM product_breed b WHERE b.product_id = p.product_id), '{}'),
                  COALESCE((SELECT array_agg(c.condition_code) FROM product_condition pc
                              JOIN condition c USING (condition_id) WHERE pc.product_id = p.product_id), '{}')
             FROM product p WHERE p.status = 'ON_SALE' ORDER BY p.product_id""").fetchall()
    w["admin_id"] = conn.execute(
        "SELECT min(account_id) FROM account WHERE role = 'ADMIN' AND status = 'ACTIVE'").fetchone()[0]
    w["animals"] = q.execute(
        """SELECT a.animal_id, a.shelter_id, a.kind, a.sex, a.age, a.sterilization, a.open_date
             FROM shelter_animal a
            WHERE a.kind IN ('狗', '貓')
              AND NOT EXISTS (SELECT 1 FROM pet p WHERE p.source_animal_id = a.animal_id)
            ORDER BY a.animal_id""").fetchall()
    return w


# ================================================================ 產生器

class Generator:
    def __init__(self, conn, profile, seed, anchor):
        self.conn = conn
        self.cfg = PROFILES[profile]
        self.rng = random.Random(seed)
        self.seed = seed
        self.anchor = anchor  # 基準時間：所有歷史資料都在這之前
        self.start = anchor - dt.timedelta(days=730)
        self.world = load_world(conn)
        self.counts = {}

    # ------------------------------------------------------------ 帳號與合作收容所

    def accounts(self):
        rng, cfg, conn = self.rng, self.cfg, self.conn
        from argon2 import PasswordHasher
        password_hash = PasswordHasher().hash(read_json(CURATED_DIR / "demo_accounts.json")["password"])

        shelters = sorted(self.world["shelters"], key=lambda s: (-s["animals"], s["shelter_id"]))
        partners = [s for s in shelters if s["partner_status"] == "APPROVED"]
        for s in shelters:
            if len(partners) >= cfg["partner_shelters"]:
                break
            if s["partner_status"] == "NONE":
                partners.append(s)
        new_partner_ids = [s["shelter_id"] for s in partners if s["partner_status"] != "APPROVED"]
        others = [s for s in shelters if s not in partners and s["partner_status"] == "NONE"]
        self.partner_ids = [s["shelter_id"] for s in partners]

        account_id = next_id(conn, "account", "account_id")
        rows, self.users, self.staff = [], [], {sid: [] for sid in self.partner_ids}
        self.user_created = {}

        def name():
            return rng.choice(SURNAMES) + "".join(rng.sample(GIVEN, 2))

        for i in range(cfg["users"]):
            created = rand_time(rng, self.start - dt.timedelta(days=10), self.anchor - dt.timedelta(days=20))
            rows.append((account_id, None, name(), f"user{i + 1:05d}@{EMAIL_DOMAIN}", password_hash,
                         f"09{rng.randrange(10 ** 8):08d}" if rng.random() < 0.6 else None, "USER", "ACTIVE", created))
            self.users.append(account_id)
            self.user_created[account_id] = created
            account_id += 1
        self.users.sort(key=lambda a: self.user_created[a])
        self.user_created_sorted = [self.user_created[a] for a in self.users]

        staff_rows = []
        for i in range(cfg["staff"]):
            sid = self.partner_ids[i % len(self.partner_ids)]
            created = rand_time(rng, self.start - dt.timedelta(days=60), self.start)
            rows.append((account_id, sid, name(), f"staff{i + 1:04d}@{EMAIL_DOMAIN}", password_hash, None,
                         "STAFF", "ACTIVE", created))
            self.staff[sid].append(account_id)
            staff_rows.append((account_id, sid, created))
            account_id += 1
        pending = []
        for i in range(cfg["pending_staff"]):
            if not others:
                break
            sid = others[i % len(others)]["shelter_id"]
            created = rand_time(rng, self.anchor - dt.timedelta(days=30), self.anchor - dt.timedelta(days=1))
            rows.append((account_id, sid, name(), f"staff-pending{i + 1:03d}@{EMAIL_DOMAIN}", password_hash, None,
                         "STAFF", "PENDING", created))
            pending.append((account_id, sid, created))
            account_id += 1

        copy_rows(conn, "account", ["account_id", "shelter_id", "name", "email", "password_hash", "phone", "role",
                                    "status", "created_at"], rows)
        sync_sequence(conn, "account", "account_id")

        # 新的合作收容所：第一位員工的申請由管理者核准（trigger 檢查申請人是該所員工、審核人是管理者）
        conn.execute("UPDATE shelter SET partner_status = 'APPROVED' WHERE shelter_id = ANY(%s)", (new_partner_ids,))
        first_staff = {}
        for aid, sid, created in staff_rows:
            first_staff.setdefault(sid, (aid, created))
        for sid in new_partner_ids:
            aid, created = first_staff[sid]
            conn.execute(
                "INSERT INTO shelter_application (shelter_id, applicant_id, submitted_at, proof_url, reviewer_id,"
                " reviewed_at, result, review_note) VALUES (%s, %s, %s, %s, %s, %s, 'APPROVED', '合成資料：身分已確認')",
                (sid, aid, created + dt.timedelta(hours=2), "https://example.com/proof.pdf", self.world["admin_id"],
                 created + dt.timedelta(days=rng.randrange(1, 5))))
        for aid, sid, created in pending:
            conn.execute("INSERT INTO shelter_application (shelter_id, applicant_id, submitted_at, proof_url)"
                         " VALUES (%s, %s, %s, 'https://example.com/proof.pdf')", (sid, aid, created))
            conn.execute("UPDATE shelter SET partner_status = 'PENDING' WHERE shelter_id = %s AND partner_status = 'NONE'",
                         (sid,))
        self.counts["account"] = len(rows)
        log(f"帳號 {len(rows)}（飼主 {cfg['users']}、員工 {cfg['staff']}、待審核員工 {len(pending)}），"
            f"合作收容所 {len(self.partner_ids)}")

    def adopter_before(self, when):
        """抽一位在 when 之前已註冊的飼主（活躍程度長尾：少數飼主領養多隻）。"""
        k = bisect.bisect_left(self.user_created_sorted, when - dt.timedelta(days=1))
        if k == 0:
            return None
        return self.users[min(k - 1, int(k * (self.rng.random() ** 1.6)))]

    # ------------------------------------------------------------ 寵物

    def _breed(self, species):
        breeds = [b for b in self.world["breeds"] if b["species"] == species]
        mixed = next(b for b in breeds if b["breed_code"].startswith("mixed"))
        if self.rng.random() < 0.6:
            return mixed
        return self.rng.choice([b for b in breeds if not b["breed_code"].startswith(("mixed", "other"))])

    def _body(self, species, breed_code, sex):
        """回傳（成年後體型, 成年理想體重 kg）。"""
        rng = self.rng
        if species == "DOG":
            size = BREED_SIZE.get(breed_code) or weighted(rng, MIXED_SIZE)
            lo, hi = SIZE_WEIGHT_KG[size]
            return size, round(rng.uniform(lo, hi) * (1.06 if sex == "M" else 1.0), 1)
        kg = rng.uniform(3.2, 5.2) + (0.8 if sex == "M" else 0) + CAT_ADJUST.get(breed_code, 0)
        return None, round(kg, 1)

    def _age_at(self, rng):
        stage = weighted(rng, [("young", 33), ("adult", 55), ("senior", 12)])
        if stage == "young":
            return rng.randrange(2, 11)
        if stage == "adult":
            return rng.randrange(12, 120)
        return rng.randrange(120, 180)

    def pets(self):
        rng, cfg = self.rng, self.cfg
        animals_by_shelter = {}
        for a in self.world["animals"]:
            if a["shelter_id"] in self.partner_ids:
                animals_by_shelter.setdefault(a["shelter_id"], []).append(a)
        self.pets_ = []
        pet_id = next_id(self.conn, "pet", "pet_id")

        def make(kind, shelter_id, t0, owner_id=None, animal=None):
            nonlocal pet_id
            species = ("DOG" if animal["kind"] == "狗" else "CAT") if animal else weighted(rng, [("DOG", 55), ("CAT", 45)])
            breed = self._breed(species)
            sex = (animal["sex"] if animal and animal["sex"] in ("M", "F") else
                   weighted(rng, [("M", 49), ("F", 49), ("N", 2)]))
            if animal and animal["age"] == "CHILD":
                age_m = rng.randrange(2, 11)
            elif animal and animal["age"] == "ADULT":
                age_m = rng.randrange(12, 110)
            else:
                age_m = self._age_at(rng)
            birth = (t0 - dt.timedelta(days=int(age_m * 30.44) + rng.randrange(0, 25))).date()
            size, ideal = self._body(species, breed["breed_code"], sex)
            young = age_m < 12
            if animal and animal["sterilization"] in ("T", "F"):
                neutered = animal["sterilization"]
            elif young:
                neutered = weighted(rng, [("F", 80), ("T", 5), ("N", 15)])
            else:
                neutered = weighted(rng, [("T", 65), ("F", 25), ("N", 10)])
            env_w = [("INDOOR", 80), ("OUTDOOR", 5), (None, 15)] if species == "CAT" else \
                [("INDOOR", 40), ("OUTDOOR", 40), (None, 20)]
            pet = {
                "pet_id": pet_id, "kind": kind, "species": species, "breed_id": breed["breed_id"],
                "breed_code": breed["breed_code"], "sex": sex, "birth": birth, "birth_estimated": kind == "shelter",
                "neutered": neutered, "activity": weighted(rng, [("LOW", 25), ("MEDIUM", 55), ("HIGH", 20)]),
                # 未滿一歲的犬一定填體型（否則無法推薦）；成犬約八成有填
                "adult_size": size if species == "DOG" and (young or rng.random() < 0.8) else None,
                "expected": ideal if young and rng.random() < 0.5 else None,
                "environment": weighted(rng, env_w), "ideal": ideal, "t0": t0, "shelter_id": shelter_id,
                "owner_id": owner_id, "animal_id": animal["animal_id"] if animal else None,
                "name": rng.choice(PET_NAMES), "status": "ACTIVE", "end": self.anchor,
                # 成犬（貓）期的體重漂移：每年 ±（體重管理需求的寵物多半偏重）
                "drift": rng.gauss(0.0, 0.05), "tau": {"XSMALL": 2.8, "SMALL": 3.0, "MEDIUM": 3.8, "LARGE": 4.8,
                                                       "GIANT": 5.5}.get(size, 3.2),
            }
            pet_id += 1
            self.pets_.append(pet)
            return pet

        # 收容所寵物：員工建檔。約四成五在觀察期間被領養（之後由飼主照顧）
        for i in range(cfg["shelter_pets"]):
            sid = self.partner_ids[min(len(self.partner_ids) - 1, int(len(self.partner_ids) * rng.random() ** 1.3))]
            t0 = rand_time(rng, self.start, self.anchor - dt.timedelta(days=20))
            pet = make("shelter", sid, t0)
            stay = max(14, int(rng.lognormvariate(math.log(55), 0.6)))
            adopt_at = daytime(rng, t0 + dt.timedelta(days=stay))
            if rng.random() < cfg["adopt_ratio"] * 1.6 and adopt_at < self.anchor - dt.timedelta(days=3):
                adopter = self.adopter_before(adopt_at)
                if adopter:
                    pet["adopted_at"], pet["adopter"] = adopt_at, adopter
        # 沒有被領養的寵物，部分連結到該收容所真實的政府資料動物（動物目前都是開放認養中）
        for sid, animals in animals_by_shelter.items():
            stay = [p for p in self.pets_ if p["shelter_id"] == sid and "adopted_at" not in p]
            rng.shuffle(animals)
            for pet, animal in zip(stay, animals):
                if rng.random() < 0.7:
                    species = "DOG" if animal["kind"] == "狗" else "CAT"
                    if species != pet["species"]:
                        breed = self._breed(species)
                        pet.update(species=species, breed_id=breed["breed_id"], breed_code=breed["breed_code"])
                        pet["adult_size"], pet["ideal"] = self._body(species, breed["breed_code"], pet["sex"])
                        pet["expected"] = None
                        if species == "CAT":
                            pet["adult_size"] = None
                        elif pet["adult_size"] is None:
                            pet["adult_size"] = BREED_SIZE.get(breed["breed_code"], "MEDIUM")
                    pet["animal_id"] = animal["animal_id"]
                    if animal["sterilization"] in ("T", "F"):
                        pet["neutered"] = animal["sterilization"]
                    if animal["sex"] in ("M", "F"):
                        pet["sex"] = animal["sex"]
        # 飼主自己建檔的寵物
        for i in range(cfg["user_pets"]):
            owner = self.users[min(len(self.users) - 1, int(len(self.users) * rng.random()))]
            t0 = rand_time(rng, max(self.start, self.user_created[owner]), self.anchor - dt.timedelta(days=10))
            make("user", None, t0, owner_id=owner)
        # 少數老年寵物在期間內過世：紀錄停在過世當天
        for pet in self.pets_:
            age_now = months_between(pet["birth"], self.anchor.date())
            if age_now > 130 and rng.random() < 0.08 and "adopted_at" not in pet:
                death = rand_time(rng, pet["t0"] + dt.timedelta(days=30), self.anchor) if \
                    pet["t0"] < self.anchor - dt.timedelta(days=40) else None
                if death:
                    pet["status"], pet["end"] = "DECEASED", death

        rows = []
        for p in self.pets_:
            # 夾住預期成年體重以符合體型範圍（服務層的檢查）
            if p["expected"] is not None and p["adult_size"]:
                lo, hi = SIZE_WEIGHT_KG[p["adult_size"]]
                p["expected"] = round(min(max(p["expected"], lo), hi), 1)
            rows.append((p["pet_id"], p["breed_id"], p["owner_id"], p["shelter_id"], p["animal_id"], p["name"], p["sex"],
                         p["birth"], p["birth_estimated"], p["neutered"], p["activity"], p["adult_size"],
                         p["expected"], p["environment"], "ACTIVE", p["t0"]))
        copy_rows(self.conn, "pet", ["pet_id", "breed_id", "owner_id", "shelter_id", "source_animal_id", "pet_name",
                                     "sex", "birth_date", "birth_estimated", "neutered", "activity_level", "adult_size",
                                     "expected_adult_weight_kg", "environment", "status", "created_at"], rows)
        sync_sequence(self.conn, "pet", "pet_id")
        self.counts["pet"] = len(rows)
        adopted = sum(1 for p in self.pets_ if "adopted_at" in p)
        log(f"寵物 {len(rows)}（收容所建檔 {cfg['shelter_pets']}，其中 {adopted} 隻之後被領養；飼主建檔 {cfg['user_pets']}）")

    def caretaker(self, pet, when):
        """某時間點負責記錄的人：收容期間是該所員工，領養後（或飼主建檔）是飼主。"""
        if pet["kind"] == "shelter" and ("adopted_at" not in pet or when < pet["adopted_at"]):
            return self.rng.choice(self.staff[pet["shelter_id"]])
        return pet.get("adopter") or pet["owner_id"]

    # ------------------------------------------------------------ 健康狀況

    def conditions(self):
        rng, conds = self.rng, self.world["conditions"]
        rows = []
        for p in self.pets_:
            n = weighted(rng, [(0, 35), (1, 30), (2, 20), (3, 15)])
            pool = [(code, w) for code, w in CONDITION_WEIGHT.items() if code in conds
                    and not (code in CAT_ONLY and p["species"] != "CAT")
                    and not (code == "pregnant" and (p["sex"] != "F" or p["neutered"] == "T"
                                                     or months_between(p["birth"], p["t0"].date()) < 10))
                    and not (code == "urinary_obstruction" and p["species"] != "CAT")]
            chosen = set()
            while len(chosen) < n and len(chosen) < len(pool):
                chosen.add(weighted(rng, pool))
            p["conditions"] = {}
            for code in sorted(chosen):
                since = rand_time(rng, p["t0"] - dt.timedelta(days=60), min(p["end"], self.anchor)).date()
                since = max(since, p["birth"])
                status = "RESOLVED" if rng.random() < (0.5 if code == "pregnant" else 0.18) else "ACTIVE"
                p["conditions"][code] = (since, status)
                rows.append((p["pet_id"], conds[code]["condition_id"], since, status, None))
            if "weight_management" in p["conditions"]:
                p["drift"] = abs(p["drift"]) + 0.06
        copy_rows(self.conn, "pet_condition", ["pet_id", "condition_id", "since_date", "status", "note"], rows)
        self.counts["pet_condition"] = len(rows)
        log(f"健康狀況 {len(rows)}")

    # ------------------------------------------------------------ 體重與觀察紀錄（最大的表）

    @staticmethod
    def growth(p, when):
        """理想體重的成長曲線：幼年快速成長，約一歲後趨於成年體重。"""
        age_m = max(0.0, (when.date() - p["birth"]).days / 30.44)
        return p["ideal"] * (1 - 0.85 * math.exp(-age_m / p["tau"]))

    def weight_at(self, p, when, noise=True):
        w = self.growth(p, when)
        if (when.date() - p["birth"]).days > 365:  # 成年後依個體漂移（每年約 drift 比例，體重管理需求者偏重）
            w *= 1 + p["drift"] * (when - p["t0"]).days / 365.0
        if noise:
            w *= 1 + self.rng.gauss(0, 0.012)
        return max(0.3, round(w, 2))

    def records(self):
        rng, cfg = self.rng, self.cfg
        lo, hi = cfg["record_interval"]
        columns = ["pet_id", "recorded_at", "recorded_by", "weight_kg", "bcs", "appetite", "stool", "activity", "note"]

        def rows():
            total = 0
            for p in self.pets_:
                end = min(p["end"], self.anchor - dt.timedelta(hours=1))
                interval = rng.uniform(lo, hi)
                days = max(1.0, (end - p["t0"]).total_seconds() / 86400)
                n = max(4, int(days / interval))
                first = p["t0"].replace(microsecond=0)
                times = sorted({daytime(rng, rand_time(rng, p["t0"], end)) for _ in range(n - 1)} - {first})
                times = [first] + [t for t in times if t > first]
                p["record_times"] = times
                digest = "digestive_support" in p.get("conditions", {})
                for k, t in enumerate(times):
                    has_weight = k == 0 or rng.random() < 0.8
                    w = self.weight_at(p, t) if has_weight else None
                    bcs = None
                    if w is not None and rng.random() < 0.4:
                        ratio = w / self.growth(p, t)
                        bcs = "OVER" if ratio > 1.1 else "UNDER" if ratio < 0.9 else "IDEAL"
                    appetite = min(5, max(1, round(rng.gauss(4.1, 0.8)))) if rng.random() < 0.6 else None
                    stool = min(5, max(1, round(rng.gauss(3.6 if digest else 4.0, 0.9)))) if rng.random() < 0.5 else None
                    yield (p["pet_id"], t, self.caretaker(p, t), w, bcs, appetite, stool,
                           rng.choice(["LOW", "MEDIUM", "HIGH"]) if rng.random() < 0.2 else None,
                           rng.choice(RECORD_NOTES) if rng.random() < 0.06 else None)
                    total += 1
            self.counts["pet_record"] = total

        copy_rows(self.conn, "pet_record", columns, rows())
        log(f"體重與觀察紀錄 {self.counts['pet_record']}")

    # ------------------------------------------------------------ 飲食

    def _products_for(self, p, when):
        age = months_between(p["birth"], when.date())
        out = []
        for row in self.world["products"]:
            pid, species, category, amin, amax, neut, kcal, breeds, needs = row
            if species != p["species"] or amin > age or (amax is not None and amax < age):
                continue
            if neut == "NEUTERED" and p["neutered"] != "T":
                continue
            if breeds and p["breed_id"] not in breeds:
                continue
            out.append(row)
        return out

    def _grams(self, p, when, kcal):
        w = self.weight_at(p, when, noise=False)
        factor = 2.0 if months_between(p["birth"], when.date()) < 12 else 1.5
        return round(70 * w ** 0.75 * factor / (kcal or 3600) * 1000, 1)

    def initial_diets(self):
        rng = self.rng
        popularity = {}
        order = [r[0] for r in self.world["products"]]
        rng.shuffle(order)
        for rank, pid in enumerate(order, start=1):
            popularity[pid] = 1 / rank ** 0.6
        self.popularity = popularity
        self.diets = []
        for p in self.pets_:
            options = self._products_for(p, p["t0"])
            if options and rng.random() < 0.8:
                row = max(options, key=lambda r: popularity[r[0]] * rng.random())
                diet = {"pet": p, "product_id": row[0], "food_name": None, "start": p["t0"].date(),
                        "grams": self._grams(p, p["t0"], row[6]), "by": self.caretaker(p, p["t0"])}
            else:
                diet = {"pet": p, "product_id": None, "food_name": rng.choice(OTHER_FOODS), "start": p["t0"].date(),
                        "grams": self._grams(p, p["t0"], None), "by": self.caretaker(p, p["t0"])}
            p["diets"] = [diet]
            self.diets.append(diet)
        self._write_diets(self.diets)
        log(f"初始飲食 {len(self.diets)}")

    def _write_diets(self, diets):
        diet_id = next_id(self.conn, "diet_record", "diet_id")
        rows = []
        for d in diets:
            d["diet_id"] = diet_id
            rows.append((diet_id, d["pet"]["pet_id"], d["product_id"], d["by"], d["food_name"], d["start"],
                         d.get("end"), d["grams"], None))
            diet_id += 1
        copy_rows(self.conn, "diet_record", ["diet_id", "pet_id", "product_id", "recorded_by", "food_name",
                                             "start_date", "end_date", "daily_grams", "note"], rows)
        sync_sequence(self.conn, "diet_record", "diet_id")

    # ------------------------------------------------------------ 領養移轉

    def transfers(self):
        rng = self.rng
        rows = []
        transfer_id = next_id(self.conn, "adoption_transfer", "transfer_id")

        def add(p, created, status, responded, adopter):
            nonlocal transfer_id
            staff = rng.choice(self.staff[p["shelter_id"]])
            rows.append((transfer_id, p["pet_id"], p["shelter_id"], staff, adopter, created, status, responded))
            transfer_id += 1

        for p in self.pets_:
            if p["kind"] != "shelter":
                continue
            if "adopted_at" in p:
                if rng.random() < 0.22:  # 之前有一次沒成功的移轉
                    created = rand_time(rng, p["t0"] + dt.timedelta(days=3), p["adopted_at"] - dt.timedelta(days=4))
                    other = self.adopter_before(created) or p["adopter"]
                    status = weighted(rng, [("REJECTED", 55), ("CANCELLED", 45)])
                    add(p, created, status, created + dt.timedelta(hours=rng.randrange(2, 72)), other)
                created = p["adopted_at"] - dt.timedelta(hours=rng.randrange(4, 96))
                add(p, created, "ACCEPTED", p["adopted_at"], p["adopter"])
            elif p["status"] == "ACTIVE":
                if rng.random() < 0.10 and p["t0"] < self.anchor - dt.timedelta(days=10):
                    created = rand_time(rng, p["t0"] + dt.timedelta(days=3), self.anchor - dt.timedelta(days=4))
                    adopter = self.adopter_before(created)
                    if adopter:
                        add(p, created, weighted(rng, [("REJECTED", 55), ("CANCELLED", 45)]),
                            created + dt.timedelta(hours=rng.randrange(2, 72)), adopter)
                if rng.random() < 0.08:
                    created = rand_time(rng, self.anchor - dt.timedelta(days=10), self.anchor - dt.timedelta(hours=2))
                    adopter = self.adopter_before(created)
                    if adopter:
                        add(p, created, "PENDING", None, adopter)
        copy_rows(self.conn, "adoption_transfer", ["transfer_id", "pet_id", "shelter_id", "staff_id", "adopter_id",
                                                   "created_at", "status", "responded_at"], rows)
        sync_sequence(self.conn, "adoption_transfer", "transfer_id")
        self.counts["adoption_transfer"] = len(rows)
        log(f"領養移轉 {len(rows)}")

    def move_adopted(self):
        """移轉接受：寵物改由飼主照顧（與服務層 accept 相同的欄位變化）。"""
        pairs = [(p["adopter"], p["pet_id"]) for p in self.pets_ if "adopted_at" in p]
        with self.conn.cursor() as cur:
            cur.executemany("UPDATE pet SET owner_id = %s, shelter_id = NULL WHERE pet_id = %s", pairs)
        for p in self.pets_:
            if "adopted_at" in p:
                p["owner_id"], p["shelter_id_before"] = p["adopter"], p["shelter_id"]

    # ------------------------------------------------------------ 推薦（真正的引擎）

    def plan_recommendations(self):
        """挑出（寵物, 時間, 發起人）：收容期間由員工、領養後或飼主建檔由飼主發起。"""
        rng, target = self.rng, self.cfg["recs"]
        shelter_phase, owner_phase = [], []
        for p in self.pets_:
            times = p.get("record_times") or []
            if len(times) < 2:
                continue
            first = times[0] + dt.timedelta(hours=1)
            end = min(p["end"], self.anchor) - dt.timedelta(hours=1)
            if p["kind"] == "shelter":
                shelter_end = min(p.get("adopted_at", end), end)
                if shelter_end > first and rng.random() < 0.45:
                    for _ in range(weighted(rng, [(1, 70), (2, 25), (3, 5)])):
                        shelter_phase.append((p, rand_time(rng, first, shelter_end), "STAFF"))
                if "adopted_at" in p and end > p["adopted_at"] + dt.timedelta(days=1) and rng.random() < 0.55:
                    for _ in range(weighted(rng, [(1, 60), (2, 30), (3, 10)])):
                        owner_phase.append((p, rand_time(rng, p["adopted_at"] + dt.timedelta(hours=6), end), "USER"))
            elif end > first and rng.random() < 0.5:
                for _ in range(weighted(rng, [(1, 55), (2, 30), (3, 15)])):
                    owner_phase.append((p, rand_time(rng, first, end), "USER"))
        total = len(shelter_phase) + len(owner_phase)
        if total > target:  # 依比例抽到目標量（保持兩個階段的比例）
            keep = target / total
            shelter_phase = [x for x in shelter_phase if rng.random() < keep]
            owner_phase = [x for x in owner_phase if rng.random() < keep]
        return shelter_phase, owner_phase

    def run_engine(self, plan):
        from app.services import recommendation as engine

        def account(p, role, when):
            if role == "STAFF":
                sid = p["shelter_id"]
                return {"account_id": self.rng_for(p, when).choice(self.staff[sid]), "role": "STAFF",
                        "status": "ACTIVE", "shelter_id": sid, "partner_status": "APPROVED"}
            return {"account_id": p["owner_id"], "role": "USER", "status": "ACTIVE", "shelter_id": None}

        def one(job):
            p, when, role = job
            try:
                rec_id, _ = engine.create(account(p, role, when), p["pet_id"], use_llm=False, as_of=when)
                return p, when, rec_id, None
            except engine.DataRequired as exc:
                return p, when, None, exc.details["missing"]

        jobs = sorted(plan, key=lambda j: (j[0]["pet_id"], j[1]))
        out, done, started = [], 0, time.time()
        with ThreadPoolExecutor(self.cfg["workers"]) as ex:
            for result in ex.map(one, jobs, chunksize=16):
                out.append(result)
                done += 1
                if done % 2000 == 0:
                    log(f"  推薦 {done}/{len(jobs)}（{done / (time.time() - started):.0f} 筆/秒）")
        return out

    def rng_for(self, p, when):
        """多執行緒下仍可重現的亂數（依寵物與時間決定）。"""
        return random.Random(f"{self.seed}-{p['pet_id']}-{when.isoformat()}")

    def recommendations(self):
        from app.db import pool
        if pool.closed:
            pool.open()
        self.conn.commit()  # 讓引擎的連線看得到目前為止寫入的資料
        shelter_phase, owner_phase = self.plan_recommendations()
        log(f"推薦：收容期間 {len(shelter_phase)}、飼主期間 {len(owner_phase)}（呼叫推薦引擎）")
        results = self.run_engine(shelter_phase)
        self.move_adopted()
        self.conn.commit()
        results += self.run_engine(owner_phase)
        self.rec_results = [r for r in results if r[2] is not None]
        skipped = len(results) - len(self.rec_results)
        log(f"推薦完成 {len(self.rec_results)}（資料不足略過 {skipped}）")

    # ------------------------------------------------------------ 換糧（依推薦）與回饋

    def diet_switches(self):
        rng, conn = self.rng, self.conn
        rec_ids = [r[2] for r in self.rec_results]
        items = {}
        for rec_id, product_id, rank_no, grams in conn.execute(
                "SELECT rec_id, product_id, rank_no, daily_grams FROM recommendation_item WHERE rec_id = ANY(%s)"
                " ORDER BY rec_id, rank_no", (rec_ids,)):
            items.setdefault(rec_id, []).append((product_id, rank_no, grams))
        events = []  # (pet, 開始日, product_id, grams, 來源)
        for p, when, rec_id, _ in sorted(self.rec_results, key=lambda r: (r[0]["pet_id"], r[1])):
            options = items.get(rec_id)
            if options and rng.random() < 0.32:  # 約三成照推薦換糧（第一名最常被採用）
                product_id, _, grams = weighted(rng, [(o, w) for o, w in zip(options, (60, 25, 15))])
                start = when + dt.timedelta(days=rng.randrange(1, 15))
                events.append((p, start, product_id, float(grams), "rec"))
        for p in self.pets_:  # 沒有參考推薦的換糧
            for _ in range(weighted(rng, [(0, 45), (1, 40), (2, 15)])):
                if p["end"] - p["t0"] < dt.timedelta(days=30):
                    break
                when = rand_time(rng, p["t0"] + dt.timedelta(days=20), p["end"] - dt.timedelta(days=1))
                options = self._products_for(p, when)
                if options and rng.random() < 0.85:
                    row = max(options, key=lambda r: self.popularity[r[0]] * rng.random())
                    events.append((p, when, row[0], self._grams(p, when, row[6]), "self"))
                else:
                    events.append((p, when, None, self._grams(p, when, None), "self"))
        new = []
        ends = []  # (diet_id, end_date)
        for p, start, product_id, grams, source in sorted(events, key=lambda e: (e[0]["pet_id"], e[1])):
            start_d = start.date()
            current = p["diets"][-1]
            if start >= min(p["end"], self.anchor) or start_d <= current["start"] or product_id == current["product_id"]:
                continue
            current["end"] = start_d
            if "diet_id" in current:
                ends.append((start_d, current["diet_id"]))
            diet = {"pet": p, "product_id": product_id, "food_name": None if product_id else rng.choice(OTHER_FOODS),
                    "start": start_d, "grams": grams, "by": self.caretaker(p, start), "source": source}
            p["diets"].append(diet)
            new.append(diet)
        with conn.cursor() as cur:
            cur.executemany("UPDATE diet_record SET end_date = %s WHERE diet_id = %s", ends)
        # 新的飲食紀錄：之後還有下一段的要先帶 end_date
        self._write_diets(new)
        for p in self.pets_:  # 過世的寵物，最後一段飲食在過世當天結束
            last = p["diets"][-1]
            if p["status"] == "DECEASED" and last.get("end") is None:
                last["end"] = max(last["start"], p["end"].date())
                conn.execute("UPDATE diet_record SET end_date = %s WHERE diet_id = %s", (last["end"], last["diet_id"]))
        self.counts["diet_record"] = len(self.diets) + len(new)
        log(f"換糧 {len(new)}（其中依推薦 {sum(1 for d in new if d['source'] == 'rec')}）；飲食紀錄共 {self.counts['diet_record']}")

    def feedback(self):
        rng = self.rng
        quality = {pid: rng.gauss(3.7, 0.45) for pid in self.popularity}
        needs = {r[0]: set(r[8]) for r in self.world["products"]}
        rows, feedback_id = [], next_id(self.conn, "feedback", "feedback_id")
        for p in self.pets_:
            active = {c for c, (_, status) in p.get("conditions", {}).items() if status == "ACTIVE"}
            for d in p["diets"]:
                if d["product_id"] is None:
                    continue
                start = d["start"] + dt.timedelta(days=3)
                end = d.get("end") or min(p["end"], self.anchor).date()
                if end <= start:
                    continue
                for _ in range(weighted(rng, [(0, 15), (1, 35), (2, 30), (3, 20)])):
                    score = quality[d["product_id"]] + rng.gauss(0, 0.85)
                    score += 0.45 if active & needs.get(d["product_id"], set()) else 0
                    score += 0.25 if d.get("source") == "rec" else 0
                    day = start + dt.timedelta(days=rng.randrange((end - start).days + 1))
                    rows.append((feedback_id, p["pet_id"], d["product_id"], day, min(5, max(1, round(score))),
                                 rng.choice(FEEDBACK_COMMENTS) if rng.random() < 0.25 else None))
                    feedback_id += 1
        copy_rows(self.conn, "feedback", ["feedback_id", "pet_id", "product_id", "feedback_date", "acceptance",
                                          "comment"], rows)
        sync_sequence(self.conn, "feedback", "feedback_id")
        self.counts["feedback"] = len(rows)
        log(f"回饋 {len(rows)}")

    def deceased(self):
        ids = [p["pet_id"] for p in self.pets_ if p["status"] == "DECEASED"]
        self.conn.execute("UPDATE pet SET status = 'DECEASED' WHERE pet_id = ANY(%s)", (ids,))
        log(f"過世寵物 {len(ids)}")

    # ------------------------------------------------------------ 飼料總結（真正的總結服務）

    def summaries(self):
        from app.services import summary as summary_service
        rng, cfg = self.rng, self.cfg
        self.conn.commit()
        owners = sorted({p["owner_id"] for p in self.pets_ if p["owner_id"] and p["status"] == "ACTIVE"})
        jobs = []
        for owner in rng.sample(owners, min(len(owners), cfg["household_summaries"])):
            jobs.append(({"account_id": owner, "role": "USER", "status": "ACTIVE", "shelter_id": None},
                         rng.choice([None, None, 1500, 3000, 6000])))
        for i in range(cfg["shelter_summaries"]):
            sid = self.partner_ids[i % len(self.partner_ids)]
            jobs.append(({"account_id": rng.choice(self.staff[sid]), "role": "STAFF", "status": "ACTIVE",
                          "shelter_id": sid, "partner_status": "APPROVED"},
                         rng.choice([None, 50000, 120000])))

        def one(job):
            account, budget = job
            return summary_service.create(account, budget)["summary_id"]

        started = time.time()
        first_wave, seen = [], set()
        for job in jobs:
            key = job[0].get("shelter_id") or ("owner", job[0]["account_id"])
            if key not in seen:
                seen.add(key)
                first_wave.append(job)
        second_wave = [j for j in jobs if j not in first_wave]
        with ThreadPoolExecutor(cfg["workers"]) as ex:
            ids = list(ex.map(one, first_wave))
            ids += list(ex.map(one, second_wave))
        log(f"飼料總結 {len(ids)}（{time.time() - started:.0f} 秒）")

    # ------------------------------------------------------------ MongoDB 行為事件

    def events(self):
        from app.config import settings
        from app.repositories import products as product_repo
        if not settings.mongo_url:
            log("未設定 MONGO_URL，略過行為事件")
            return
        from pymongo import MongoClient
        rng, conn = self.rng, self.conn
        client = MongoClient(settings.mongo_url, serverSelectionTimeoutMS=3000)
        col = client[settings.mongo_db]["events"]
        try:
            removed = col.delete_many({"synthetic": True}).deleted_count
        except Exception as exc:  # Mongo 沒開
            log(f"無法連線 MongoDB（{exc}），略過行為事件")
            return
        if removed:
            log(f"移除舊的合成事件 {removed}")

        # 搜尋條件組合：先用真正的目錄查詢算出結果數，事件的 result_count 才真實（零結果搜尋分析用）
        import psycopg
        from psycopg.rows import dict_row
        conds = self.world["conditions"]
        need_ids = [conds[c]["condition_id"] for c in CONDITION_WEIGHT if c in conds and conds[c]["category"] == "SPECIAL_NEED"]
        combos = []
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as dconn:
            for _ in range(400):
                f = {"species": weighted(rng, [("DOG", 55), ("CAT", 45)])}
                if rng.random() < 0.5:
                    f["category"] = weighted(rng, [("DRY", 70), ("WET", 28), ("MILK", 2)])
                if rng.random() < 0.4:
                    f["age_month"] = rng.choice([3, 6, 10, 18, 36, 84, 132, 160])
                if f["species"] == "DOG" and rng.random() < 0.35:
                    f["size"] = weighted(rng, [("XSMALL", 15), ("SMALL", 40), ("MEDIUM", 30), ("LARGE", 12), ("GIANT", 3)])
                if rng.random() < 0.15:
                    f["environment"] = "INDOOR"
                if rng.random() < 0.35:
                    f["condition_ids"] = sorted(rng.sample(need_ids, weighted(rng, [(1, 80), (2, 17), (3, 3)])))
                if rng.random() < 0.15:
                    f["exclude_allergens"] = sorted(rng.sample(["POULTRY", "BEEF", "FISH", "WHEAT", "CORN", "SOY"],
                                                               rng.choice([1, 1, 2])))
                if rng.random() < 0.25:
                    f["price_max"] = rng.choice([300, 500, 800, 1200, 2000])
                _, total = product_repo.search(dconn, limit=1, offset=0, **f)
                combos.append((f, total))
            animal_kinds = conn.execute("SELECT kind, count(*) FROM shelter_animal GROUP BY kind").fetchall()
            areas = [r[0] for r in conn.execute("SELECT area_id FROM area ORDER BY area_id")]
        combo_pick = Zipf(combos, s=0.9)
        product_pick = Zipf(sorted(self.popularity, key=lambda pid: -self.popularity[pid]), s=1.05)
        animals = [r[0] for r in conn.execute("SELECT animal_id FROM shelter_animal ORDER BY animal_id")]
        rng.shuffle(animals)
        animal_pick = Zipf(animals, s=0.8)
        user_pick = Zipf(self.users, s=0.7)
        staff_all = [a for ids in self.staff.values() for a in ids]

        # 推薦點擊：只取最近 180 天內的推薦；點擊率隨名次下降
        since = self.anchor - dt.timedelta(days=180)
        clicks = []
        for rec_id, pet_id, rec_time, requested_by, role, product_id, rank_no in conn.execute(
                """SELECT r.rec_id, r.pet_id, r.rec_time, r.requested_by, a.role, i.product_id, i.rank_no
                     FROM recommendation r JOIN recommendation_item i USING (rec_id)
                     JOIN account a ON a.account_id = r.requested_by
                    WHERE r.rec_time >= %s AND r.rec_time < %s ORDER BY r.rec_id, i.rank_no""", (since, self.anchor)):
            if rng.random() < {1: 0.38, 2: 0.21, 3: 0.12}.get(rank_no, 0.08):
                ts = rec_time + dt.timedelta(minutes=rng.randrange(1, 60 * 24 * 3))
                if ts < self.anchor:
                    clicks.append({"ts": ts, "account_id": requested_by, "role": role, "type": "rec_item_click",
                                   "payload": {"rec_id": rec_id, "product_id": product_id, "rank_no": rank_no,
                                               "pet_id": pet_id}})

        # 時間分布：晚上 8–10 點最多、週末較多、寒暑假前的考試季略增（使用者多為學生時的假設）
        hour_w = [1, 0.6, 0.3, 0.2, 0.2, 0.3, 0.7, 1.4, 2, 2.2, 2.3, 2.6, 3.2, 2.8, 2.4, 2.4, 2.6, 3, 3.8, 4.8,
                  5.6, 5.8, 4.4, 2.4]
        days = [since + dt.timedelta(days=i) for i in range(180)]
        day_w = []
        for d in days:
            w = 1.25 if d.weekday() >= 5 else 1.0
            if (d.month == 1 and d.day <= 20) or (d.month == 6 and d.day >= 5) or (d.month == 12 and d.day >= 8):
                w *= 1.3
            day_w.append(w)
        day_pick = Picker(list(zip(days, day_w)))
        hour_pick = Picker(list(enumerate(hour_w)))
        type_pick = Picker([("product_search", 30), ("product_view", 32), ("animal_search", 14), ("animal_view", 16)])

        def stamp():
            day = day_pick.pick(rng)
            return day.replace(hour=hour_pick.pick(rng), minute=rng.randrange(60), second=rng.randrange(60))

        def actor():
            r = rng.random()
            if r < 0.68:
                return user_pick.pick(rng), "USER"
            if r < 0.78 and staff_all:
                return rng.choice(staff_all), "STAFF"
            return None, "ANON"

        target = self.cfg["events"]
        docs = clicks[: int(target * 0.08)]
        while len(docs) < target:
            account_id, role = actor()
            kind = type_pick.pick(rng)
            if kind == "product_search":
                f, total = combo_pick.pick(rng)
                payload = {"filters": f, "result_count": total}
            elif kind == "product_view":
                payload = {"product_id": product_pick.pick(rng)}
            elif kind == "animal_search":
                f = {"kind": weighted(rng, [(k, n) for k, n in animal_kinds])}
                if rng.random() < 0.6:
                    f["area_id"] = rng.choice(areas)
                if rng.random() < 0.3:
                    f["age"] = rng.choice(["CHILD", "ADULT"])
                payload = {"filters": f}
            else:
                payload = {"animal_id": animal_pick.pick(rng)}
            docs.append({"ts": stamp(), "account_id": account_id, "role": role, "type": kind, "payload": payload})
        for d in docs:
            d["session_id"] = str(uuid.UUID(int=rng.getrandbits(128)))
            d["ts"] = d["ts"].astimezone(dt.timezone.utc)
            d["synthetic"] = True
        docs.sort(key=lambda d: d["ts"])
        for i in range(0, len(docs), 20000):
            col.insert_many(docs[i:i + 20000], ordered=False)
        self.counts["events"] = len(docs)
        log(f"MongoDB 行為事件 {len(docs)}（推薦點擊 {min(len(clicks), int(target * 0.08))}）")

    # ------------------------------------------------------------ 主流程

    def run(self):
        steps = [self.accounts, self.pets, self.conditions, self.records, self.initial_diets, self.transfers,
                 self.recommendations, self.diet_switches, self.feedback, self.deceased, self.summaries, self.events]
        for step in steps:
            step()
            self.conn.commit()
        self.conn.execute("ANALYZE")
        self.conn.commit()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile", choices=sorted(PROFILES), default="stress")
    parser.add_argument("--seed", type=int, default=115)
    parser.add_argument("--anchor", help="基準日（YYYY-MM-DD，預設今天）；所有歷史資料都在這天之前")
    args = parser.parse_args(argv)

    # 後端程式（推薦引擎、總結服務）使用同一個資料庫；合成資料一律用模板說明，不呼叫 LLM
    os.environ.setdefault("DATABASE_URL", DATABASE_URL)
    os.environ["ANTHROPIC_API_KEY"] = ""
    os.environ.setdefault("DB_POOL_MAX", str(PROFILES[args.profile]["workers"] + 2))
    sys.path.insert(0, str(APP_DIR / "backend"))

    anchor_day = dt.date.fromisoformat(args.anchor) if args.anchor else dt.datetime.now(TZ).date()
    anchor = dt.datetime.combine(anchor_day, dt.time(0, 0), tzinfo=TZ)
    started = time.time()
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        gen = generate(conn, args.profile, args.seed, anchor)
        rows = table_counts(conn)
    log(f"完成，共 {time.time() - started:.0f} 秒。資料表筆數（含示範資料）：")
    for name, n in rows:
        print(f"  {name:<26}{n:>10,}")
    if "events" in gen.counts:
        print(f"  {'MongoDB events（合成）':<24}{gen.counts['events']:>10,}")


def generate(conn, profile, seed, anchor):
    """檢查起點資料庫後產生合成資料（測試也直接呼叫這個函式）。"""
    if conn.execute("SELECT count(*) FROM product").fetchone()[0] == 0:
        sys.exit("資料庫還沒有產品資料：請先執行 init_db.py、load_clean.py、seed_demo.py。")
    if conn.execute("SELECT count(*) FROM account WHERE email LIKE %s", (f"%@{EMAIL_DOMAIN}",)).fetchone()[0]:
        sys.exit("資料庫已經有合成資料。要重新產生請先重建：init_db.py --reset → load_clean.py → seed_demo.py。")
    if conn.execute("SELECT count(*) FROM account WHERE role = 'ADMIN'").fetchone()[0] == 0:
        sys.exit("找不到管理者帳號：請先執行 seed_demo.py。")
    conn.execute("SET timezone = 'Asia/Taipei'")
    # 引擎的「份量交叉檢查差異過大」提示是給線上服務看的，產生大量資料時只會洗版
    import logging
    logging.getLogger("app.services.recommendation").setLevel(logging.ERROR)
    log(f"profile={profile} seed={seed} 基準日={anchor.date()}")
    gen = Generator(conn, profile, seed, anchor)
    gen.run()
    return gen


def table_counts(conn):
    tables = ["account", "pet", "pet_record", "pet_condition", "diet_record", "feedback", "adoption_transfer",
              "shelter_application", "recommendation", "recommendation_item", "recommendation_condition",
              "group_summary", "group_summary_pet"]
    return [(t, conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]) for t in tables]


if __name__ == "__main__":
    main()
