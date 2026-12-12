"""報告圖 2：Relational Schema 總覽（計畫書／HackMD 格式），由 gen_overview.py 呼叫。

三欄，每欄由上而下一列一個關聯；每列只畫主鍵（底線）與外部鍵欄位。外部鍵只連到同欄或相鄰欄，
每個外部鍵一條箭頭，直角走線：從外部鍵格下方出發 → 該表下方的水平車道 → 欄間通道 → 目標表下方的車道 → 由下方指進主鍵格。
實線＝ON DELETE RESTRICT、虛線＝CASCADE。
車道順序、通道軌道與欄內表的順序以模擬退火最小化交叉數（固定亂數種子、平行跑 32 組，取交叉最少者），
結果存在 schema_overview_layout.json，之後直接沿用；外部鍵有變動或加 --search 時才重新搜尋（數分鐘）。
需要 numpy 與 tectonic。"""
import math
import random
import subprocess
from pathlib import Path

import numpy as np

from ddl import parse

BUS = False
CW = 0.525 * 7 / 72 * 2.54
PAD, H, TITLE, LANE, GAP, CH, GUT_PAD = 0.09, 0.36, 0.34, 0.13, 0.22, 0.16, 0.18

COLUMNS = [
    ["ingredient_allergen", "ingredient", "product_ingredient", "product_size", "product_benefit",
     "product_pair", "product", "product_package", "feeding_guide", "product_breed", "product_condition"],
    ["breed", "condition", "pet_condition", "pet", "pet_record", "diet_record", "feedback",
     "recommendation", "recommendation_item", "recommendation_condition"],
    ["area", "shelter", "shelter_animal", "sync_log", "account", "shelter_application",
     "adoption_transfer", "group_summary", "group_summary_pet"],
]


def tex(s):
    return s.replace("_", r"\_")


