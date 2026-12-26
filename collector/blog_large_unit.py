"""Numbers for the "40평대는 84㎡보다 얼마나 더 비쌀까" post.

Within the same complex, compare 84 m2-class units (exclusive area
A84 = 80-87 m2) with 40-pyeong-class units (exclusive area ALG = 110-140
m2, roughly 40-49 pyeong of supply area). Arm's-length trades only (direct
and cancelled excluded). A complex needs MIN_N trades of each class in a
period for its medians to count.

Reported, for Seoul and Gyeonggi:
  - last 12 months (W12): complexes, median price of each class, the
    40-pyeong / 84 price ratio (median over complexes, with the middle
    50%), the same ratio per m2, and the distribution of the ratio,
  - the ratio by calendar year since TREND_FROM (complex set changes by
    year; a fixed-panel version is also printed),
  - growth from 2016 and from 2021 to W12 for complexes with both classes
    in both periods: median multiple of each class, share where the large
    class rose more,
  - the ratio by price level of the 84 class (Seoul),
  - complexes with the smallest and largest ratios (for examples).
Duplicate complexes (same district, dong, households and FAR under two
names) are collapsed, keeping the one with the most trades.
Prints JSON-ish text plus the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W12 = ("20251222", "20261221")  # last 12 months of contracts in the data
A84 = (80.0, 87.0)
ALG = (110.0, 140.0)
MIN_N = 3
TREND_FROM = 2012
BASE_YEARS = (2016, 2021)
HALF_FROM = 2024  # half-year ratios from this year
SIDOS = {"서울특별시": "서울", "경기도": "경기"}


def clean(r):
    return not r[4] and not r[5]


def cls(area):
    if A84[0] <= area < A84[1]:
        return "84"
    if ALG[0] <= area < ALG[1]:
        return "lg"
    return None


def med(xs):
    return st.median(xs) if xs else None


def q(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    i = (len(xs) - 1) * p
    lo = int(i)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def eok(v):
    return f"{v / 10000:.2f}억"


def link(c):
    return f"[{c['nm']}]({SITE}#k={quote(c['key'], safe='')})"


def period_stats(rows):
    """rows: list of (area, amount). Returns per-class (median price,
    median price per m2, n) when both classes have MIN_N trades."""
    by = defaultdict(list)
    for a, amt in rows:
        k = cls(a)
        if k:
            by[k].append((a, amt))
    if len(by["84"]) < MIN_N or len(by["lg"]) < MIN_N:
        return None
    out = {}
    for k, v in by.items():
        out[k] = (med([x[1] for x in v]), med([x[1] / x[0] for x in v]),
                  len(v), med([x[0] for x in v]))
    return out


def main():
    cxs = [c for c in json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
           if c["sido"] in SIDOS]
    metrics = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    by_code = defaultdict(list)
    for c in cxs:
        by_code[c["code"]].append(c)

    recs = []
    for code, group in by_code.items():
        p = ROOT / "web/data/trades" / f"{code}.json"
        if not p.exists():
            continue
        tr = json.loads(p.read_text())["complexes"]
        for c in group:
            rows = [r for r in tr.get(str(c["id"]), []) if clean(r)]
            if not rows:
                continue
            per = defaultdict(list)
            for r in rows:
                d = r[0]
                if W12[0] <= d <= W12[1]:
                    per["now"].append((r[1], r[3]))
                y = int(d[:4])
                if y >= TREND_FROM:
                    per[y].append((r[1], r[3]))
                if y >= HALF_FROM:
                    per[f"{y}H{1 if d[4:6] <= '06' else 2}"].append((r[1], r[3]))
            stats = {k: period_stats(v) for k, v in per.items()}
            stats = {k: v for k, v in stats.items() if v}
            if not stats:
                continue
            m = metrics.get(c["key"], {})
            recs.append({"c": c, "s": stats, "units": m.get("units"),
                         "far": m.get("far"), "n": len(rows)})

    # Collapse duplicate complexes.
    groups = defaultdict(list)
    for r in recs:
        if r["units"] and r["far"]:
            gk = (r["c"]["code"], r["c"]["umd"], r["units"], round(r["far"], 1))
        else:
            gk = (r["c"]["key"],)
        groups[gk].append(r)
    recs = [max(g, key=lambda r: r["n"]) for g in groups.values()]
    dups = sum(len(g) - 1 for g in groups.values())
    print(f"duplicates collapsed: {dups}")

    def ratio(s):
        return s["lg"][0] / s["84"][0]

    def ratio_m2(s):
        return s["lg"][1] / s["84"][1]

    # 1. Last 12 months.
    print("\n## last 12 months", W12)
    print("| 구분 | 단지 | 84㎡ 중앙값 | 40평대 중앙값 | 40평대÷84 (중간 50%) | ㎡당 40평대÷84 | ㎡당 40평대가 더 싼 곳 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    now = {}
    for sido, lab in SIDOS.items():
        rs = [r for r in recs if r["c"]["sido"] == sido and "now" in r["s"]]
        now[lab] = rs
        rr = [ratio(r["s"]["now"]) for r in rs]
        rm = [ratio_m2(r["s"]["now"]) for r in rs]
        p84 = med([r["s"]["now"]["84"][0] for r in rs])
        plg = med([r["s"]["now"]["lg"][0] for r in rs])
        cheaper = sum(1 for x in rm if x < 1) / len(rm)
        n84 = sum(r["s"]["now"]["84"][2] for r in rs)
        nlg = sum(r["s"]["now"]["lg"][2] for r in rs)
        alg = med([r["s"]["now"]["lg"][3] for r in rs])
        print(f"| {lab} | {len(rs)} | {eok(p84)} | {eok(plg)} | **{med(rr):.2f}배** "
              f"({q(rr, .25):.2f}~{q(rr, .75):.2f}) | {med(rm) * 100:.1f}% | {cheaper:.0%} |"
              f"  <!-- trades 84={n84} lg={nlg} lg area med={alg:.1f} -->")

    print("\n| 40평대÷84 | 서울 | 경기 |\n|---|---:|---:|")
    edges = [(0, 1.1, "1.1배 미만"), (1.1, 1.2, "1.1~1.2배"), (1.2, 1.3, "1.2~1.3배"),
             (1.3, 1.4, "1.3~1.4배"), (1.4, 1.5, "1.4~1.5배"), (1.5, 9, "1.5배 이상")]
    for lo, hi, lab in edges:
        cells = []
        for k in ("서울", "경기"):
            rr = [ratio(r["s"]["now"]) for r in now[k]]
            c = sum(1 for x in rr if lo <= x < hi)
            cells.append(f"{c}곳 ({c / len(rr):.0%})")
        print(f"| {lab} | {cells[0]} | {cells[1]} |")

    for k in ("서울", "경기"):
        le = sum(1 for r in now[k] if r["s"]["now"]["lg"][0] <= r["s"]["now"]["84"][0])
        print(f"40-pyeong median <= 84 median {k}: {le}")

    # Area ratio for reference: what 1.0 per-m2 parity would imply.
    for k in ("서울", "경기"):
        ar = [r["s"]["now"]["lg"][3] / r["s"]["now"]["84"][3] for r in now[k]]
        print(f"area ratio {k}: {med(ar):.2f}")

    # 2. Trend by year.
    print("\n## by year (all complexes with both classes that year)")
    print("| 연도 | 서울 단지 | 서울 40평대÷84 | 서울 ㎡당 | 경기 단지 | 경기 40평대÷84 | 경기 ㎡당 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for y in range(TREND_FROM, 2027):
        cells = []
        for sido in SIDOS:
            rs = [r["s"][y] for r in recs if r["c"]["sido"] == sido and y in r["s"]]
            cells += [str(len(rs)), f"{med([ratio(s) for s in rs]):.2f}배",
                      f"{med([ratio_m2(s) for s in rs]) * 100:.1f}%"]
        print(f"| {y} | " + " | ".join(cells) + " |")

    print("\n## by half year")
    print("| 기간 | 서울 단지 | 서울 40평대÷84 | 서울 ㎡당 | 경기 단지 | 경기 40평대÷84 | 경기 ㎡당 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for y in range(HALF_FROM, 2027):
        for h in (1, 2):
            k = f"{y}H{h}"
            cells = []
            for sido in SIDOS:
                rs = [r["s"][k] for r in recs if r["c"]["sido"] == sido and k in r["s"]]
                cells += [str(len(rs)), f"{med([ratio(s) for s in rs]):.2f}배",
                          f"{med([ratio_m2(s) for s in rs]) * 100:.1f}%"]
            print(f"| {y}년 {'상' if h == 1 else '하'}반기 | " + " | ".join(cells) + " |")

    # Fixed panel: complexes with both classes in every one of these years.
    panel_years = [2012, 2014, 2016, 2018, 2020, 2021, 2022, 2024, 2026]
    print("\n## fixed panel", panel_years)
    for sido, lab in SIDOS.items():
        rs = [r for r in recs if r["c"]["sido"] == sido and all(y in r["s"] for y in panel_years)]
        line = " | ".join(f"{y}:{med([ratio(r['s'][y]) for r in rs]):.2f}" for y in panel_years)
        print(f"{lab} n={len(rs)} | {line}")

    # 3. Growth from base years.
    print("\n## growth to last 12 months")
    print("| 기준 | 구분 | 단지 | 84㎡ 그때→지금 | 84㎡ 배수 | 40평대 그때→지금 | 40평대 배수 | 40평대가 더 오른 곳 |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for by in BASE_YEARS:
        for sido, lab in SIDOS.items():
            rs = [r for r in recs if r["c"]["sido"] == sido and by in r["s"] and "now" in r["s"]]
            g84 = [r["s"]["now"]["84"][0] / r["s"][by]["84"][0] for r in rs]
            glg = [r["s"]["now"]["lg"][0] / r["s"][by]["lg"][0] for r in rs]
            more = sum(1 for a, b in zip(g84, glg) if b > a) / len(rs)
            b84 = med([r["s"][by]["84"][0] for r in rs])
            n84 = med([r["s"]["now"]["84"][0] for r in rs])
            blg = med([r["s"][by]["lg"][0] for r in rs])
            nlg = med([r["s"]["now"]["lg"][0] for r in rs])
            print(f"| {by}년 | {lab} | {len(rs)} | {eok(b84)}→{eok(n84)} | {med(g84):.2f}배 | "
                  f"{eok(blg)}→{eok(nlg)} | {med(glg):.2f}배 | {more:.0%} |")

    # 4. By 84 price level (Seoul and Gyeonggi), last 12 months.
    print("\n## by 84 price level")
    print("| 84㎡ 값 | 서울 단지 | 서울 40평대÷84 | 서울 ㎡당 | 경기 단지 | 경기 40평대÷84 | 경기 ㎡당 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    levels = [(0, 50000, "5억 미만"), (50000, 100000, "5억~10억"), (100000, 150000, "10억~15억"),
              (150000, 200000, "15억~20억"), (200000, 300000, "20억~30억"), (300000, 10**7, "30억 이상")]
    for lo, hi, lab in levels:
        cells = []
        for k in ("서울", "경기"):
            rs = [r["s"]["now"] for r in now[k] if lo <= r["s"]["now"]["84"][0] < hi]
            if len(rs) < 5:
                cells += [str(len(rs)), "-", "-"]
                continue
            cells += [str(len(rs)), f"{med([ratio(s) for s in rs]):.2f}배",
                      f"{med([ratio_m2(s) for s in rs]) * 100:.1f}%"]
        print(f"| {lab} | " + " | ".join(cells) + " |")

    # 5. By completion era, last 12 months.
    print("\n## by completion era")
    eras = [(0, 1990, "1989년 이전"), (1990, 2000, "1990년대"), (2000, 2010, "2000년대"),
            (2010, 2018, "2010~2017년"), (2018, 3000, "2018년 이후")]
    print("| 준공 | 서울 단지 | 서울 40평대÷84 | 서울 ㎡당 | 경기 단지 | 경기 40평대÷84 | 경기 ㎡당 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for lo, hi, lab in eras:
        cells = []
        for k in ("서울", "경기"):
            rs = [r["s"]["now"] for r in now[k] if r["c"].get("by") and lo <= r["c"]["by"] < hi]
            if len(rs) < 5:
                cells += [str(len(rs)), "-", "-"]
                continue
            cells += [str(len(rs)), f"{med([ratio(s) for s in rs]):.2f}배",
                      f"{med([ratio_m2(s) for s in rs]) * 100:.1f}%"]
        print(f"| {lab} | " + " | ".join(cells) + " |")

    # 6. Examples: Seoul complexes with at least 5 trades each class.
    print("\n## examples (Seoul, 5+ trades each class, last 12 months)")
    ex = [r for r in now["서울"] if r["s"]["now"]["84"][2] >= 5 and r["s"]["now"]["lg"][2] >= 5]
    ex.sort(key=lambda r: ratio(r["s"]["now"]))
    print(f"examples pool: {len(ex)}")
    hdr = ("| 단지 | 구 | 준공 | 84㎡ (건) | 40평대 (건) | 40평대 전용 | 40평대÷84 | ㎡당 |\n"
           "|---|---|---:|---:|---:|---:|---:|---:|")
    for title, sel in (("smallest", ex[:10]), ("largest", ex[-10:][::-1])):
        print(f"\n### {title}\n{hdr}")
        for r in sel:
            s = r["s"]["now"]
            c = r["c"]
            print(f"| {link(c)} ({c['umd']}) | {c['sgg']} | {c.get('by') or '-'} | "
                  f"{eok(s['84'][0])} ({s['84'][2]}) | {eok(s['lg'][0])} ({s['lg'][2]}) | "
                  f"{s['lg'][3]:.0f}㎡ | {ratio(s):.2f}배 | {ratio_m2(s) * 100:.0f}% |")

    # Seoul by gu (10+ complexes).
    print("\n## Seoul by gu (8+ complexes)")
    gu = defaultdict(list)
    for r in now["서울"]:
        gu[r["c"]["sgg"]].append(r["s"]["now"])
    rows = [(k, len(v), med([ratio(s) for s in v]), med([s["84"][0] for s in v]),
             med([ratio_m2(s) for s in v])) for k, v in gu.items() if len(v) >= 8]
    rows.sort(key=lambda x: x[2])
    print("| 구 | 단지 | 84㎡ 중앙값 | 40평대÷84 | ㎡당 |\n|---|---:|---:|---:|---:|")
    for k, n, rr, p, rm in rows:
        print(f"| {k} | {n} | {eok(p)} | {rr:.2f}배 | {rm * 100:.1f}% |")


if __name__ == "__main__":
    main()
