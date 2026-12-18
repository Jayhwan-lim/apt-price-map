"""Numbers for the "입주장 할인은 진짜 있나" post.

Question: is a brand-new complex cheaper during its move-in period (the
first months after use approval, when many owners must sell or find
tenants at once) than a year or two later?

Targets: Seoul and Gyeonggi complexes of MIN_UNITS+ households whose
use-approval (occupancy) month on the map falls in OCC_RANGE, so every
target has at least 24 months of trades after move-in. Mixed-use towers
(FAR above MIXED_FAR) and land-lease complexes are left out, and duplicate
records of one complex (same dong, households and FAR under two names)
are merged as in blog_newbuild.py.

Price measure: arm's-length trades only (direct and cancelled excluded),
price per m2 of exclusive area, units of 50-100 m2.

Market adjustment: each trade is divided by a quarterly district index
(sgg code). The index is chained from complexes that are at least
STOCK_AGE years past occupancy (so new complexes never set their own
benchmark): for each pair of consecutive quarters it takes the median log
change of complex-band medians present in both. Thin districts fall back
to the province (Seoul / Gyeonggi) index for that quarter.

Phases, in months since the occupancy month: move-in 0-5, 6-11, 12-23,
24-35. For each complex the median adjusted price in each phase (MIN_N+
trades) is compared with its own move-in median. Reported: median of
complex ratios, share of complexes cheaper at move-in, by province, size
tier and occupancy era; the raw (unadjusted) ratio; trade counts by phase;
and the largest complexes as examples.
Prints the markdown tables the post uses.
"""

import json
import math
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
OCC_RANGE = ("201001", "202411")
LAST_DATE = "20261218"
AREA = (50, 100)
MIN_UNITS = 300
MIXED_FAR = 500
STOCK_AGE = 4  # years past occupancy for index complexes
MIN_PAIRS = 5  # complex-bands for a district quarter step
MIN_N = 5  # trades per phase
EX_N = 30  # move-in trades for the example table
PHASES = ((0, 5, "입주 0~5개월"), (6, 11, "6~11개월"), (12, 23, "12~23개월"), (24, 35, "24~35개월"))


def clean(r):
    return not r[4] and not r[5] and r[1] and r[3]


def pct(x):
    return f"{x * 100:+.1f}%".replace("+-", "-")


def link(r):
    return f"[{r['nm']}]({SITE}#k={quote(r['key'], safe='')})"


def mon(yyyymm):
    return int(yyyymm[:4]) * 12 + int(yyyymm[4:6]) - 1


