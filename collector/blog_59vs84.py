"""Numbers for the "같은 단지 59㎡는 84㎡ 값의 몇 %일까" post.

For every Seoul and Gyeonggi complex that sells both a "59" unit
(exclusive area 55-62 m2) and an "84" unit (82-86 m2), compare the two in
the same complex, so location, age and brand cancel out:
  - price ratio  = median 59 price / median 84 price,
  - pyeong ratio = (59 price per m2) / (84 price per m2), using each side's
    median exclusive area, i.e. whether the small unit is dearer per m2.
Prices are medians of arm's-length trades (direct and cancelled excluded).

1. Cross-section: last 12 months of reports (W12), MIN_N+ trades on each
   side. Distribution, by 84 price level, by completion era, by gu, and the
   complexes with the highest / lowest ratio.
2. Trend: the same ratio per calendar year 2012-2026 (MIN_NY+ trades on
   each side in that year), median across complexes; also a balanced panel
   of complexes that qualify in both 2019 and the last 12 months.

Mixed-use towers (FAR above MIXED_FAR) and land-lease complexes are left
out; duplicate records of one complex (same dong, households and FAR under
two names) are merged. Prints the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W12 = ("20251129", "20261128")  # last 12 months of reports in the data
S59 = (55.0, 62.0)
S84 = (82.0, 86.0)
MIN_N = 5  # trades per side for the 12-month median
MIN_NY = 3  # trades per side for a calendar-year median
MIN_LIST = 8  # trades per side for the named top/bottom lists
MIXED_FAR = 500
YEARS = range(2012, 2027)


def clean(r):
    return not r[4] and not r[5]


def eok(v):
    return f"{v / 10000:.2f}억"


def pct(x):
    return f"{x * 100:.1f}%"


def link(r):
    return f"[{r['nm']}]({SITE}#k={quote(r['key'], safe='')})"


def completion_year(c, m):
    occ = m.get("occ") or ""
    if len(occ) >= 4 and occ[:4].isdigit():
        return int(occ[:4])
    return c.get("by")


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    by_code = defaultdict(list)
    for c in cxs:
        if c["sido"][:2] in ("서울", "경기") and "토지임대" not in c["nm"]:
            by_code[c["code"]].append(c)
    out = []
    for code, cs in by_code.items():
        f = ROOT / f"web/data/trades/{code}.json"
        if not f.exists():
            continue
        tr = json.loads(f.read_text())["complexes"]
        for c in cs:
            m = met.get(c["key"], {})
            if (m.get("far") or 0) > MIXED_FAR:
                continue
            rows = [r for r in tr.get(str(c["id"]), []) if clean(r)]
            r59 = [r for r in rows if S59[0] <= r[1] <= S59[1]]
            r84 = [r for r in rows if S84[0] <= r[1] <= S84[1]]
            if not r59 or not r84:
                continue
            out.append({
                "key": c["key"], "nm": c["nm"], "sido": c["sido"][:2],
                "sgg": c["sgg"], "gu": c.get("gu") or "", "umd": c["umd"],
                "year": completion_year(c, m), "units": m.get("units") or 0,
                "far": m.get("far") or 0, "r59": r59, "r84": r84,
            })
    return out


def side(rows, lo, hi):
    w = [r for r in rows if lo <= r[0] <= hi]
    if not w:
        return None
    return {"n": len(w), "p": st.median(r[3] for r in w), "a": st.median(r[1] for r in w)}


def pair(c, lo, hi, min_n):
    a, b = side(c["r59"], lo, hi), side(c["r84"], lo, hi)
    if not a or not b or a["n"] < min_n or b["n"] < min_n:
        return None
    return {"n59": a["n"], "n84": b["n"], "p59": a["p"], "p84": b["p"],
            "a59": a["a"], "a84": b["a"], "ratio": a["p"] / b["p"],
            "pyr": (a["p"] / a["a"]) / (b["p"] / b["a"])}


def dedupe(rows):
    groups = defaultdict(list)
    for r in rows:
        if r["units"]:
            groups[(r["sgg"], r["umd"], r["units"], round(r["far"], 1))].append(r)
        else:
            groups[(r["key"],)].append(r)
    return [max(g, key=lambda r: (r["n59"] + r["n84"], -len(r["nm"]))) for g in groups.values()]


def summary(rows, label):
    ra = [r["ratio"] for r in rows]
    py = [r["pyr"] for r in rows]
    q = st.quantiles(ra, n=4)
    return (f"| {label} | {len(rows):,} | {eok(st.median(r['p59'] for r in rows))} | "
            f"{eok(st.median(r['p84'] for r in rows))} | **{pct(st.median(ra))}** "
            f"({pct(q[0])}~{pct(q[2])}) | {pct(st.median(py))} | "
            f"{sum(p > 1 for p in py) / len(py) * 100:.0f}% |")


HEAD = ("| 구분 | 단지 | 59㎡ 중앙값 | 84㎡ 중앙값 | 59÷84 (중간 50%) | ㎡당 59÷84 | ㎡당 59가 더 비싼 곳 |\n"
        "|---|---:|---:|---:|---:|---:|---:|")


def main():
    base = load()
    cur = []
    for c in base:
        p = pair(c, *W12, MIN_N)
        if p:
            cur.append({**c, **p})
    cur = dedupe(cur)
    seoul = [r for r in cur if r["sido"] == "서울"]
    gg = [r for r in cur if r["sido"] == "경기"]
    print(f"window {W12}, complexes: seoul {len(seoul)}, gyeonggi {len(gg)}")
    print("trades seoul 59/84:", sum(r["n59"] for r in seoul), sum(r["n84"] for r in seoul))
    print("trades gg 59/84:", sum(r["n59"] for r in gg), sum(r["n84"] for r in gg))

    print("\n## overall\n" + HEAD)
    print(summary(seoul, "서울"))
    print(summary(gg, "경기"))

    print("\n## distribution of ratio (Seoul / Gyeonggi)")
    bins = [(0, .70), (.70, .75), (.75, .80), (.80, .85), (.85, .90), (.90, 9)]
    for lo, hi in bins:
        s = sum(lo <= r["ratio"] < hi for r in seoul)
        g = sum(lo <= r["ratio"] < hi for r in gg)
        print(f"| {lo:.2f}~{hi:.2f} | {s} ({s / len(seoul) * 100:.0f}%) | {g} ({g / len(gg) * 100:.0f}%) |")

    print("\n## by 84 price level\n" + HEAD)
    for sido, rows in (("서울", seoul), ("경기", gg)):
        for lo, hi, lab in ((0, 60000, "6억 미만"), (60000, 90000, "6~9억"), (90000, 150000, "9~15억"),
                            (150000, 250000, "15~25억"), (250000, 10**9, "25억 이상")):
            sub = [r for r in rows if lo <= r["p84"] < hi]
            if len(sub) >= 10:
                print(summary(sub, f"{sido} 84㎡ {lab}"))

    print("\n## by completion era (Seoul)\n" + HEAD)
    for lo, hi, lab in ((0, 1989, "1989년 이전"), (1990, 1999, "1990년대"), (2000, 2009, "2000년대"),
                        (2010, 2017, "2010~2017년"), (2018, 2100, "2018년 이후")):
        sub = [r for r in seoul if r["year"] and lo <= r["year"] <= hi]
        if len(sub) >= 10:
            print(summary(sub, lab))
    print("\n## by completion era (Gyeonggi)\n" + HEAD)
    for lo, hi, lab in ((0, 1999, "1999년 이전"), (2000, 2009, "2000년대"),
                        (2010, 2017, "2010~2017년"), (2018, 2100, "2018년 이후")):
        sub = [r for r in gg if r["year"] and lo <= r["year"] <= hi]
        if len(sub) >= 10:
            print(summary(sub, lab))

    print("\n## by Seoul gu (8+ complexes), sorted\n" + HEAD)
    by = defaultdict(list)
    for r in seoul:
        by[r["sgg"]].append(r)
    for g, rows in sorted(by.items(), key=lambda kv: -st.median(r["ratio"] for r in kv[1])):
        if len(rows) >= 8:
            print(summary(rows, g))

    print("\n## Gyeonggi cities (8+ complexes), sorted\n" + HEAD)
    by = defaultdict(list)
    for r in gg:
        by[r["sgg"]].append(r)
    for g, rows in sorted(by.items(), key=lambda kv: -st.median(r["ratio"] for r in kv[1])):
        if len(rows) >= 8:
            print(summary(rows, g))

    big = [r for r in seoul if r["n59"] >= MIN_LIST and r["n84"] >= MIN_LIST]
    lh = ("| 단지 | 구·동 | 준공 | 59㎡ (건) | 84㎡ (건) | 59÷84 | ㎡당 59÷84 |\n"
          "|---|---|---:|---:|---:|---:|---:|")
    def line(r):
        return (f"| {link(r)} | {r['sgg']} {r['umd']} | {r['year'] or '-'} | {eok(r['p59'])} ({r['n59']}) | "
                f"{eok(r['p84'])} ({r['n84']}) | {pct(r['ratio'])} | {pct(r['pyr'])} |")
    print(f"\n## Seoul highest ratio ({len(big)} complexes with {MIN_LIST}+ each)\n" + lh)
    for r in sorted(big, key=lambda r: -r["ratio"])[:10]:
        print(line(r))
    print("\n## Seoul lowest ratio\n" + lh)
    for r in sorted(big, key=lambda r: r["ratio"])[:10]:
        print(line(r))

    print("\n## trend by calendar year (median across complexes, all qualifying)")
    print("| 연도 | 서울 단지 | 서울 59÷84 | 서울 ㎡당 | 경기 단지 | 경기 59÷84 | 경기 ㎡당 |\n|---|---:|---:|---:|---:|---:|---:|")
    yearly = {}
    for y in YEARS:
        res = {"서울": [], "경기": []}
        for c in base:
            p = pair(c, f"{y}0101", f"{y}1231", MIN_NY)
            if p:
                res[c["sido"]].append({**c, **p})
        res = {k: dedupe(v) for k, v in res.items()}
        yearly[y] = res
        s, g = res["서울"], res["경기"]
        print(f"| {y} | {len(s)} | {pct(st.median(r['ratio'] for r in s))} | {pct(st.median(r['pyr'] for r in s))} | "
              f"{len(g)} | {pct(st.median(r['ratio'] for r in g))} | {pct(st.median(r['pyr'] for r in g))} |")

    print("\n## half-year trend (MIN_NY+ per side)")
    print("| 기간 | 서울 단지 | 서울 59÷84 | 경기 단지 | 경기 59÷84 |\n|---|---:|---:|---:|---:|")
    for y in (2024, 2025, 2026):
        for h, (a, b) in enumerate((("0101", "0630"), ("0701", "1231"))):
            res = {"서울": [], "경기": []}
            for c in base:
                p = pair(c, f"{y}{a}", f"{y}{b}", MIN_NY)
                if p:
                    res[c["sido"]].append({**c, **p})
            s, g = dedupe(res["서울"]), dedupe(res["경기"])
            print(f"| {y} {'상' if h == 0 else '하'}반기 | {len(s)} | {pct(st.median(r['ratio'] for r in s))} | "
                  f"{len(g)} | {pct(st.median(r['ratio'] for r in g))} |")

    print("\n## money gap 84 - 59 (median across complexes)")
    for sido, rows in (("서울", seoul), ("경기", gg)):
        print(sido, eok(st.median(r["p84"] - r["p59"] for r in rows)))
        for lo, hi in ((0, 90000), (90000, 150000), (150000, 250000), (250000, 10**9)):
            sub = [r for r in rows if lo <= r["p84"] < hi]
            if sub:
                print(f"  84 {lo}-{hi}: n={len(sub)} gap {eok(st.median(r['p84'] - r['p59'] for r in sub))}")

    print("\n## balanced panel: same complexes in 2019 / 2021 / 2023 / last 12 months")
    for sido, rows in (("서울", seoul), ("경기", gg)):
        now = {r["key"]: r for r in rows}
        keys = set(now)
        for y in (2019, 2021, 2023):
            keys &= {r["key"] for r in yearly[y][sido]}
        vals = [st.median(r["ratio"] for r in yearly[y][sido] if r["key"] in keys) for y in (2019, 2021, 2023)]
        print(f"{sido} n={len(keys)}: 2019 {pct(vals[0])}, 2021 {pct(vals[1])}, 2023 {pct(vals[2])}, "
              f"now {pct(st.median(now[k]['ratio'] for k in keys))}")


if __name__ == "__main__":
    main()
