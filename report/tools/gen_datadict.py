"""從 db/ddl/01_tables.sql 產生報告的 Data Dictionary（LaTeX，計畫書的表格格式）。

型別、Not Null、PK、FK 與 ON DELETE 一律由 DDL 解析（ddl.py），欄位意義與值域（CHECK）在本檔維護。
格式同計畫書（Overleaf 的 data_dictionary_2col.tex）：雙欄，每表 Column／Type / Key／Meaning / Domain，表下列 FK 與 On Delete。
用法：python report/tools/gen_datadict.py  → 寫出 report/report_LaTex/sections/datadict.tex
"""
import re
import sys

from ddl import ROOT, parse

OUT = ROOT / "report/report_LaTex/sections/datadict.tex"

MODULES = [
    ("收容所與帳號", ["area", "shelter", "account", "shelter_application", "sync_log", "shelter_animal"]),
    ("參考資料", ["breed", "condition", "ingredient", "ingredient_allergen"]),
    ("飼料產品", ["product", "product_size", "product_benefit", "product_pair", "product_breed",
                 "product_condition", "product_ingredient", "product_package", "feeding_guide"]),
    ("寵物、送養與健康", ["pet", "adoption_transfer", "pet_record", "pet_condition", "diet_record"]),
    ("推薦、總結與回饋", ["recommendation", "recommendation_item", "recommendation_condition", "feedback",
                     "group_summary", "group_summary_pet"]),
]

TABLE_MEANING = {
    "area": "縣市（政府資料代碼表）", "shelter": "收容所（政府資料代碼表＋合作狀態）",
    "account": "帳號", "shelter_application": "收容所合作申請與審核", "sync_log": "政府資料同步批次",
    "shelter_animal": "政府待領養動物鏡像", "breed": "品種", "condition": "健康狀況／特殊需求／過敏分類",
    "ingredient": "成分", "ingredient_allergen": "成分涉及的過敏原類別",
    "product": "飼料產品", "product_size": "犬產品適用的成犬體型", "product_benefit": "官網產品特色原文",
    "product_pair": "官方建議搭配", "product_breed": "品種專用產品", "product_condition": "產品適用的特殊需求",
    "product_ingredient": "產品成分表", "product_package": "包裝規格與參考價", "feeding_guide": "官網餵食表（一格一列）",
    "pet": "寵物檔案", "adoption_transfer": "領養移轉", "pet_record": "體重、體態與日常觀察",
    "pet_condition": "寵物的健康狀況", "diet_record": "飲食歷程", "recommendation": "推薦紀錄（表頭）",
    "recommendation_item": "推薦結果項目", "recommendation_condition": "推薦當下的健康狀況快照",
    "feedback": "飼料使用回饋", "group_summary": "收容所／家戶飼料總結", "group_summary_pet": "總結涵蓋的寵物與採用的推薦",
}

TF = r"\{T, F, N\}"
SIZE5 = r"\{XSMALL, SMALL, MEDIUM, LARGE, GIANT\}"
LMH = r"\{LOW, MEDIUM, HIGH\}"
ALG = r"\{POULTRY, BEEF, PORK, FISH, DAIRY, EGG, WHEAT, SOY, CORN\}"
BCS = r"\{UNDER, IDEAL, OVER\}"

