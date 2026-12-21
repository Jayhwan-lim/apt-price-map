"""Numbers for the "대지지분 많은 아파트는 더 비쌀까" post.

Question: inside the same neighbourhood, do complexes that give each
household more land (대지지분) sell for more per pyeong, and does that
depend on age (rebuild prospects)?

Land ratio: land share (m2) per m2 of exclusive area, from the map's land
field for unit types of 50-100 m2 (median over those types). Only register
values are used: complexes flagged landEst (land derived from FAR) are left
out, so every ratio here comes from the building register / K-apt.

Price measure (as in blog_station.py): median arm's-length price (direct
and cancelled trades excluded) per pyeong (3.3 m2) of exclusive area over
the last 12 months (W12), units of 50-100 m2 only, at least MIN_N trades.

Matching: each complex is compared with peers in the same legal dong
(sgg + umd), completed within AGE_TOL years and in the same household tier
(<300, 300-999, 1000+). Relative price = own price / median of peers - 1.
Pairs: for every complex with a peer whose land ratio is at least
RICH x its own, the gap of the land-rich peer(s) over it.
Land and FAR must be consistent (see usable), which drops register
mismatches. Age groups by completion year: <= OLD_TO (30 years or older in 2026),
OLD_TO+1 .. 2010, 2011 or later. Mixed-use towers (FAR above MIXED_FAR) and
duplicate records are left out.

Also: a fixed-effects regression (Seoul and Gyeonggi separately) of log
price on log land ratio with dong, 5-year completion band and tier
dummies, per age group; the jeonse gap for the same pairs (the map's
12-month jeonse median, MIN_RENT+ contracts); and the most land-rich old
complexes in Seoul (300+ households).
Prints the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W12 = ("20251221", "20261221")
PY = 3.3058
AREA = (50, 100)
MIN_N = 5
MIN_RENT = 3  # jeonse contracts behind the map's rent median
AGE_TOL = 5
MIXED_FAR = 500
RICH = 1.3  # land-rich peer: ratio at least 30% higher
OLD_TO = 1996
AGES = (("1996년 이전(30년+)", 0, OLD_TO), ("1997~2010년", OLD_TO + 1, 2010),
        ("2011년 이후", 2011, 2100))
CONSIST = (1.0, 1.8)  # land ratio x FAR / 100
BANDS = ((0, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 9))


def clean(r):
    return not r[4] and not r[5]


def pct(x):
    return f"{x * 100:+.1f}%".replace("+-", "-")


def link(r):
    return f"[{r['nm']}]({SITE}#k={quote(r['key'], safe='')})"


def tier(units):
    return 0 if units < 300 else 1 if units < 1000 else 2


def age_group(year):
    for i, (_, lo, hi) in enumerate(AGES):
        if lo <= year <= hi:
            return i
    return None


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    trades, rows = {}, []
    for c in cxs:
        if c["sido"][:2] not in ("서울", "경기"):
            continue
        m = met.get(c["key"], {})
        units, areas, land = m.get("units"), m.get("areas") or {}, m.get("land") or {}
        if not units or not land or m.get("landEst"):
            continue
        ratios = [land[b][0] / areas[b] for b in land
                  if b in areas and AREA[0] <= areas[b] <= AREA[1] and areas[b]]
        if not ratios:
            continue
        if c["code"] not in trades:
            trades[c["code"]] = json.loads(
                (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
        now, n_all = [], 0
        for r in trades[c["code"]].get(str(c["id"]), []):
            if not clean(r) or not r[1] or not W12[0] <= r[0] < W12[1]:
                continue
            n_all += 1
            if AREA[0] <= r[1] <= AREA[1]:
                now.append(r[3] / r[1] * PY)
        rent = [dep / areas[b] * PY for b, (dep, n) in (m.get("rent") or {}).items()
                if b in areas and AREA[0] <= areas[b] <= AREA[1] and n >= MIN_RENT and dep]
        occ = m.get("occ") or ""
        year = int(occ[:4]) if occ[:4].isdigit() else c.get("by")
        land84 = None
        b84 = min(areas, key=lambda b: abs(areas[b] - 84.5))
        if abs(areas[b84] - 84.5) <= 2 and b84 in land:
            land84 = land[b84][1]
        rows.append({
            "key": c["key"], "nm": c["nm"], "sido": c["sido"][:2], "sgg": c["sgg"],
            "umd": c["umd"], "units": units, "year": year, "far": m.get("far"),
            "farEst": bool(m.get("farEst")), "ratio": st.median(ratios),
            "land84": land84, "n": len(now), "n_all": n_all,
            "ppy": st.median(now) if len(now) >= MIN_N else None,
            "jeonse": st.median(rent) if rent else None,
        })
    return dedupe(rows)


def dedupe(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["sgg"], r["umd"], r["units"], round(r["far"] or 0, 1))].append(r)
    return [max(g, key=lambda r: r["n_all"]) for g in groups.values()]


def usable(r):
    """Register land and FAR must agree: land per exclusive m2 x FAR is the
    supply-to-exclusive ratio, normally 1.15-1.45. Outside CONSIST the two
    register values describe different lots, so the complex is left out."""
    if not (r["ppy"] and r["year"] and r["far"]) or r["farEst"] or r["far"] > MIXED_FAR:
        return False
    return CONSIST[0] <= r["ratio"] * r["far"] / 100 <= CONSIST[1]


def peers_of(rows, sido):
    dong = defaultdict(list)
    for r in rows:
        if r["sido"] == sido and usable(r):
            dong[(r["sgg"], r["umd"])].append(r)
    out = []
    for g in dong.values():
        for r in g:
            ps = [p for p in g if p is not r and abs(p["year"] - r["year"]) <= AGE_TOL
                  and tier(p["units"]) == tier(r["units"])]
            if ps:
                out.append((r, ps))
    return out


def rel_table(rows, sido):
    """Median relative price by land-ratio band and age group."""
    cells = defaultdict(list)
    for r, ps in peers_of(rows, sido):
        if len(ps) < 2:
            continue
        rel = r["ppy"] / st.median(p["ppy"] for p in ps) - 1
        lr = r["ratio"] / st.median(p["ratio"] for p in ps)
        a = age_group(r["year"])
        for i, (lo, hi) in enumerate(BANDS):
            if lo <= r["ratio"] < hi:
                cells[(a, i)].append(rel)
        cells[(a, "rich" if lr >= RICH else "poor" if lr <= 1 / RICH else "mid")].append(rel)
    return cells


def pair_gaps(rows, sido, field="ppy"):
    """Gap of land-rich peers over each complex, per age group."""
    out = defaultdict(list)
    for r, ps in peers_of(rows, sido):
        rich = [p[field] for p in ps if p["ratio"] >= r["ratio"] * RICH and p[field]]
        if rich and r[field]:
            out[age_group(r["year"])].append(st.median(rich) / r[field] - 1)
    return out


def regression(rows, sido, age):
    rs = [r for r in rows if r["sido"] == sido and usable(r) and age_group(r["year"]) == age]
    dongs = sorted({(r["sgg"], r["umd"]) for r in rs})
    bands = sorted({r["year"] // 5 for r in rs})
    di = {d: i for i, d in enumerate(dongs)}
    bi = {b: i for i, b in enumerate(bands)}
    k = len(dongs) + len(bands) - 1 + 2 + 1
    x = np.zeros((len(rs), k))
    y = np.log([r["ppy"] for r in rs])
    for i, r in enumerate(rs):
        x[i, di[(r["sgg"], r["umd"])]] = 1
        j = bi[r["year"] // 5]
        if j:
            x[i, len(dongs) + j - 1] = 1
        t = tier(r["units"])
        if t:
            x[i, len(dongs) + len(bands) - 1 + t - 1] = 1
        x[i, -1] = np.log(r["ratio"])
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    # elasticity -> premium for +30% land
    return len(rs), len(dongs), beta[-1], RICH ** beta[-1] - 1


def summary(vals):
    if len(vals) < 10:
        return f"{len(vals)} | - | -"
    q = st.quantiles(vals, n=4)
    return f"{len(vals)} | {pct(st.median(vals))} | {pct(q[0])} ~ {pct(q[2])}"


def main():
    rows = load()
    for sido in ("서울", "경기"):
        us = [r for r in rows if r["sido"] == sido and usable(r)]
        print(f"\n## {sido}: usable complexes {len(us)}, trades {sum(r['n'] for r in us):,}")
        for i, (lab, lo, hi) in enumerate(AGES):
            g = [r for r in us if age_group(r["year"]) == i]
            l84 = [r["land84"] for r in g if r["land84"]]
            print(f"{lab}: {len(g)} complexes, ratio median {st.median(r['ratio'] for r in g):.2f}, "
                  f"84 land median {st.median(l84):.1f}py (n={len(l84)}), "
                  f"ppy median {st.median(r['ppy'] for r in g):,.0f}")
        cells = rel_table(rows, sido)
        print("\n| 지분 비율 | " + " | ".join(a[0] for a in AGES) + " |")
        for i, (lo, hi) in enumerate(BANDS):
            print(f"| {lo}~{hi} | " + " | ".join(summary(cells[(a, i)]) for a in range(3)) + " |")
        for lab in ("rich", "mid", "poor"):
            print(f"| peer-relative {lab} | " + " | ".join(summary(cells[(a, lab)]) for a in range(3)) + " |")
        pg = pair_gaps(rows, sido)
        print("\npairs (land-rich peer over complex): " + " / ".join(
            f"{AGES[a][0]} {summary(pg[a])}" for a in range(3)))
        pj = pair_gaps(rows, sido, "jeonse")
        print("pairs jeonse: " + " / ".join(f"{AGES[a][0]} {summary(pj[a])}" for a in range(3)))
        for a in range(3):
            n, nd, b, p30 = regression(rows, sido, a)
            print(f"regression {AGES[a][0]}: n={n} dongs={nd} elasticity={b:.3f} +30% land -> {pct(p30)}")

    # Seoul old complexes, 300+ households, most land per 84
    old = [r for r in rows if r["sido"] == "서울" and usable(r) and r["year"] <= OLD_TO
           and r["units"] >= 300 and r["land84"]]
    print("\n## Seoul old 300+ with 84 type, top land share")
    for r in sorted(old, key=lambda r: -r["land84"])[:15]:
        print(f"| {link(r)} | {r['sgg']} {r['umd']} | {r['year']} | {r['units']:,} | "
              f"{r['far'] or 0:.0f}%{'≈' if r['farEst'] else ''} | {r['land84']:.1f}평 | "
              f"{r['ppy'] / 10000:.2f}억 | {r['n']} |")


if __name__ == "__main__":
    main()
