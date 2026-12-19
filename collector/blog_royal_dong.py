"""Numbers for the "로얄동은 얼마나 더 받을까" post.

The trade feed carries the building (dong) of each trade from 2023 on. For
every arm's-length trade (direct and cancelled excluded) in Seoul and
Gyeonggi from W[0], on floor REF_FROM or higher and below the complex's top
floor (floor effects are covered in the 1st-floor post), compute its gap to
the median of the other such trades in the same complex and unit type (map
area band, within BAND_M2) contracted within WINDOW_DAYS days either side.
The reference mixes all buildings, so a building's median gap is how much
above or below the complex it trades.

A complex/unit-type "cell" qualifies when at least MIN_DONGS buildings each
have MIN_PER_DONG gaps. For each cell:
  - spread = best building median gap - worst building median gap,
  - noise baseline: the same spread after shuffling building labels within
    the cell (SHUFFLES times, seeded), so pure sampling noise is visible,
  - persistence: building scores from 2023-24 vs 2025-26 trades (each half
    with MIN_HALF gaps per building), rank correlation per cell and whether
    the top building stays above the cell median.
Also reported: spread by region, complex size, era and price level, floor
difference between best and worst buildings (a check that the gap is not
just height), and example complexes with the widest stable spreads.
"""

import json
import random
import re
import statistics as st
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W = ("20230101", "20261219")
SPLIT = "20250101"
BAND_M2 = 2.0
WINDOW_DAYS = 183
MIN_REF = 5
REF_FROM = 5
MIN_TOP = 10
MIN_PER_DONG = 5
MIN_DONGS = 3
MIN_HALF = 3
SHUFFLES = 20
random.seed(20261219)


def ordinal(d):
    return date(int(d[:4]), int(d[4:6]), int(d[6:8])).toordinal()


def pct(x):
    return f"{x * 100:+.1f}%".replace("+-", "-")


def link(c):
    return f"[{c['nm']}]({SITE}#k={quote(c['key'], safe='')})"


def norm_dong(s):
    s = re.sub(r"\s+", "", str(s or ""))
    s = re.sub(r"동$", "", s)
    return s or None