# 欄位：(意義, 值域／限制)
COL = {
    "area": {"area_id": ("縣市代碼", "政府資料代碼"), "area_name": ("縣市名稱", "Unique")},
    "shelter": {
        "shelter_id": ("收容所代碼", "政府資料代碼"), "shelter_name": ("收容所名稱", ""), "address": ("地址", ""),
        "tel": ("電話", ""), "area_id": ("所在縣市", ""),
        "partner_status": ("合作狀態", r"\{NONE, PENDING, APPROVED, REJECTED, SUSPENDED\}"),
    },
    "account": {
        "account_id": ("帳號代號", ""), "shelter_id": ("任職收容所", "role = STAFF 時必填，其他角色必空$^{b}$"),
        "name": ("姓名", ""), "email": ("電子信箱", "Unique"), "password_hash": ("密碼雜湊（argon2id）", ""),
        "phone": ("電話", ""), "role": ("角色", r"\{USER, STAFF, ADMIN\}"),
        "status": ("帳號狀態", r"\{PENDING, ACTIVE, SUSPENDED, DELETED\}"), "created_at": ("註冊時間", ""),
    },
    "shelter_application": {
        "app_id": ("申請代號", ""), "shelter_id": ("申請的收容所", ""), "applicant_id": ("申請人", "須為該所 STAFF$^{t}$"),
        "submitted_at": ("送出時間", ""), "proof_url": ("證明文件網址", ""), "reviewer_id": ("審核人", "須為 ADMIN$^{t}$"),
        "reviewed_at": ("審核時間", r"$\geq$ submitted\_at"), "result": ("審核結果", r"\{PENDING, APPROVED, REJECTED\}$^{b}$"),
        "review_note": ("審核意見", ""),
    },
    "sync_log": {
        "sync_id": ("同步批次代號", ""), "triggered_by": ("手動觸發的管理者", "空值＝排程"), "started_at": ("開始時間", ""),
        "finished_at": ("結束時間", r"$\geq$ started\_at"), "status": ("結果", r"\{RUNNING, SUCCESS, PARTIAL, FAILED\}"),
        "rows_fetched": ("取得筆數", r"＝ upserted＋skipped＋error$^{b}$"), "rows_upserted": ("寫入筆數", r"$\geq 0$"),
        "rows_skipped": ("略過筆數（非犬貓）", r"$\geq 0$"), "error_count": ("異常筆數", r"$\geq 0$"), "error_message": ("錯誤摘要", ""),
    },
    "shelter_animal": {
        "animal_id": ("動物流水編號", "政府資料代碼"), "animal_subid": ("收容編號", ""), "shelter_id": ("所屬收容所", ""),
        "animal_place": ("實際所在地", ""), "kind": ("類型", r"\{狗, 貓\}"), "variety": ("品種（原始文字）", ""),
        "sex": ("性別", r"\{M, F, N\}"), "bodytype": ("體型", r"\{SMALL, MEDIUM, BIG\}"), "colour": ("毛色", ""),
        "age": ("年紀", r"\{CHILD, ADULT\}"), "sterilization": ("是否絕育", TF), "bacterin": ("是否施打狂犬病疫苗", TF),
        "foundplace": ("尋獲地", ""), "title": ("網頁標題", ""),
        "status": ("認養狀態", r"\{NONE, OPEN, ADOPTED, OTHER, DEAD\}"), "remark": ("備註", ""),
        "open_date": ("開放認養日（起）", ""), "closed_date": ("開放認養日（迄）", "2999-12-31 轉為空值"),
        "album_file": ("圖片網址", ""), "source_updated_at": ("來源資料異動時間", ""), "last_sync_id": ("最後寫入的同步批次", ""),
    },
    "breed": {
        "breed_id": ("品種代號", ""), "breed_code": ("官網品種代碼", r"Unique，\texttt{\^{}[a-z][a-z0-9\_]*\$}"),
        "species": ("物種", r"\{DOG, CAT\}"), "breed_name": ("品種名稱", "Unique (species, breed\\_name)"),
    },
    "condition": {
        "condition_id": ("狀況代號", ""), "condition_code": ("官網需求代碼", "Unique"), "condition_name": ("狀況名稱", "Unique"),
        "category": ("類別", r"\{HEALTH, SPECIAL\_NEED, DIET\_LIMIT, ALLERGY\}"),
        "allergen_group": ("過敏原類別", ALG + r"；僅 ALLERGY 有值$^{b}$"), "vet_referral": ("僅轉介獸醫", "僅 HEALTH 可為 true$^{b}$"),
    },
    "ingredient": {
        "ingredient_id": ("成分代號", ""), "ingredient_name": ("成分名稱（官網寫法）", "Unique"),
        "origin_unspecified": ("來源未標示（如「動物脂肪」）", ""),
    },
    "ingredient_allergen": {"ingredient_id": ("成分代號", ""), "allergen_group": ("過敏原類別", ALG)},
    "product": {
        "product_id": ("產品代號", ""), "rc_item_code": ("官網產品編號", "Unique"), "model_code": ("型號代碼", "可重複"),
        "product_name": ("產品名稱", ""), "species": ("適用物種", r"\{DOG, CAT\}"), "category": ("種類", r"\{DRY, WET, MILK\}"),
        "age_min_month": ("適用最低月齡", r"$\geq 0$"), "age_max_month": ("適用最高月齡", r"空值＝無上限；$\geq$ min"),
        "neutered_target": ("適用絕育狀態", r"\{ANY, NEUTERED\}"), "environment": ("適用生活環境", r"\{ANY, INDOOR\}"),
        "protein_pct": ("蛋白質（\\%）", "0--100"), "fat_pct": ("脂肪（\\%）", "0--100"), "fiber_pct": ("纖維（\\%）", "0--100"),
        "ash_pct": ("灰分（\\%）", "0--100"), "moisture_pct": ("水分（\\%）", "0--100"), "nfe_pct": ("無氮抽出物（\\%）", "0--100"),
        "kcal_per_kg": ("代謝能（kcal/kg）", "$> 0$"), "composition_raw": ("官網成分原文", "不改寫"),
        "additives_text": ("官網添加劑原文", "不改寫"), "description": ("產品說明", ""), "image_url": ("圖片網址", ""),
        "source_url": ("官網產品頁", "出處標示"), "status": ("販售狀態", r"\{ON\_SALE, DISCONTINUED\}"),
    },
    "product_size": {"product_id": ("產品代號", "須為犬產品$^{t}$"), "adult_size": ("適用成犬體型", SIZE5)},
    "product_benefit": {
        "product_id": ("產品代號", ""), "seq_no": ("序號", r"$\geq 1$"), "label": ("特色標題（原文）", ""),
        "description": ("特色內容（原文）", "顯示前經過濾清單"),
    },
    "product_pair": {
        "product_id": ("產品代號", ""), "partner_product_id": ("建議搭配的產品", r"$\neq$ product\_id；同物種$^{t}$"),
        "kind": ("搭配種類", r"\{BEST\_MATCH\}"),
    },
    "product_breed": {"product_id": ("產品代號", ""), "breed_id": ("適用品種", "與產品同物種$^{t}$")},
    "product_condition": {
        "product_id": ("產品代號", ""), "condition_id": ("適用的特殊需求", "不可為 ALLERGY 或轉介獸醫$^{t}$"),
        "basis": ("適用依據", ""),
    },
    "product_ingredient": {
        "product_id": ("產品代號", ""), "ingredient_id": ("成分代號", ""), "seq_no": ("成分表順序", r"$\geq 1$；Unique (product\_id, seq\_no)"),
    },
    "product_package": {
        "package_id": ("包裝代號", ""), "product_id": ("產品代號", ""), "sku": ("商品條碼", "Unique；EAN-13／GTIN-14"),
        "unit_weight_g": ("單包重量（g）", "$> 0$"), "unit_count": ("入數", r"$\geq 1$"),
        "net_weight_g": ("淨重（g）", "Generated：unit\\_weight\\_g × unit\\_count"),
        "list_price": ("參考價（NTD）", r"空值＝無價格；$> 0$"), "price_basis": ("價格基準", r"\{PACKAGE, DERIVED\_PER\_UNIT\}"),
        "price_source": ("價格來源", "如 PChome 24h"), "price_observed_at": ("價格觀察日", "價格四欄同有同無$^{b}$"),
        "status": ("上架狀態", r"\{ON\_SALE, OFF\_SHELF\}"),
    },
    "feeding_guide": {
        "product_id": ("產品代號", ""), "guide_no": ("格子序號", r"$\geq 1$"),
        "feed_mode": ("餵食方式", r"\{DRY\_ONLY, MIXED, WET\_ONLY\}；與份量欄一致$^{b}$"),
        "body_condition": ("體態", r"\{IDEAL, OVER, NA\}"), "activity_level": ("活動量", r"\{LOW, MEDIUM, HIGH, NA\}"),
        "body_weight_kg_min": ("體重下限（kg）", r"$> 0$；三個維度至少一個非空$^{b}$"), "body_weight_kg_max": ("體重上限（kg）", r"$\geq$ min；單一值時為空"),
        "expected_adult_weight_kg_min": ("預期成年體重下限", r"$> 0$"), "expected_adult_weight_kg_max": ("預期成年體重上限", r"$\geq$ min"),
        "age_month_min": ("月齡下限", r"$\geq 0$；週齡已換成月"), "age_month_max": ("月齡上限", r"$\geq$ min"),
        "dry_g_min": ("乾糧每日克數", r"$> 0$"), "dry_g_max": ("乾糧克數上限", r"$\geq$ min；官網寫區間時才有"),
        "wet_pouch": ("濕糧每日包數", r"$> 0$"), "source_text": ("官網格子原文", ""),
    },
    "pet": {
        "pet_id": ("寵物代號", ""), "breed_id": ("品種", "物種由品種取得"), "owner_id": ("飼主", "與 shelter\\_id 恰好一個非空$^{b}$"),
        "shelter_id": ("照顧中的收容所", ""), "source_animal_id": ("對應的政府資料動物", "Unique；建檔規則$^{t}$"),
        "pet_name": ("名字", ""), "sex": ("性別", r"\{M, F, N\}"), "birth_date": ("出生日期", ""),
        "birth_estimated": ("出生日期為估計值", ""), "neutered": ("是否絕育", TF), "activity_level": ("活動量", LMH),
        "adult_size": ("成年後體型", SIZE5 + r"；僅犬$^{t}$"), "expected_adult_weight_kg": ("預期成年體重（kg）", "$> 0$；犬貓皆可"),
        "environment": ("生活環境", r"\{INDOOR, OUTDOOR\}；空值＝未知"), "status": ("檔案狀態", r"\{ACTIVE, DECEASED, DELETED\}"),
        "created_at": ("建檔時間", ""),
    },
    "adoption_transfer": {
        "transfer_id": ("移轉代號", ""), "pet_id": ("寵物", "同寵物最多一筆 PENDING$^{c}$"), "shelter_id": ("送養的收容所", "發起當下寵物所在"),
        "staff_id": ("發起員工", "須為該所 STAFF$^{t}$"), "adopter_id": ("領養人", "須為 USER$^{t}$"), "created_at": ("發起時間", ""),
        "status": ("狀態", r"\{PENDING, ACCEPTED, REJECTED, CANCELLED\}"), "responded_at": ("回覆時間", r"$\geq$ created\_at"),
    },
    "pet_record": {
        "pet_id": ("寵物", ""), "recorded_at": ("紀錄時間", "資料庫時鐘"), "recorded_by": ("記錄者", "員工或飼主"),
        "weight_kg": ("體重（kg）", "$> 0$"), "bcs": ("體態", BCS), "appetite": ("食慾", "1--5"), "stool": ("糞便", "1--5"),
        "activity": ("當日活動量", LMH), "note": ("備註", ""),
    },
    "pet_condition": {
        "pet_id": ("寵物", ""), "condition_id": ("狀況", ""), "since_date": ("開始日期", ""),
        "status": ("狀態", r"\{ACTIVE, RESOLVED\}"), "note": ("備註", ""),
    },
    "diet_record": {
        "diet_id": ("飲食紀錄代號", ""), "pet_id": ("寵物", ""), "product_id": ("平台產品", "與 food\\_name 至少一個非空$^{b}$"),
        "recorded_by": ("記錄者", ""), "food_name": ("其他食物名稱", ""), "start_date": ("開始日期", ""),
        "end_date": ("結束日期", r"$\geq$ start\_date；空值＝仍在吃"), "daily_grams": ("每日份量（g）", "$> 0$"), "note": ("備註", ""),
    },
    "recommendation": {
        "rec_id": ("推薦代號", ""), "pet_id": ("寵物", ""), "requested_by": ("發起者", "寵物當下的管理者$^{t}$"),
        "rec_time": ("推薦時間", ""), "budget": ("每月預算（NTD）", "$> 0$"), "preferred_category": ("偏好種類", r"\{DRY, WET, MILK\}"),
        "weight_kg_used": ("當次體重", "$> 0$"), "age_month_used": ("當次月齡", r"$\geq 0$"), "activity_level_used": ("當次活動量", LMH),
        "neutered_used": ("當次絕育狀態", TF), "bcs_used": ("當次體態", BCS), "adult_size_used": ("當次體型", SIZE5),
        "outcome": ("結果", r"\{OK, NO\_MATCH, VET\_REFERRAL\}；與項目數一致$^{d}$"), "model_version": ("規則版本", "rules-v3[+llm]"),
    },
    "recommendation_item": {
        "rec_id": ("推薦代號", ""), "product_id": ("推薦的產品", "與寵物同物種$^{t}$"), "rank_no": ("排名", r"$\geq 1$；Unique (rec\_id, rank\_no)"),
        "daily_grams": ("建議每日份量（g）", "$> 0$"), "portion_basis": ("份量依據", r"\{GUIDE, FORMULA\}"),
        "reason": ("推薦原因", ""), "rule_code": ("觸發的規則", "非空字串"),
    },
    "recommendation_condition": {"rec_id": ("推薦代號", ""), "condition_id": ("當時持續中的狀況", "")},
    "feedback": {
        "feedback_id": ("回饋代號", ""), "pet_id": ("寵物", ""), "product_id": ("產品", ""), "feedback_date": ("回饋日期", ""),
        "acceptance": ("接受程度", "1--5"), "comment": ("心得", ""),
    },
    "group_summary": {
        "summary_id": ("總結代號", ""), "scope": ("範圍", r"\{SHELTER, HOUSEHOLD\}；與對象欄一致$^{b}$"), "shelter_id": ("收容所", ""),
        "owner_id": ("飼主", ""), "requested_by": ("發起者", "該所員工或飼主本人$^{t}$"), "created_at": ("產生時間", ""),
        "budget": ("每月預算", "$> 0$"), "summary_text": ("總結文字", ""), "model_version": ("規則版本", ""),
    },
    "group_summary_pet": {
        "summary_id": ("總結代號", ""), "pet_id": ("寵物", "當下屬於該範圍$^{t}$"), "rec_id": ("採用的推薦", "須為該寵物的推薦$^{t}$"),
        "product_id": ("採用的產品", "FK (rec\\_id, product\\_id) → recommendation\\_item；有產品必有推薦$^{b}$"),
    },
}


