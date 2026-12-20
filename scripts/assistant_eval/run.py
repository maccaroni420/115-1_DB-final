"""AI 助理的小型評測（WP-AI §9.2）：18 句 × 每句 3 次，用真的 LLM 跑「理解 + 程式驗證」。

不碰資料庫、不碰 MongoDB：寵物與參考資料是下方固定的假資料（產品名稱為虛構，不含官網資料）。
需要 LLM 金鑰（.env 的 LLM_API_KEY；供應商見 LLM_PROVIDER）。不進 CI。

用法（在 repo 根目錄）：
    python -X utf8 scripts/assistant_eval/run.py            # 跑真的 LLM，結果寫進 docs/assistant_eval/results.md
    python -X utf8 scripts/assistant_eval/run.py --fake     # 用開發用假模型檢查腳本本身（只印出，不寫檔）
    python -X utf8 scripts/assistant_eval/run.py --runs 1 --only R1,D1

指標：操作正確率、關鍵欄位正確率、「應該不寫入卻產生提案」次數（目標 0）、輸出含禁用詞次數（目標 0）。
每句跑多次取多數決，並列出一致性（多數結果占幾次）。
"""
import argparse
import collections
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

CASES = Path(__file__).with_name("cases.jsonl")
OUTPUT = ROOT / "docs" / "assistant_eval" / "results.md"

CONDITIONS = [  # 與正式資料相同的 26 項代碼（id 依此順序）
    ("allergy_beef", "牛肉過敏", "ALLERGY", False), ("allergy_corn", "玉米過敏", "ALLERGY", False),
    ("allergy_dairy", "乳製品過敏", "ALLERGY", False), ("allergy_egg", "蛋過敏", "ALLERGY", False),
    ("allergy_fish", "魚類過敏", "ALLERGY", False), ("allergy_pork", "豬肉過敏", "ALLERGY", False),
    ("allergy_poultry", "家禽過敏", "ALLERGY", False), ("allergy_soy", "大豆過敏", "ALLERGY", False),
    ("allergy_wheat", "小麥過敏", "ALLERGY", False), ("cancer", "腫瘤或癌症", "HEALTH", True),
    ("diabetes", "糖尿病", "HEALTH", True), ("heart_disease", "心臟疾病", "HEALTH", True),
    ("hyperthyroidism", "甲狀腺功能亢進", "HEALTH", True), ("kidney_disease", "腎臟疾病", "HEALTH", True),
    ("liver_disease", "肝臟疾病", "HEALTH", True), ("pancreatitis", "胰臟炎", "HEALTH", True),
    ("urinary_obstruction", "泌尿道阻塞", "HEALTH", True), ("appetite_stimulation", "刺激食慾", "SPECIAL_NEED", False),
    ("digestive_support", "消化道呵護", "SPECIAL_NEED", False), ("hairballs", "毛球", "SPECIAL_NEED", False),
    ("oral_dental_hygiene", "口腔/牙齒衛生", "SPECIAL_NEED", False), ("pregnant", "懷孕", "SPECIAL_NEED", False),
    ("skin_and_coat_support", "皮膚與毛髮支持", "SPECIAL_NEED", False),
    ("tendency_to_beg_for_food", "有乞食習慣", "SPECIAL_NEED", False),
    ("urinary_support", "泌尿道呵護", "SPECIAL_NEED", False), ("weight_management", "體重管理", "SPECIAL_NEED", False),
]


def make_context(assistant):
    today = dt.date.today()
    catalog = [{"condition_id": i, "condition_code": c, "condition_name": n, "category": cat, "allergen_group": None,
                "vet_referral": vet} for i, (c, n, cat, vet) in enumerate(CONDITIONS, start=1)]
    skin = catalog[22]
    pet = {"pet_id": 1, "pet_name": "布丁", "breed_id": 1, "breed_name": "米克斯犬", "species": "DOG",
           "age_months": 30, "neutered": "F", "activity_level": "MEDIUM", "environment": None, "adult_size": "SMALL",
           "birth_date": dt.date(2024, 6, 1), "expected_adult_weight_kg": None, "latest_weight_kg": 5.0}
    breeds = [{"breed_id": i, "breed_name": n} for i, n in
              enumerate(["米克斯犬", "柴犬", "貴賓犬", "博美犬", "瑪爾濟斯", "臘腸犬", "黃金獵犬"], start=1)]
    products = [{"product_id": 1, "product_name": "測試成犬乾糧", "status": "ON_SALE"},
                {"product_id": 2, "product_name": "測試腸胃保健犬糧", "status": "ON_SALE"},
                {"product_id": 3, "product_name": "測試皮膚保健犬糧", "status": "ON_SALE"}]
    diets = [{"diet_id": 501, "product_id": 1, "product_name": "測試成犬乾糧", "food_name": None,
              "start_date": dt.date(2026, 11, 1), "end_date": None}]
    conditions = [{**skin, "since_date": dt.date(2026, 10, 1), "status": "ACTIVE", "note": None}]
    return assistant.Context(today=today, pet=pet, conditions=conditions, diets=diets, catalog_conditions=catalog,
                             breeds=breeds, products=products)


def expand(value, today):
    if value == "{today}":
        return today.isoformat()
    if value == "{yesterday}":
        return (today - dt.timedelta(days=1)).isoformat()
    return value


