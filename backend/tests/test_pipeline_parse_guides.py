"""pipeline/clean_rc.py 的 parse_guides：A6 追查出的兩個解析問題的回歸測試。

HTML 是照官網版型自己寫的（數字是虛構的），不需要 Royal Canin 資料包。
版型：同一個 <table> 疊兩段表——『只餵乾糧』與『乾濕換餵 每日1/2包…濕糧』；列＝幼犬月齡、欄＝成犬預期體重；
表頭是「幼犬幾個月/公斤」（同時有「月」和「公斤」）。
"""
import importlib.util
import sys
from pathlib import Path

PIPELINE = Path(__file__).resolve().parents[2] / "pipeline"


def _load_clean_rc():
    """pipeline/ 與 etl/ 各有一個叫 common 的模組：載入時暫時讓 pipeline 的 common 生效，完成後還原，
    才不會影響同一次 pytest 裡其他測試（它們 import 的是 etl/common.py）。"""
    saved = sys.modules.pop("common", None)
    sys.path.insert(0, str(PIPELINE))
    try:
        spec = importlib.util.spec_from_file_location("pipeline_clean_rc", PIPELINE / "clean_rc.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(PIPELINE))
        sys.modules.pop("common", None)
        if saved is not None:
            sys.modules["common"] = saved
    return mod


clean_rc = _load_clean_rc()


def _row(*cells):
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


def _puppy_html():
    seg = lambda title: [
        _row(title, *["成犬預期體重"] * 3),
        _row("幼犬幾個月/公斤", "2 kg", "5 kg", "10 kg"),
        _row("2", "40 g", "80 g", "120 g"),
        _row("4", "50 g", "90 g", "130 g"),
        _row("11", "轉換成犬配方", "轉換成犬配方", "100 g"),
    ]
    rows = seg("只餵乾糧") + seg("乾濕換餵 每日1/2包幼犬主食濕糧 85 g")
    return "<table>" + "".join(rows) + "</table>"


def test_months_header_with_kg_is_age_not_weight():
    rows = clean_rc.parse_guides("T1", "DRY", _puppy_html())
    assert rows, "沒有解析出任何格子"
    # 列是月齡：不能有任何一格把月齡寫進體重欄
    assert all(r["body_weight_kg_min"] == "" for r in rows)
    first = next(r for r in rows if r["row_key_raw"] == "2" and r["col_no"] == 1)
    assert first["age_month_min"] == 2
    assert first["expected_adult_weight_kg_min"] == 2.0     # 欄標題 "2 kg" = 預期成犬體重
    assert first["dry_g_min"] == 40.0


def test_second_header_starts_a_new_segment_with_mixed_mode():
    rows = clean_rc.parse_guides("T1", "DRY", _puppy_html())
    seg1 = [r for r in rows if r["feed_mode"] == "DRY_ONLY"]
    seg2 = [r for r in rows if r["feed_mode"] == "MIXED"]
    assert len(seg1) == len(seg2) == 9                       # 3 列 × 3 欄，各段
    assert {r["wet_pouch"] for r in seg2 if r["parse_status"] == "OK"} == {0.5}
    assert {r["wet_pouch"] for r in seg1} == {""}            # 第一段沒有濕糧
    # 第二段的月齡與預期體重同樣正確
    cell = next(r for r in seg2 if r["row_key_raw"] == "4" and r["expected_adult_weight_kg_min"] == 10.0)
    assert cell["age_month_min"] == 4 and cell["dry_g_min"] == 130.0
    # 「轉換成犬配方」不是份量 -> PARTIAL，不是 OK
    assert {r["parse_status"] for r in rows if r["cell_raw"] == "轉換成犬配方"} == {"PARTIAL"}


def test_cells_keep_unique_positions_across_segments():
    rows = clean_rc.parse_guides("T1", "DRY", _puppy_html())
    keys = [(r["table_no"], r["row_no"], r["col_no"]) for r in rows]
    assert len(keys) == len(set(keys)) == 18


def test_single_segment_tables_are_unchanged():
    """只有一段、表頭只有「公斤」的普通成犬表：行為與修正前相同。"""
    html = "<table>" + _row("體重（公斤）", "餵食量（公克）") + _row("5 公斤", "60 g") + _row("10 公斤", "100 g") + "</table>"
    rows = clean_rc.parse_guides("T2", "DRY", html)
    assert [(r["body_weight_kg_min"], r["dry_g_min"], r["feed_mode"]) for r in rows] == [
        (5.0, 60.0, "DRY_ONLY"), (10.0, 100.0, "DRY_ONLY")]