def spearman(a, b):
    def ranks(x):
        order = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        for pos, i in enumerate(order):
            r[i] = pos
        return r
    ra, rb = ranks(a), ranks(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return num / den if den else None


def dedupe(cxs, met):
    """Drop a complex that duplicates another (same gu, dong, households and FAR)."""
    seen, keep = {}, []
    for c in cxs:
        m = met.get(c["key"], {})
        sig = (c["sgg"], c["umd"], m.get("units"), m.get("far"))
        if m.get("units") and m.get("far") and sig in seen:
            continue
        seen[sig] = c["key"]
        keep.append(c)
    return keep


def collect():
    data = json.loads((ROOT / "web/data/complexes.json").read_text())
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    cxs = [c for c in data["complexes"] if c["sido"][:2] in ("서울", "경기")]
    cxs = dedupe(cxs, met)
    trades, cells = {}, []
    for c in cxs:
        m = met.get(c["key"], {})
        areas = m.get("areas") or {}
        if not areas:
            continue
        if c["code"] not in trades:
            trades[c["code"]] = json.loads((ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
        rows = [r for r in trades[c["code"]].get(str(c["id"]), []) if r[3] and r[2] and r[2] > 0]
        if not rows:
            continue
        top = max(r[2] for r in rows)
        if top < MIN_TOP:
            continue
        occ = m.get("occ") or ""
        year = int(occ[:4]) if occ[:4].isdigit() else c.get("by")
        by_band = defaultdict(list)
        for r in rows:
            if r[4] or r[5] or not (W[0] <= r[0] < W[1]) or not (REF_FROM <= r[2] < top):
                continue
            dong = norm_dong(r[6] if len(r) > 6 else None)
            if not dong:
                continue
            b = min(areas, key=lambda k: abs(areas[k] - r[1]))
            if abs(areas[b] - r[1]) <= BAND_M2:
                by_band[b].append((ordinal(r[0]), r[0], r[3], r[2], dong))
        for b, lst in by_band.items():
            lst.sort()
            ords = [t[0] for t in lst]
            gaps = []
            for i, (o, d, p, fl, dong) in enumerate(lst):
                lo, hi = bisect_left(ords, o - WINDOW_DAYS), bisect_right(ords, o + WINDOW_DAYS)
                vals = [lst[j][2] for j in range(lo, hi) if j != i]
                if len(vals) < MIN_REF:
                    continue
                ref = st.median(vals)
                gaps.append({"date": d, "dong": dong, "gap": p / ref - 1, "floor": fl, "ref": ref})
            per = defaultdict(list)
            for g in gaps:
                per[g["dong"]].append(g)
            ok = {k: v for k, v in per.items() if len(v) >= MIN_PER_DONG}
            if len(ok) < MIN_DONGS:
                continue
            cells.append({"c": c, "key": c["key"], "sido": c["sido"][:2], "units": m.get("units"),
                          "year": year, "area": areas[b], "band": b, "dongs": ok,
                          "ref": st.median(g["ref"] for g in gaps)})
    return cells


def spread(groups):
    meds = [st.median(v) for v in groups]
    return max(meds) - min(meds)


def analyse(cell):
    groups = {k: [g["gap"] for g in v] for k, v in cell["dongs"].items()}
    meds = {k: st.median(v) for k, v in groups.items()}
    best = max(meds, key=meds.get)
    worst = min(meds, key=meds.get)
    obs = meds[best] - meds[worst]
    # shuffle baseline: same group sizes, labels permuted
    pool = [x for v in groups.values() for x in v]
    sizes = [len(v) for v in groups.values()]
    noise = []
    for _ in range(SHUFFLES):
        random.shuffle(pool)
        parts, i = [], 0
        for s in sizes:
            parts.append(pool[i:i + s])
            i += s
        noise.append(spread(parts))
    # persistence across halves
    h1 = {k: [g["gap"] for g in v if g["date"] < SPLIT] for k, v in cell["dongs"].items()}
    h2 = {k: [g["gap"] for g in v if g["date"] >= SPLIT] for k, v in cell["dongs"].items()}
    both = [k for k in groups if len(h1[k]) >= MIN_HALF and len(h2[k]) >= MIN_HALF]
    rho, stay, oos_top, oos_bot, top1, bot1 = None, None, None, None, None, None
    if len(both) >= MIN_DONGS:
        a = [st.median(h1[k]) for k in both]
        b = [st.median(h2[k]) for k in both]
        rho = spearman(a, b)
        top1 = both[a.index(max(a))]
        bot1 = both[a.index(min(a))]
        stay = st.median(h2[top1]) > st.median(b)
        # out of sample: the 2023-24 best / worst building, priced on 2025-26 trades
        oos_top, oos_bot = st.median(h2[top1]), st.median(h2[bot1])
        is_top, is_bot = max(a), min(a)
    fl = {k: st.median(g["floor"] for g in v) for k, v in cell["dongs"].items()}
    return {"obs": obs, "noise": st.median(noise), "best": best, "worst": worst,
            "best_gap": meds[best], "worst_gap": meds[worst], "n_dongs": len(groups),
            "n": sum(sizes), "rho": rho, "stay": stay, "both": len(both),
            "fl_best": fl[best], "fl_worst": fl[worst],
            "won": (meds[best] - meds[worst]) * cell["ref"],
            "n_best": len(groups[best]), "n_worst": len(groups[worst]),
            "oos_top": oos_top, "oos_bot": oos_bot,
            "top1": top1 if rho is not None else None, "bot1": bot1 if rho is not None else None,
            "is_top": is_top if rho is not None else None, "is_bot": is_bot if rho is not None else None}


def summary(title, rows):
    if len(rows) < 20:
        print(f"| {title} | {len(rows)} | - | - | - | - |")
        return
    o = st.median(r["a"]["obs"] for r in rows)
    nz = st.median(r["a"]["noise"] for r in rows)
    rh = [r["a"]["rho"] for r in rows if r["a"]["rho"] is not None]
    sy = [r["a"]["stay"] for r in rows if r["a"]["stay"] is not None]
    ot = [r["a"]["oos_top"] for r in rows if r["a"]["oos_top"] is not None]
    ob = [r["a"]["oos_bot"] for r in rows if r["a"]["oos_bot"] is not None]
    it = [r["a"]["is_top"] for r in rows if r["a"]["is_top"] is not None]
    ib = [r["a"]["is_bot"] for r in rows if r["a"]["is_bot"] is not None]
    print(f"| {title} | {len(rows):,} | {o * 100:.1f}%p | {nz * 100:.1f}%p | "
          f"{st.median(rh):+.2f} ({len(rh)}) | {sum(sy) / len(sy) * 100:.0f}% | "
          f"{pct(st.median(it))} → {pct(st.median(ot))} | {pct(st.median(ib))} → {pct(st.median(ob))} |")


def main():
    cells = collect()
    for c in cells:
        c["a"] = analyse(c)
    ntr = sum(c["a"]["n"] for c in cells)
    print(f"window {W[0]}~{W[1]}; cells {len(cells):,} (complexes {len({c['key'] for c in cells}):,}); "
          f"trades {ntr:,}; Seoul cells {sum(c['sido'] == '서울' for c in cells):,}")

    print("\n| 구분 | 셀 | 동 간 차이(중앙값) | 섞었을 때 | 순위 상관 | 1위 동 유지 | 1위 동 23-24 → 25-26 | 꼴찌 동 23-24 → 25-26 |\n|---|---:|---:|---:|---:|---:|---:|---:|")
    summary("전체", cells)
    for s in ("서울", "경기"):
        summary(s, [c for c in cells if c["sido"] == s])
    for lab, fn in (("300세대 미만", lambda c: (c["units"] or 0) < 300),
                    ("300~999세대", lambda c: 300 <= (c["units"] or 0) < 1000),
                    ("1,000세대+", lambda c: (c["units"] or 0) >= 1000)):
        summary(lab, [c for c in cells if fn(c)])
    for lab, fn in (("~1999년", lambda c: c["year"] and c["year"] < 2000),
                    ("2000~2009년", lambda c: c["year"] and 2000 <= c["year"] < 2010),
                    ("2010년~", lambda c: c["year"] and c["year"] >= 2010)):
        summary(lab, [c for c in cells if fn(c)])
    for lab, fn in (("5억 미만", lambda c: c["ref"] < 50000),
                    ("5억~10억", lambda c: 50000 <= c["ref"] < 100000),
                    ("10억~20억", lambda c: 100000 <= c["ref"] < 200000),
                    ("20억+", lambda c: c["ref"] >= 200000)):
        summary(lab, [c for c in cells if fn(c)])
    for lab, fn in (("동 3~4개", lambda c: c["a"]["n_dongs"] <= 4),
                    ("동 5~9개", lambda c: 5 <= c["a"]["n_dongs"] <= 9),
                    ("동 10개+", lambda c: c["a"]["n_dongs"] >= 10)):
        summary(lab, [c for c in cells if fn(c)])

    obs = [c["a"]["obs"] for c in cells]
    excess = [c["a"]["obs"] - c["a"]["noise"] for c in cells]
    print(f"\nspread quantiles (obs): {[round(x * 100, 1) for x in st.quantiles(obs, n=4)]}")
    print(f"excess over noise median {st.median(excess) * 100:.1f}%p; "
          f"share with obs > 2x noise {sum(c['a']['obs'] > 2 * c['a']['noise'] for c in cells) / len(cells) * 100:.0f}%")
    print(f"spread >= 10%p: {sum(o >= 0.10 for o in obs) / len(obs) * 100:.0f}%")
    print(f"KRW spread median (10k): {st.median(c['a']['won'] for c in cells):,.0f}")
    oo = [c for c in cells if c["a"]["oos_top"] is not None]
    isp = [c["a"]["is_top"] - c["a"]["is_bot"] for c in oo]
    osp = [c["a"]["oos_top"] - c["a"]["oos_bot"] for c in oo]
    print(f"2023-24 best-worst median {st.median(isp) * 100:.1f}%p -> same pair 2025-26 {st.median(osp) * 100:.1f}%p; "
          f"flipped {sum(x < 0 for x in osp) / len(osp) * 100:.0f}%, kept 5%p+ {sum(x >= .05 for x in osp) / len(osp) * 100:.0f}%, "
          f"kept 10%p+ {sum(x >= .10 for x in osp) / len(osp) * 100:.0f}%")
    print(f"buildings {sum(len(c['dongs']) for c in cells):,}; median trades per building "
          f"{st.median(len(v) for c in cells for v in c['dongs'].values())}")
    for lab, sel in (("all", oo), ("Seoul", [c for c in oo if c["sido"] == "서울"]),
                     ("Seoul 84", [c for c in oo if c["sido"] == "서울" and 80 <= c["area"] <= 86]),
                     ("10+ dongs", [c for c in oo if c["a"]["n_dongs"] >= 10])):
        sp = [c["a"]["oos_top"] - c["a"]["oos_bot"] for c in sel]
        won = [(c["a"]["oos_top"] - c["a"]["oos_bot"]) * c["ref"] for c in sel]
        print(f"out-of-sample spread {lab}: n {len(sel)}, median {st.median(sp) * 100:.1f}%p, "
              f"top still above bottom {sum(x > 0 for x in sp) / len(sp) * 100:.0f}%, KRW median {st.median(won):,.0f}, "
              f"ref median {st.median(c['ref'] for c in sel):,.0f}")
    fd = [c["a"]["fl_best"] - c["a"]["fl_worst"] for c in cells]
    print(f"floor diff best-worst median {st.median(fd):+.1f}; best higher in "
          f"{sum(x > 0 for x in fd) / len(fd) * 100:.0f}%, equal {sum(x == 0 for x in fd) / len(fd) * 100:.0f}%")
    # floor-matched check: cells where best and worst median floors within 2
    fm = [c for c in cells if abs(c["a"]["fl_best"] - c["a"]["fl_worst"]) <= 2]
    summary("층 차이 2층 이내", fm)

    # 84 m2 (80-86) in Seoul
    s84 = [c for c in cells if 80 <= c["area"] <= 86 and c["sido"] == "서울"]
    summary("서울 84㎡", s84)
    print("KRW Seoul 84:", f"{st.median(c['a']['won'] for c in s84):,.0f}" if s84 else "-")

    # examples: well sampled, stable, wide
    ex = [c for c in cells if c["a"]["n_best"] >= 8 and c["a"]["n_worst"] >= 8 and c["a"]["rho"] is not None
          and c["a"]["rho"] >= 0.5 and c["a"]["stay"] and c["a"]["obs"] > 2 * c["a"]["noise"]
          and abs(c["a"]["fl_best"] - c["a"]["fl_worst"]) <= 3]
    print(f"\nstable wide examples: {len(ex)}")
    print("| 단지 | 구·동 | 평형 | 동 수 | 거래 | 가장 비싼 동 | 가장 싼 동 | 차이 | 금액 |\n|---|---|---:|---:|---:|---|---|---:|---:|")
    seen = set()
    for c in sorted(ex, key=lambda c: -c["a"]["obs"]):
        if c["key"] in seen:
            continue
        seen.add(c["key"])
        a = c["a"]
        print(f"| {link(c['c'])} | {c['c']['sgg']} {c['c']['umd']} | {c['area']:.0f}㎡ | {a['n_dongs']} | {a['n']} | "
              f"{a['best']}동 {pct(a['best_gap'])} ({a['n_best']}) | {a['worst']}동 {pct(a['worst_gap'])} ({a['n_worst']}) | "
              f"{a['obs'] * 100:.1f}%p | {a['won'] / 10000:.2f}억 | oos {(a['oos_top'] - a['oos_bot']) * 100:.1f} | ref {c['ref'] / 10000:.1f} rho {a['rho']:.2f} units {c['units']} y {c['year']}")
        if len(seen) >= 15:
            break

    # largest Seoul complexes: how flat
    big = sorted([c for c in cells if c["sido"] == "서울" and (c["units"] or 0) >= 3000],
                 key=lambda c: -c["a"]["n"])[:12]
    print("\nbig Seoul cells")
    for c in big:
        a = c["a"]
        print(c["c"]["nm"], c["key"], f"{c['area']:.0f}", a["n_dongs"], a["n"], f"{a['obs'] * 100:.1f} noise {a['noise'] * 100:.1f}",
              f"rho {a['rho']}", a["best"], a["worst"], f"ref {c['ref'] / 10000:.1f}",
              f"oos {((a['oos_top'] or 0) - (a['oos_bot'] or 0)) * 100:.1f}")




def big_table():
    """Large Seoul complexes: 2023-24 best vs worst building, re-priced in 2025-26."""
    cells = collect()
    rows = []
    for c in cells:
        c["a"] = analyse(c)
        if c["sido"] == "서울" and (c["units"] or 0) >= 3000 and c["a"]["both"] >= 10:
            rows.append(c)
    rows.sort(key=lambda c: -c["a"]["n"])
    print("| 단지 | 평형 | 비교 동 | 거래 | 2023~24 1위 동 vs 꼴찌 동 | 2025~26 같은 두 동 |\n|---|---:|---:|---:|---:|---:|")
    seen = set()
    for c in rows:
        if c["key"] in seen:
            continue
        seen.add(c["key"])
        a = c["a"]
        print(f"| {link(c['c'])} | {c['area']:.1f}㎡ | {a['both']} | {a['n']} | "
              f"{a['top1']}동 vs {a['bot1']}동 {(a['is_top'] - a['is_bot']) * 100:.1f}%p | "
              f"{(a['oos_top'] - a['oos_bot']) * 100:+.1f}%p | ref {c['ref'] / 10000:.1f}")
        if len(seen) >= 10:
            break


if __name__ == "__main__":
    main()
    print()
    big_table()