def qtr(d):
    return int(d[:4]) * 4 + (int(d[4:6]) - 1) // 3


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    trades, rows = {}, []
    for c in cxs:
        if c["sido"][:2] not in ("서울", "경기") or "토지임대" in c["nm"]:
            continue
        m = met.get(c["key"], {})
        occ = m.get("occ") or ""
        if not (len(occ) == 6 and occ.isdigit()):
            continue
        if c["code"] not in trades:
            trades[c["code"]] = json.loads(
                (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
        tr = []
        for r in trades[c["code"]].get(str(c["id"]), []):
            if clean(r) and AREA[0] <= r[1] <= AREA[1] and r[0] <= LAST_DATE:
                tr.append((r[0], round(r[1]), r[3] / r[1]))
        rows.append({"key": c["key"], "nm": c["nm"], "sido": c["sido"][:2], "sgg": c["sgg"],
                     "code": c["code"], "umd": c["umd"], "units": m.get("units") or 0,
                     "far": m.get("far"), "occ": occ, "tr": tr})
    groups = defaultdict(list)
    for r in rows:
        groups[(r["sgg"], r["umd"], r["units"], round(r["far"] or 0, 1))].append(r)
    return [max(g, key=lambda r: len(r["tr"])) for g in groups.values()]


def build_index(rows):
    """{(scope, quarter): log level}; scope is a sgg code or a province."""
    cells = defaultdict(list)  # (scope, complex-band, quarter) -> ppm
    for r in rows:
        if r["far"] and r["far"] > MIXED_FAR:
            continue
        stock_from = mon(r["occ"]) + STOCK_AGE * 12
        for d, a, v in r["tr"]:
            if mon(d[:6]) < stock_from:
                continue
            for scope in (r["code"], r["sido"]):
                cells[(scope, (r["key"], a), qtr(d))].append(v)
    by_scope = defaultdict(lambda: defaultdict(dict))  # scope -> cb -> q -> median
    for (scope, cb, q), v in cells.items():
        by_scope[scope][cb][q] = math.log(st.median(v))
    index = {}
    q0, q1 = qtr("20060101"), qtr(LAST_DATE)
    for scope, cbs in by_scope.items():
        level, lvl = {q0: 0.0}, 0.0
        for q in range(q0 + 1, q1 + 1):
            ch = [s[q] - s[q - 1] for s in cbs.values() if q in s and q - 1 in s]
            if len(ch) >= MIN_PAIRS:
                lvl += st.median(ch)
                level[q] = lvl
            else:
                level[q] = None  # filled from the province below
        index[scope] = level
    # fill thin district quarters with the province's step
    for r in rows:
        lv, pv = index.get(r["code"]), index[r["sido"]]
        if lv is None:
            index[r["code"]] = dict(pv)
            continue
        prev = 0.0
        for q in range(q0 + 1, q1 + 1):
            if lv[q] is None:
                lv[q] = prev + (pv[q] - pv[q - 1])
            prev = lv[q]
    return index


def analyse(rows, index):
    out = []
    lo, hi = mon(OCC_RANGE[0]), mon(OCC_RANGE[1])
    for r in rows:
        if r["units"] < MIN_UNITS or (r["far"] and r["far"] > MIXED_FAR):
            continue
        o = mon(r["occ"])
        if not lo <= o <= hi:
            continue
        lv = index[r["code"]]
        ph_adj, ph_raw = defaultdict(list), defaultdict(list)
        for d, a, v in r["tr"]:
            k = mon(d[:6]) - o
            for i, (a0, a1, _) in enumerate(PHASES):
                if a0 <= k <= a1:
                    ph_adj[i].append(v / math.exp(lv[qtr(d)]))
                    ph_raw[i].append(v)
        if len(ph_adj[0]) < MIN_N:
            continue
        base_a, base_r = st.median(ph_adj[0]), st.median(ph_raw[0])
        res = {"r": r, "n": {i: len(ph_adj[i]) for i in range(len(PHASES))}, "adj": {}, "raw": {}}
        for i in range(1, len(PHASES)):
            if len(ph_adj[i]) >= MIN_N:
                res["adj"][i] = st.median(ph_adj[i]) / base_a - 1
                res["raw"][i] = st.median(ph_raw[i]) / base_r - 1
        out.append(res)
    return out


def profile(rows, index):
    """Median adjusted price by 3-month bin since occupancy, vs. months 0-5."""
    lo, hi = mon(OCC_RANGE[0]), mon(OCC_RANGE[1])
    bins = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r["units"] < MIN_UNITS or (r["far"] and r["far"] > MIXED_FAR):
            continue
        o = mon(r["occ"])
        if not lo <= o <= hi:
            continue
        lv, ph = index[r["code"]], defaultdict(list)
        for d, a, v in r["tr"]:
            k = mon(d[:6]) - o
            if 0 <= k < 36:
                ph[k // 3].append(v / math.exp(lv[qtr(d)]))
        base = ph[0] + ph[1]
        if len(base) < MIN_N:
            continue
        bm = st.median(base)
        for i in range(12):
            if len(ph[i]) >= 3:
                for scope in ("전체", r["sido"]):
                    bins[scope][i].append(st.median(ph[i]) / bm - 1)
    print("\nprofile: 3-month bins vs months 0-5 (bins need 3+ trades)")
    print("| 입주 후 | 전체 | 서울 | 경기 |\n|---|---:|---:|---:|")
    for i in range(2, 12):
        cells = [f"{pct(st.median(bins[s][i]))} ({len(bins[s][i])})" if len(bins[s][i]) >= 15 else "-"
                 for s in ("전체", "서울", "경기")]
        print(f"| {i * 3}~{i * 3 + 2}개월 | " + " | ".join(cells) + " |")


def first_trade(rows):
    """How soon after occupancy the first apartment trade shows up."""
    lo, hi = mon(OCC_RANGE[0]), mon(OCC_RANGE[1])
    acc = defaultdict(list)
    for r in rows:
        if r["units"] < MIN_UNITS or (r["far"] and r["far"] > MIXED_FAR):
            continue
        o = mon(r["occ"])
        if lo <= o <= hi:
            offs = [mon(d[:6]) - o for d, _, _ in r["tr"]]
            acc[r["sido"]].append(min(offs) if offs else 999)
    for s, f in acc.items():
        print(f"{s}: {len(f)} complexes, first 50-100m2 trade within 0-5 months {sum(x <= 5 for x in f) / len(f) * 100:.0f}%, "
              f"none within 12 months {sum(x > 11 for x in f) / len(f) * 100:.0f}%")


def summary(res, title, groups):
    print(f"\n{title}")
    print("| 구분 | 단지 | 6~11개월 | 12~23개월 | 24~35개월 | 입주 때가 더 쌌던 단지(12~23개월 기준) |")
    print("|---|---:|---:|---:|---:|---:|")
    for lab, fn in groups:
        g = [x for x in res if fn(x["r"])]
        cells = []
        for i in (1, 2, 3):
            v = [x["adj"][i] for x in g if i in x["adj"]]
            cells.append(f"{pct(st.median(v))}" if len(v) >= 15 else "-")
        v2 = [x["adj"][2] for x in g if 2 in x["adj"]]
        share = f"{sum(v > 0 for v in v2) / len(v2) * 100:.0f}% ({len(v2)})" if len(v2) >= 15 else "-"
        print(f"| {lab} | {len(g)} | " + " | ".join(cells) + f" | {share} |")


def main():
    rows = load()
    index = build_index(rows)
    res = analyse(rows, index)
    print(f"targets: occupancy {OCC_RANGE[0]}~{OCC_RANGE[1]}, {MIN_UNITS}+ households, "
          f"{MIN_N}+ trades in months 0-5: {len(res)} complexes "
          f"(Seoul {sum(x['r']['sido'] == '서울' for x in res)}, Gyeonggi {sum(x['r']['sido'] == '경기' for x in res)}); "
          f"trades through {LAST_DATE}")
    print("trades by phase:", {PHASES[i][2]: sum(x["n"][i] for x in res) for i in range(len(PHASES))})

    first_trade(rows)
    profile(rows, index)
    every = lambda r: True
    summary(res, "adjusted (district index) by province", [
        ("전체", every), ("서울", lambda r: r["sido"] == "서울"), ("경기", lambda r: r["sido"] == "경기")])
    summary(res, "by size", [
        ("300~999세대", lambda r: r["units"] < 1000), ("1,000~1,999세대", lambda r: 1000 <= r["units"] < 2000),
        ("2,000세대 이상", lambda r: r["units"] >= 2000)])
    summary(res, "by occupancy era", [
        ("2010~2014년 입주", lambda r: r["occ"] < "201501"),
        ("2015~2019년 입주", lambda r: "201501" <= r["occ"] < "202001"),
        ("2020~2024년 입주", lambda r: r["occ"] >= "202001")])

    gg = lambda f: (lambda r: r["sido"] == "경기" and f(r))
    summary(res, "Gyeonggi only, by era and size", [
        ("경기 2010~2014년 입주", gg(lambda r: r["occ"] < "201501")),
        ("경기 2015~2019년 입주", gg(lambda r: "201501" <= r["occ"] < "202001")),
        ("경기 2020~2024년 입주", gg(lambda r: r["occ"] >= "202001")),
        ("경기 1,000세대 미만", gg(lambda r: r["units"] < 1000)),
        ("경기 1,000세대 이상", gg(lambda r: r["units"] >= 1000))])
    se = lambda f: (lambda r: r["sido"] == "서울" and f(r))
    summary(res, "Seoul only, by era", [
        ("서울 2010~2014년 입주", se(lambda r: r["occ"] < "201501")),
        ("서울 2015~2019년 입주", se(lambda r: "201501" <= r["occ"] < "202001")),
        ("서울 2020~2024년 입주", se(lambda r: r["occ"] >= "202001"))])

    print("\nraw (no market adjustment), 12-23 months vs move-in")
    for lab, fn in (("서울", lambda r: r["sido"] == "서울"), ("경기", lambda r: r["sido"] == "경기")):
        v = [x["raw"][2] for x in res if 2 in x["raw"] and fn(x["r"])]
        print(f"{lab}: {pct(st.median(v))} ({len(v)}), higher {sum(t > 0 for t in v) / len(v) * 100:.0f}%")

    v = [x["adj"][2] for x in res if 2 in x["adj"]]
    q = st.quantiles(v, n=4)
    print(f"\nadjusted 12-23m: IQR {pct(q[0])} ~ {pct(q[2])}, +5%+ {sum(t >= 0.05 for t in v) / len(v) * 100:.0f}%, "
          f"-5% or lower {sum(t <= -0.05 for t in v) / len(v) * 100:.0f}%")

    # share of a complex's first-36-month trades that happen in the move-in phase
    sh = [x["n"][0] / sum(x["n"].values()) for x in res if sum(x["n"].values()) >= 20]
    print(f"move-in share of first-36-month trades: median {st.median(sh) * 100:.0f}% ({len(sh)})")

    print(f"\nlargest complexes with {EX_N}+ move-in trades (by households)")
    print("| 단지 | 구·동 | 입주 | 세대 | 입주 0~5개월 거래 | 12~23개월 (실거래 그대로) | 12~23개월 (동네 시세 감안) |"
          "\n|---|---|---:|---:|---:|---:|---:|")
    for x in sorted((x for x in res if x["n"][0] >= EX_N and 2 in x["adj"]), key=lambda x: -x["r"]["units"])[:12]:
        r = x["r"]
        print(f"| {link(r)} | {r['sgg']} {r['umd']} | {r['occ'][:4]}.{r['occ'][4:]} | {r['units']:,} | {x['n'][0]} | "
              f"{pct(x['raw'][2])} | {pct(x['adj'][2])} |")


if __name__ == "__main__":
    main()