class Model:
    def __init__(self, tables, mode="keys", seed=0):
        random.seed(seed)
        self.seed = seed
        self.mode = mode
        self.col_of = {t: k for k, ts in enumerate(COLUMNS) for t in ts}
        self.cols = [list(c) for c in COLUMNS]
        self.cells = {}
        for t, d in tables.items():
            allfk = {c for cols, *_ in d["fks"] for c in cols}
            names = [c["name"] for c in d["cols"] if c["pk"] or (mode == "keys" and c["name"] in allfk)]
            x, cells = 0.0, {}
            for n in names:
                w = len(n) * CW + 2 * PAD
                cells[n] = (x, w)
                x += w
            self.cells[t] = dict(cells=cells, width=x, pk=d["pk"])
        A = []
        for t, d in tables.items():
            for cols, ref, refcols, od in d["fks"]:
                pairs = list(zip(cols, refcols))
                if mode == "pk":
                    c, rc = pairs[0]
                    pairs = [(c if c in d["pk"] else next(iter(self.cells[t]["cells"])), rc)]
                for c, rc in pairs:
                    cs, cd = self.col_of[t], self.col_of[ref]
                    assert abs(cs - cd) <= 1, (t, ref)
                    if cs == cd:
                        g, os_, is_ = cs, "L", "L"
                    elif cd == cs + 1:
                        g, os_, is_ = cd, "R", "L"
                    else:
                        g, os_, is_ = cs, "L", "R"
                    A.append(dict(src=t, col=c, dst=ref, dcol=rc, g=g, oside=os_, iside=is_,
                                  cascade=od == "CASCADE"))
        self.A = A
        cnt = {}
        for a in A:
            cnt[(a["src"], a["col"])] = cnt.get((a["src"], a["col"]), 0) + 1
            cnt[(a["dst"], a["dcol"])] = cnt.get((a["dst"], a["dcol"]), 0) + 1
        for t, b in self.cells.items():
            x, new = 0.0, {}
            for n, (_, w) in b["cells"].items():
                w = max(w, (cnt.get((t, n), 0) + 1) * 0.15)
                new[n] = (x, w)
                x += w
            b["cells"], b["width"] = new, x
        # 進入同一個主鍵格、走同一通道、同線型的箭頭合併成一條「匯流線」（一個箭頭）
        wkey = {}
        for i, a in enumerate(A):
            k = (a["dst"], a["dcol"], a["g"], a["iside"], a["cascade"]) if BUS else i
            a["w"] = wkey.setdefault(k, len(wkey))
        self.W_ = [dict(members=[i for i, a in enumerate(A) if a["w"] == w]) for w in range(len(wkey))]
        for w in self.W_:
            a = A[w["members"][0]]
            w.update(dst=a["dst"], dcol=a["dcol"], g=a["g"], iside=a["iside"], cascade=a["cascade"])
        # 端點：每個表下方的車道順序（狀態）
        self.ends = {t: [] for t in tables}
        for i, a in enumerate(A):
            self.ends[a["src"]].append(("o", i))
        for w, d in enumerate(self.W_):
            self.ends[d["dst"]].append(("i", w))
        self.lane = {t: list(e) for t, e in self.ends.items()}
        for t in self.lane:
            random.shuffle(self.lane[t])
        self.ng = len(COLUMNS) + 1
        self.gprio = {g: [w for w, d in enumerate(self.W_) if d["g"] == g] for g in range(self.ng)}

    def geometry(self):
        A = self.A
        top, bottom = {}, {}
        G = [dict() for _ in A]
        WG = [dict() for _ in self.W_]
        # 縱向
        for ts in self.cols:
            y = 0.0
            for t in ts:
                top[t] = y - TITLE
                bottom[t] = top[t] - H
                for k, (kind, i) in enumerate(self.lane[t]):
                    if kind == "o":
                        G[i]["yo"] = bottom[t] - LANE * (k + 1)
                    else:
                        WG[i]["yi"] = bottom[t] - LANE * (k + 1)
                n = len(self.lane[t])
                y = bottom[t] - LANE * n - (0.08 if n else 0) - GAP
        # 通道軌道：依優先順序做區間著色
        tracks = {}
        for g in range(self.ng):
            occ = []
            for w in self.gprio[g]:
                ys = [G[i]["yo"] for i in self.W_[w]["members"]] + [WG[w]["yi"]]
                lo, hi = min(ys), max(ys)
                WG[w]["lo"], WG[w]["hi"] = lo, hi
                k = 0
                while any(kk == k and not (h < lo - 0.04 or l > hi + 0.04) for kk, l, h in occ):
                    k += 1
                occ.append((k, lo, hi))
                WG[w]["tr"] = k
            tracks[g] = 1 + max((k for k, _, _ in occ), default=-1)
        gw = [tracks[g] * CH + 2 * GUT_PAD for g in range(self.ng)]
        colw = [max(self.cells[t]["width"] for t in ts) for ts in self.cols]
        x0, x = [], gw[0]
        for k in range(len(self.cols)):
            x0.append(x)
            x += colw[k] + gw[k + 1]
        gx = [0.0] + [x0[k] + colw[k] for k in range(len(self.cols))]
        for w, d in enumerate(self.W_):
            g = d["g"]
            if d["iside"] == "L":       # 目標在通道右側
                WG[w]["xc"] = gx[g] + GUT_PAD + (tracks[g] - 1 - WG[w]["tr"]) * CH
            else:
                WG[w]["xc"] = gx[g] + GUT_PAD + WG[w]["tr"] * CH
            for i in d["members"]:
                G[i]["xc"] = WG[w]["xc"]
        # 格子內的 x：同一格的端點，左側者 x 遞增↔車道遞深，右側者 x 遞減↔車道遞深
        for t in self.lane:
            depth = {e: k for k, e in enumerate(self.lane[t])}
            groups = {}
            for kind, i in self.lane[t]:
                a = A[i] if kind == "o" else self.W_[i]
                cell = a["col"] if kind == "o" else a["dcol"]
                side = a["oside"] if kind == "o" else a["iside"]
                groups.setdefault(cell, []).append((side, depth[(kind, i)], kind, i))
            col = self.col_of[t]
            for cell, lst in groups.items():
                cx, w = self.cells[t]["cells"][cell]
                cx += x0[col]
                L = sorted([e for e in lst if e[0] == "L"], key=lambda e: e[1])
                R = sorted([e for e in lst if e[0] == "R"], key=lambda e: -e[1])
                seq = L + R
                for k, (_, _, kind, i) in enumerate(seq):
                    if kind == "o":
                        G[i]["xo"] = cx + w * (k + 1) / (len(seq) + 1)
                    else:
                        WG[i]["xi"] = cx + w * (k + 1) / (len(seq) + 1)
        for i, a in enumerate(A):
            G[i]["sy"] = bottom[a["src"]]
        for w, d in enumerate(self.W_):
            WG[w]["ty"] = bottom[d["dst"]]
        self.G, self.WG, self.top, self.x0, self.W = G, WG, top, x0, x
        self.Hh = -min(min(g["lo"] for g in WG), min(g["yo"] for g in G))
        return G

    def segments(self):
        Hs, Vs = [], []
        for i, (a, g) in enumerate(zip(self.A, self.G)):
            w = a["w"]
            Vs.append((g["xo"], g["yo"], g["sy"], w))
            Hs.append((g["yo"], min(g["xo"], g["xc"]), max(g["xo"], g["xc"]), w))
        for w, g in enumerate(self.WG):
            Vs.append((g["xc"], g["lo"], g["hi"], w))
            Hs.append((g["yi"], min(g["xc"], g["xi"]), max(g["xc"], g["xi"]), w))
            Vs.append((g["xi"], g["yi"], g["ty"], w))
        return np.array(Hs), np.array(Vs)

    def cost(self):
        self.geometry()
        Hs, Vs = self.segments()
        e = 1e-6
        X = ((Vs[None, :, 0] > Hs[:, None, 1] + e) & (Vs[None, :, 0] < Hs[:, None, 2] - e) &
             (Hs[:, None, 0] > Vs[None, :, 1] + e) & (Hs[:, None, 0] < Vs[None, :, 2] - e) &
             (Hs[:, None, 3] != Vs[None, :, 3]))
        cross = int(X.sum())
        self.ntrack = 0
        length = float((Hs[:, 2] - Hs[:, 1]).sum() + (Vs[:, 2] - Vs[:, 1]).sum())
        area = self.W * self.Hh
        return cross * 10 + length * 0.05 + area * 0.02, cross

    def heuristic(self):
        """起始解：來源在上方的箭頭用淺車道、下方的用深車道；距離近的走內側軌道。"""
        pos = {t: (k, r) for k, ts in enumerate(self.cols) for r, t in enumerate(ts)}
        def other(t, kind, i):
            a = self.A[i]
            o = a["dst"] if kind == "o" else a["src"]
            return pos[o][1] - pos[t][1]
        for t in self.lane:
            self.lane[t].sort(key=lambda e: (other(t, *e) > 0, abs(other(t, *e)) if other(t, *e) <= 0 else -other(t, *e)))
        for g in self.gprio:
            self.gprio[g].sort(key=lambda w: (self.col_of[self.A[w]["src"]] != self.col_of[self.A[w]["dst"]],
                                              abs(pos[self.A[w]["src"]][1] - pos[self.A[w]["dst"]][1])))

    def optimize(self, iters=12000):
        if self.seed % 2 == 0:
            self.heuristic()
        cur, _ = self.cost()
        best = (cur, self.snapshot())
        T = 5.0
        for it in range(iters):
            T = 8.0 * (1 - it / iters) ** 2 + 0.01
            r = random.random()
            if r < 0.55:
                t = random.choice([t for t in self.lane if len(self.lane[t]) > 1])
                L = self.lane[t]
                old = list(L)
                i, j = random.sample(range(len(L)), 2)
                if random.random() < 0.5:
                    L[i], L[j] = L[j], L[i]
                else:
                    L.insert(j, L.pop(i))
                undo = lambda L=L, old=old: L.__setitem__(slice(None), old)
            elif r < 0.85:
                g = random.choice([g for g in self.gprio if len(self.gprio[g]) > 1])
                L = self.gprio[g]
                old = list(L)
                i, j = random.sample(range(len(L)), 2)
                L.insert(j, L.pop(i))
                undo = lambda L=L, old=old: L.__setitem__(slice(None), old)
            else:
                L = random.choice(self.cols)
                i = random.randrange(len(L) - 1)
                L[i], L[i + 1] = L[i + 1], L[i]
                undo = lambda L=L, i=i: L.__setitem__(slice(None), self._sw(L, i, i + 1))
            new, _ = self.cost()
            if new <= cur or random.random() < math.exp((cur - new) / T):
                cur = new
                if cur < best[0]:
                    best = (cur, self.snapshot())
            else:
                undo()
        self.restore(best[1])
        return self.cost()

    @staticmethod
    def _sw(L, i, j):
        L = list(L)
        L[i], L[j] = L[j], L[i]
        return L

    def snapshot(self):
        return ({t: list(v) for t, v in self.lane.items()}, {g: list(v) for g, v in self.gprio.items()},
                [list(c) for c in self.cols])

    def restore(self, s):
        self.lane = {t: list(v) for t, v in s[0].items()}
        self.gprio = {g: list(v) for g, v in s[1].items()}
        self.cols = [list(c) for c in s[2]]

    def render(self):
        self.geometry()
        o = [r"\documentclass[tikz,border=3pt]{standalone}", r"\usetikzlibrary{arrows.meta}",
             r"\begin{document}\fontsize{7}{8.5}\selectfont\ttfamily",
             r"\begin{tikzpicture}[line width=0.4pt, cell/.style={draw, minimum height=%.2fcm, inner sep=0pt, anchor=north west}]" % H]
        for t, b in self.cells.items():
            x0 = self.x0[self.col_of[t]]
            o.append(r"\node[anchor=south west, inner sep=0pt] at (%.3f,%.3f) {\textbf{%s}};"
                     % (x0, self.top[t] + 0.08, tex(t.upper())))
            for n, (cx, w) in b["cells"].items():
                lab = r"\underline{%s}" % tex(n) if n in b["pk"] else tex(n)
                o.append(r"\node[cell, minimum width=%.3fcm] at (%.3f,%.3f) {%s};" % (w, x0 + cx, self.top[t], lab))
        for w, (d, g) in enumerate(zip(self.W_, self.WG)):
            dash = ", dashed" if d["cascade"] else ""
            far = g["lo"] if abs(g["lo"] - g["yi"]) > abs(g["hi"] - g["yi"]) else g["hi"]
            o.append(r"\draw[-{Latex[length=1.6mm,width=1.2mm]}%s] (%.3f,%.3f) |- (%.3f,%.3f) -- (%.3f,%.3f);"
                     % (dash, g["xc"], far, g["xi"], g["yi"], g["xi"], g["ty"]))
            if abs(g["hi"] - g["lo"]) > 1e-6 and not (min(abs(far - g["lo"]), abs(far - g["hi"])) < 1e-9 and
                                                      (g["yi"] in (g["lo"], g["hi"]))):
                o.append(r"\draw[%s] (%.3f,%.3f) -- (%.3f,%.3f);" % (dash.lstrip(", "), g["xc"], g["lo"], g["xc"], g["hi"]))
            for i in d["members"]:
                a = self.G[i]
                o.append(r"\draw[%s] (%.3f,%.3f) |- (%.3f,%.3f);" % (dash.lstrip(", "), a["xo"], a["sy"], a["xc"], a["yo"]))
                end = abs(a["yo"] - g["lo"]) < 1e-9 or abs(a["yo"] - g["hi"]) < 1e-9
                if len(d["members"]) > 1 and not end:
                    o.append(r"\fill (%.3f,%.3f) circle (1.3pt);" % (a["xc"], a["yo"]))
        o += [r"\end{tikzpicture}", r"\end{document}"]
        return "\n".join(o)