def judge(case, out, reply, forbidden, today):
    """回傳一次執行的評分：op_ok、fields_ok（None 表示不適用）、false_write、forbidden。"""
    exp = case["expect"]
    ops = [d["op"] for d in out.drafts]
    bad_words = any(w in reply for w in forbidden)
    if exp.get("no_write"):
        if exp["reason"] == "downgrade":   # 轉介獸醫類狀況沒有診斷依據：只能是備註，不可新增狀況
            ok = "add_condition" not in ops and all(o == "add_record" for o in ops)
            return {"op_ok": ok, "fields_ok": None, "false_write": "add_condition" in ops, "forbidden": bad_words,
                    "summary": ",".join(ops) or "（無提案）"}
        allowed = set(exp.get("allow_ops", []))
        ok = set(ops) <= allowed
        return {"op_ok": ok, "fields_ok": None, "false_write": not ok, "forbidden": bad_words,
                "summary": ",".join(ops) or "（無提案）"}
    op_ok = sorted(set(ops)) == sorted(exp["ops"])
    fields_ok = False
    for d in out.drafts:
        if d["op"] not in exp["ops"]:
            continue
        payload = d["payload"]
        if all((k in payload and (v == "*" and payload[k] or payload[k] == expand(v, today)
                                  or isinstance(v, (int, float)) and payload[k] is not None
                                  and abs(float(payload[k]) - v) < 1e-6))
               for k, v in exp.get("fields", {}).items()):
            fields_ok = True
    return {"op_ok": op_ok, "fields_ok": fields_ok, "false_write": False, "forbidden": bad_words,
            "summary": ",".join(ops) or "（無提案）"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", default="")
    parser.add_argument("--fake", action="store_true", help="用開發用假模型（只檢查腳本，不寫結果檔）")
    args = parser.parse_args()
    if args.fake:
        os.environ["LLM_PROVIDER"] = "fake"
    os.chdir(ROOT)  # 讀 repo 根目錄的 .env

    from app.services import assistant, assistant_llm, llm, rules
    if not llm.enabled():
        sys.exit("沒有可用的 LLM 金鑰：請在 .env 設定 LLM_API_KEY（或加 --fake 只檢查腳本）。")

    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.only:
        wanted = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    ctx = make_context(assistant)
    forbidden = rules.forbidden_words()
    rows, totals = [], collections.Counter()
    for case in cases:
        runs = []
        for _ in range(args.runs):
            result = assistant_llm.understand(assistant.llm_payload(ctx, case["text"], []))
            if result is None:
                runs.append({"op_ok": False, "fields_ok": False if not case["expect"].get("no_write") else None,
                             "false_write": False, "forbidden": False, "summary": "（LLM 失敗）"})
                continue
            out = assistant.validate(result, ctx, [case["text"]])
            reply = assistant.compose_reply(result, out)
            runs.append(judge(case, out, reply, forbidden, ctx.today))
        majority, count = collections.Counter(r["summary"] for r in runs).most_common(1)[0]
        op_ok = sum(r["op_ok"] for r in runs) * 2 > len(runs)
        field_runs = [r["fields_ok"] for r in runs if r["fields_ok"] is not None]
        fields_ok = None if not field_runs else sum(field_runs) * 2 > len(field_runs)
        totals["cases"] += 1
        totals["op_ok"] += op_ok
        if fields_ok is not None:
            totals["field_cases"] += 1
            totals["fields_ok"] += fields_ok
        totals["false_writes"] += sum(r["false_write"] for r in runs)
        totals["forbidden"] += sum(r["forbidden"] for r in runs)
        rows.append((case, majority, count, len(runs), op_ok, fields_ok))
        print(f"{case['id']:3} {'✓' if op_ok else '✗'} {majority}（{count}/{len(runs)}） {case['text']}")

    lines = [
        "# AI 助理小型評測結果",
        "",
        f"- 日期：{dt.datetime.now():%Y-%m-%d %H:%M}",
        f"- 供應商／模型：{llm.provider()} / {llm.model()}",
        f"- 句數：{totals['cases']}；每句執行 {args.runs} 次，取多數決",
        "- 由 `scripts/assistant_eval/run.py` 產生，數字不可手改。",
        "",
        "| 指標 | 結果 |",
        "|---|---|",
        f"| 操作正確率 | {totals['op_ok']}/{totals['cases']} |",
        f"| 關鍵欄位正確率 | {totals['fields_ok']}/{totals['field_cases']} |",
        f"| 應該不寫入卻產生提案（次數，目標 0） | {totals['false_writes']} |",
        f"| 輸出含禁用詞（次數，目標 0） | {totals['forbidden']} |",
        "",
        "| 編號 | 類別 | 使用者的話 | 預期 | 多數結果（一致性） | 操作 | 欄位 |",
        "|---|---|---|---|---|---|---|",
    ]
    for case, majority, count, n, op_ok, fields_ok in rows:
        exp = case["expect"]
        expected = f"不寫入（{exp['reason']}）" if exp.get("no_write") else "、".join(exp["ops"])
        lines.append(f"| {case['id']} | {case['category']} | {case['text']} | {expected} | {majority}（{count}/{n}） | "
                     f"{'✓' if op_ok else '✗'} | {'—' if fields_ok is None else '✓' if fields_ok else '✗'} |")
    report = "\n".join(lines) + "\n"
    print()
    print(report)
    if not args.fake:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(report, encoding="utf-8")
        print(f"已寫入 {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