def esc(s):
    return s.replace("_", r"\_")


def split_domain(dom):
    """手寫的值域字串：拿掉舊版的註記符號，把 Unique 移到 Constraint 欄。"""
    dom = re.sub(r"\$\^\{[a-z]\}\$", "", dom)
    parts = [x.strip() for x in re.split(r"[；，]", dom) if x.strip()]
    uniq = [x for x in parts if x.startswith("Unique")]
    rest = [x for x in parts if not x.startswith("Unique")]
    return uniq, "；".join(rest)


def ref_text(table, cols):
    return rf"{esc(table.upper())}({esc(', '.join(cols))})"


def tt(s):
    """欄位名稱、型別用打字機字體，底線後允許斷行（同計畫書）。"""
    return r"\texttt{" + esc(s).replace(r"\_", r"\_\allowbreak{}").replace("(", r"(\allowbreak{}") + "}"


EXTRA = {"Identity": "自動遞增", "Generated": ""}  # Generated 的公式已寫在值域

SMALL = r"{\fontsize{6.3}{7.6}\selectfont"


def render(tables):
    """計畫書的雙欄緊湊格式：Column／Type / Key／Meaning / Domain，表下列出 FK 與 On Delete。"""
    out = ["% 本檔由 report/tools/gen_datadict.py 自動產生，請勿手動編輯。", "",
           r"\begingroup",
           r"\fontsize{6.6}{7.9}\linespread{1}\selectfont",
           r"\setlength{\tabcolsep}{2pt}\renewcommand{\arraystretch}{1.0}",
           r"\setlength{\columnsep}{12pt}\setlength{\parskip}{0pt}\setlength{\parindent}{0pt}",
           r"\begin{multicols}{2}", r"\raggedcolumns"]
    n = 0
    for _, names in MODULES:
        for t in names:
            n += 1
            d = tables[t]
            meanings = COL[t]
            missing = set(c["name"] for c in d["cols"]) - set(meanings)
            if missing:
                sys.exit(f"{t} 缺欄位說明：{missing}")
            fkcols = {c for cols_, *_ in d["fks"] for c in cols_}
            out += [rf"% ---- {t.upper()} ----",
                    r"\begin{minipage}{\linewidth}",
                    r"\captionsetup{type=table,labelfont=bf,font=footnotesize,skip=2pt,justification=raggedright,singlelinecheck=false}",
                    rf"\captionof{{table}}{{\texttt{{{esc(t.upper())}}}：{TABLE_MEANING[t]}}}\label{{tab:dd:{t}}}",
                    r"\vspace{-1pt}",
                    r"\begin{tabularx}{\linewidth}{@{}>{\raggedright\arraybackslash}p{0.31\linewidth}"
                    r">{\raggedright\arraybackslash}p{0.25\linewidth}>{\raggedright\arraybackslash}X@{}}",
                    r"\toprule", r"\textbf{Column} & \textbf{Type / Key} & \textbf{Meaning / Domain} \\", r"\midrule"]
            for c in d["cols"]:
                meaning, dom = meanings[c["name"]]
                uniq, dom = split_domain(dom)
                flags = (["PK"] if c["pk"] else []) + (["FK"] if c["name"] in fkcols else []) \
                    + (["NN"] if c["notnull"] and not c["pk"] else []) + (["UQ"] if uniq else [])
                typ = tt(c["type"]) + (r"\newline{\bfseries " + ",".join(flags) + "}" if flags else "")
                extra = [EXTRA[x] if x in EXTRA else "預設 " + tt(x[len("Default "):]) for x in c["extra"]]
                desc = "；".join(x for x in [meaning, dom] + extra if x)
                out.append(rf"{tt(c['name'])} & {typ} & {desc} \\")
            out += [r"\bottomrule", r"\end{tabularx}"]
            if d["fks"]:
                out.append(SMALL + r"\par\noindent\textbf{FK（On Delete）：}")
                items = []
                for cols_, ref, refcols, ondel in d["fks"]:
                    lhs = tt(cols_[0]) if len(cols_) == 1 else "(" + tt(", ".join(cols_)) + ")"
                    items.append(rf"{lhs} → {tt(ref.upper() + '(' + ', '.join(refcols) + ')')} [{ondel[0].upper()}]")
                out.append("；".join(items) + r"\par}")
            out += [r"\end{minipage}\par\vspace{0.3em}", ""]
    out += [r"\end{multicols}", r"\endgroup"]
    assert n == 30, n
    return "\n".join(out)


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(parse()), encoding="utf-8")
    print("wrote", OUT.relative_to(ROOT))