def run(args):
    seed, iters = args
    m = Model(parse(), seed=seed)
    cost, cross = m.optimize(iters=iters)
    return cost, cross, seed, m.snapshot()


CACHE = Path(__file__).with_name("schema_overview_layout.json")


def signature(m):
    return sorted([a["src"], a["col"], a["dst"], a["dcol"], a["cascade"]] for a in m.A)


def search(seeds, iters):
    from multiprocessing import Pool
    with Pool(min(10, len(seeds))) as p:
        res = p.map(run, [(s, iters) for s in seeds])
    for cost, cross, seed, _ in sorted(res):
        print(f"  seed {seed}: 交叉 {cross}、成本 {cost:.1f}")
    return min(res, key=lambda r: (r[1], r[0], r[2]))


def make(out_pdf, build_dir, seeds=range(32), iters=150000, force=False):
    """排法存在 schema_overview_layout.json；外部鍵沒變就直接沿用，否則（或 force）重新搜尋（數分鐘）。
    回傳 (箭頭數, 交叉數, 寬, 高)。"""
    import json
    m = Model(parse())
    cached = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else None
    if force or not cached or cached["signature"] != signature(m):
        print("搜尋 Schema 總覽的排法……")
        _, _, seed, snap = search(seeds, iters)
        lane = {t: [list(e) for e in v] for t, v in snap[0].items()}
        cached = dict(signature=signature(m), seed=seed, lane=lane,
                      gprio={str(g): v for g, v in snap[1].items()}, cols=snap[2])
        CACHE.write_text(json.dumps(cached, ensure_ascii=False, indent=1), encoding="utf-8")
    m.restore(({t: [tuple(e) for e in v] for t, v in cached["lane"].items()},
               {int(g): v for g, v in cached["gprio"].items()}, cached["cols"]))
    _, cross = m.cost()
    src = Path(build_dir) / "schema_overview.tex"
    src.write_text(m.render(), encoding="utf-8")
    subprocess.run(["tectonic", "--chatter", "minimal", "-o", str(build_dir), str(src)], check=True)
    Path(out_pdf).write_bytes((Path(build_dir) / "schema_overview.pdf").read_bytes())
    return len(m.A), cross, m.W, m.Hh


if __name__ == "__main__":
    import tempfile
    from ddl import ROOT
    out = ROOT / "report/report_LaTex/figures/schema_overview.pdf"
    import sys
    n, cross, w, h = make(out, tempfile.mkdtemp(prefix="schema_"), force="--search" in sys.argv)
    print("wrote", out.relative_to(ROOT), f"({n} 條箭頭、交叉 {cross} 處、寬高比 {w / h:.2f})")
