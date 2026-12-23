"""檢查報告中文標點：夾在中文字之間的半形 , ; : ( ) ? !、中文句末的半形 .、不一致的引號與刪節號。

掃描 report_LaTex/main.tex 與 sections/*.tex（報告拆成各章的檔案之後）；程式碼環境（lstlisting）、註解、\\tb{}／\\texttt{}／\\url{}／\\href 的網址、
\\repol／\\repo 的路徑、數學式與純英文句子內的標點不檢查。
用法：python3 report/tools/check_punct.py   （有問題時以非零狀態結束）
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILES = [ROOT / "report/report_LaTex/main.tex", *sorted((ROOT / "report/report_LaTex/sections").glob("*.tex"))]
CJK = r"[\u4e00-\u9fff\u3400-\u4dbf]"
HALF = r"[,;:()?!]"


def strip(line):
    line = re.sub(r"(?<!\\)%.*", "", line)
    line = re.sub(r"\\(?:tb|texttt|url|detokenize|label|ref|input|includegraphics|lstset)\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", "◇", line)
    line = re.sub(r"\\href\{[^}]*\}", "", line)
    line = re.sub(r"\\repo\{[^}]*\}\{[^}]*\}", "◇", line)
    line = re.sub(r"\\repol\{[^}]*\}\{[^}]*\}", "", line)
    line = re.sub(r"\\tb\{\\\{.*?\\\}\}", "◇", line)
    line = re.sub(r"\$[^$]*\$", "◇", line)
    line = re.sub(r"\\[A-Za-z]+\*?(\[[^\]]*\])?", "", line)
    return line


def main():
    bad = 0
    for f in FILES:
        in_code = False
        for n, raw in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if r"\begin{lstlisting}" in raw:
                in_code = True
            if in_code:
                if r"\end{lstlisting}" in raw:
                    in_code = False
                continue
            line = strip(raw)
            probs = []
            for m in re.finditer(rf"{CJK}\s?{HALF}|{HALF}\s?{CJK}", line):
                # 半形括號內為英文／代碼、前後接中文是常見寫法，仍列出供人工判斷
                probs.append(f"中文旁的半形標點「{m.group(0)}」")
            if re.search(rf"{CJK}\.(\s|$)", line):
                probs.append("中文句末的半形句點")
            if re.search(r"\.\.\.|。。|，，", line):
                probs.append("刪節號或重複標點不一致")
            if line.count("「") != line.count("」") or line.count("（") != line.count("）"):
                probs.append("全形引號或括號不成對")
            if re.search(r"[\"“”‘’]", line) and re.search(CJK, line):
                probs.append("中文句子中的西式引號")
            for p in probs:
                bad += 1
                print(f"{f.name}:{n}: {p}\n    {raw.strip()[:110]}")
    print(f"共 {bad} 處需檢查")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
