"""report/tools/check_report.py 的測試：以暫存檔模擬報告。"""
import pathlib
import sys

import pytest

TOOLS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import check_report as cr  # noqa: E402

ATTR = cr.attribution()


def run(tmp_path, body, *, with_attr=True):
    f = tmp_path / "main.tex"
    f.write_text(body + ("\n" + ATTR if with_attr else ""), encoding="utf-8")
    return cr.check([f], ATTR)


def test_attribution_constant_is_read_from_backend():
    assert ATTR.startswith("本簡報/影片所使用之產品名稱與圖片") and ATTR.endswith("用途。")


def test_clean_report_passes(tmp_path):
    r = run(tmp_path, "\\section{AI 設計}\n內容")
    assert r["errors"] == [] and r["todos"] == []


@pytest.mark.parametrize("body, fragment", [
    ("Gongban 平台", "Gongban"),
    ("\\section{專案心得}", "心得"),
    ("\\input{sections/datadict.tex}", "Data Dictionary"),
    ("資料庫管理（115-1）期末專案報告", "課程殘留"),
    ("第 11 組", "第 11 組"),
    ("\\url{https://drive.google.com/x}", "drive.google.com"),
])
def test_hard_errors(tmp_path, body, fragment):
    assert any(fragment in e for e in run(tmp_path, body)["errors"])


def test_missing_attribution_is_an_error(tmp_path):
    assert any("出處聲明" in e for e in run(tmp_path, "內容", with_attr=False)["errors"])


def test_commented_out_text_is_ignored(tmp_path):
    assert run(tmp_path, "% Gongban 第 11 組\n內容")["errors"] == []


def test_todos_are_listed_with_nested_braces(tmp_path):
    r = run(tmp_path, "\\TODO{團隊名稱}\n\\TODO{截圖 \\tb{a.png}}")
    assert [t.split("：", 1)[1] for t in r["todos"]] == ["團隊名稱", "截圖 \\tb{a.png}"]


def test_final_fails_only_when_todos_remain(tmp_path, monkeypatch):
    (tmp_path / "sections").mkdir()
    (tmp_path / "main.tex").write_text(ATTR + "\n\\TODO{x}", encoding="utf-8")
    monkeypatch.setattr(cr, "REPORT", tmp_path)
    assert cr.main([]) == 0
    assert cr.main(["--final"]) == 1


def test_forbidden_words_listed_not_failed(tmp_path):
    r = run(tmp_path, "不提供診斷")
    assert r["errors"] == [] and len(r["words"]) == 1


def test_product_figures_and_urls_listed(tmp_path):
    r = run(tmp_path, "\\includegraphics[width=1cm]{figures/rec_screenshot.png}\n\\href{https://example.org/a}{x}")
    assert r["figures"] and r["urls"] == ["https://example.org/a"]
