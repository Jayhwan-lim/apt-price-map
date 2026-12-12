"""Numbers for the "같은 단지 59㎡와 84㎡, 평당가는 어느 쪽이 비쌀까" post.

Within one complex, compares the price per pyeong (3.3 m2 of exclusive
area) of the small type (exclusive 55-66 m2, the "59") with the mid type
(80-90 m2, the "84"), and the mid type with the large type (100-150 m2).
Comparing inside the same complex holds location, age, brand and school
district fixed, so what is left is mostly the size itself.

Price measure: arm's-length trades only (direct and cancelled trades
excluded). For every complex and size class, the median price per pyeong
in a window; a complex counts only if both classes have at least MIN_N
trades in that window. The gap is small/mid - 1 per complex; the post
reports the median gap across complexes and the share of complexes where
the smaller type is dearer per pyeong.

Windows: the last 12 months of contracts in the data (W12), and calendar
years 2012-2025 for the trend. Robustness: floors 1-2 removed, and
complex-level gap weighted by trades.

Seoul and Gyeonggi only. Mixed-use towers (FAR above MIXED_FAR) are left
out; duplicate records (same sgg, dong, households, FAR) are merged.
Prints the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W12 = ("20251211", "20261211")  # data runs to 2026-12-10
PY = 3.3058
CLASSES = {"S": (55, 66), "M": (80, 90), "L": (100, 150)}
MIN_N = 3
MIXED_FAR = 500
YEARS = range(2012, 2026)


def clean(r):
    return not r[4] and not r[5]


def size_class(area):
    for k, (lo, hi) in CLASSES.items():
        if lo <= area < hi:
            return k
    return None


def pct(x):
    return f"{x * 100:+.1f}%".replace("+-", "-")


def eok(v):
    return f"{v / 10000:.2f}억"


def link(r):
    return f"[{r['nm']}]({SITE}#k={quote(r['key'], safe='')})"


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    trades, rows = {}, []
    for c in cxs:
        if c["sido"][:2] not in ("서울", "경기"):
            continue
        m = met.get(c["key"], {})
        if m.get("far") and m["far"] > MIXED_FAR:
            continue
        if c["code"] not in trades:
            trades[c["code"]] = json.loads(
                (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
        # buckets[(window, class)] -> list of (ppy, price, area, floor)
        buckets = defaultdict(list)
        n12 = 0
        for r in trades[c["code"]].get(str(c["id"]), []):
            if not clean(r) or not r[1]:
                continue
            k = size_class(r[1])
            if not k:
                continue
            item = (r[3] / r[1] * PY, r[3], r[1], r[2] or 0)
            if W12[0] <= r[0] < W12[1]:
                buckets[("now", k)].append(item)
                n12 += 1
            y = int(r[0][:4])
            if y in YEARS:
                buckets[(y, k)].append(item)
        occ = m.get("occ") or ""
        year = int(occ[:4]) if occ[:4].isdigit() else c.get("by")
        rows.append({
            "key": c["key"], "nm": c["nm"], "sido": c["sido"][:2], "sgg": c["sgg"],
            "umd": c["umd"], "units": m.get("units") or 0, "far": m.get("far"),
            "year": year, "n12": n12, "b": buckets,
        })
    return dedupe(rows)


def dedupe(rows):
    groups = defaultdict(list)
    for r in rows:
        if not r["units"]:
            groups[("solo", r["key"])].append(r)
            continue
        groups[(r["sgg"], r["umd"], r["units"], round(r["far"] or 0, 1))].append(r)
    return [max(g, key=lambda r: r["n12"]) for g in groups.values()]


def stat(r, win, a, b, lowfloor=True):
    xa = [x for x in r["b"].get((win, a), []) if lowfloor or x[3] >= 3]
    xb = [x for x in r["b"].get((win, b), []) if lowfloor or x[3] >= 3]
    if len(xa) < MIN_N or len(xb) < MIN_N:
        return None
    pa, pb = st.median(x[0] for x in xa), st.median(x[0] for x in xb)
    return {
        "gap": pa / pb - 1, "pa": pa, "pb": pb, "na": len(xa), "nb": len(xb),
        "ta": st.median(x[1] for x in xa), "tb": st.median(x[1] for x in xb),
        "aa": st.median(x[2] for x in xa), "ab": st.median(x[2] for x in xb),
    }


def summary(gs):
    if not gs:
        return None
    gaps = [g["gap"] for g in gs]
    return {
        "n": len(gs), "med": st.median(gaps),
        "dear": sum(1 for x in gaps if x > 0) / len(gaps),
        "wavg": sum(g["gap"] * (g["na"] + g["nb"]) for g in gs) / sum(g["na"] + g["nb"] for g in gs),
        "trades": sum(g["na"] + g["nb"] for g in gs),
        "tratio": st.median(g["tb"] / g["ta"] for g in gs),
        "aratio": st.median(g["ab"] / g["aa"] for g in gs),
    }


def line(label, s):
    if not s:
        return f"| {label} | - | - | - |"
    return f"| {label} | {s['n']:,} | {pct(s['med'])} | {s['dear'] * 100:.0f}% |"


def main():
    rows = load()
    print(f"complexes loaded (deduped): {len(rows):,}")

    for a, b, title in (("S", "M", "59 vs 84"), ("M", "L", "84 vs large")):
        print(f"\n## {title}, last 12 months {W12}")
        print("| 구분 | 단지 | 작은 쪽 평당가 차이(중앙값) | 작은 쪽이 비싼 단지 |")
        print("|---|---:|---:|---:|")
        for sido in ("서울", "경기"):
            gs = [g for r in rows if r["sido"] == sido and (g := stat(r, "now", a, b))]
            s = summary(gs)
            print(line(sido, s))
            print(f"   (trades {s['trades']:,}, trade-weighted {pct(s['wavg'])}, "
                  f"total price ratio big/small {s['tratio']:.3f}, area ratio {s['aratio']:.3f})")
            gs2 = [g for r in rows if r["sido"] == sido and (g := stat(r, "now", a, b, False))]
            s2 = summary(gs2)
            print(f"   floors 3+: n={s2['n']} med {pct(s2['med'])} dear {s2['dear']*100:.0f}%")

    # by price tier of the 84 (Seoul / Gyeonggi), 59 vs 84
    tiers = [(0, 50000, "84㎡ 5억 미만"), (50000, 100000, "5억~10억"),
             (100000, 200000, "10억~20억"), (200000, 10**9, "20억 이상")]
    print("\n## 59 vs 84 by price of the 84 (last 12 months)")
    print("| 84㎡ 가격 | 서울 단지 | 서울 차이 | 경기 단지 | 경기 차이 |")
    print("|---|---:|---:|---:|---:|")
    for lo, hi, lab in tiers:
        cells = []
        for sido in ("서울", "경기"):
            gs = [g for r in rows if r["sido"] == sido and (g := stat(r, "now", "S", "M"))
                  and lo <= g["tb"] < hi]
            s = summary(gs)
            cells += [f"{s['n']:,}", f"{pct(s['med'])} ({s['dear']*100:.0f}%)"] if s else ["-", "-"]
        print(f"| {lab} | " + " | ".join(cells) + " |")

    # by completion year
    ages = [(0, 2000, "2000년 이전"), (2000, 2010, "2000년대"),
            (2010, 2018, "2010~2017년"), (2018, 3000, "2018년 이후")]
    print("\n## 59 vs 84 by completion year (last 12 months)")
    print("| 준공 | 서울 단지 | 서울 차이 | 경기 단지 | 경기 차이 |")
    print("|---|---:|---:|---:|---:|")
    for lo, hi, lab in ages:
        cells = []
        for sido in ("서울", "경기"):
            gs = [g for r in rows if r["sido"] == sido and r["year"] and lo <= r["year"] < hi
                  and (g := stat(r, "now", "S", "M"))]
            s = summary(gs)
            cells += [f"{s['n']:,}", f"{pct(s['med'])} ({s['dear']*100:.0f}%)"] if s else ["-", "-"]
        print(f"| {lab} | " + " | ".join(cells) + " |")

    # Seoul by gu (>= 8 complexes)
    print("\n## Seoul by gu, 59 vs 84 (last 12 months, >=8 complexes)")
    by = defaultdict(list)
    for r in rows:
        if r["sido"] == "서울" and (g := stat(r, "now", "S", "M")):
            by[r["sgg"]].append(g)
    for gu, gs in sorted(by.items(), key=lambda kv: -st.median(g["gap"] for g in kv[1])):
        if len(gs) >= 8:
            s = summary(gs)
            print(f"| {gu} | {s['n']} | {pct(s['med'])} | {s['dear']*100:.0f}% | 84 med {eok(st.median(g['tb'] for g in gs))} |")

    # trend by year, 59 vs 84 and 84 vs large
    print("\n## trend by calendar year")
    print("| 연도 | 서울 59/84 (단지) | 경기 59/84 (단지) | 서울 84/대형 (단지) | 경기 84/대형 (단지) |")
    print("|---|---:|---:|---:|---:|")
    for y in list(YEARS) + ["now"]:
        cells = []
        for a, b in (("S", "M"), ("M", "L")):
            for sido in ("서울", "경기"):
                gs = [g for r in rows if r["sido"] == sido and (g := stat(r, y, a, b))]
                s = summary(gs)
                cells.append(f"{pct(s['med'])} ({s['n']:,})" if s else "-")
        cells = [cells[0], cells[1], cells[2], cells[3]]
        print(f"| {y} | " + " | ".join(cells) + " |")

    # same complexes 2016 vs now (panel), 59 vs 84
    print("\n## panel: complexes with both 2016 and last-12-month gaps")
    for sido in ("서울", "경기"):
        for a, b in (("S", "M"), ("M", "L")):
            ps = [(g16, gn) for r in rows if r["sido"] == sido
                  and (g16 := stat(r, 2016, a, b)) and (gn := stat(r, "now", a, b))]
            if ps:
                print(f"{sido} {a}/{b}: n={len(ps)} 2016 {pct(st.median(p[0]['gap'] for p in ps))}"
                      f" -> now {pct(st.median(p[1]['gap'] for p in ps))}; growth small "
                      f"{st.median(p[1]['pa']/p[0]['pa'] for p in ps):.3f}x vs big "
                      f"{st.median(p[1]['pb']/p[0]['pb'] for p in ps):.3f}x")

    # large complexes examples (Seoul, >= 1000 units, many trades)
    print("\n## examples: Seoul complexes, 1000+ units, most trades in both classes")
    ex = []
    for r in rows:
        if r["sido"] == "서울" and r["units"] >= 1000 and (g := stat(r, "now", "S", "M")):
            ex.append((r, g))
    ex.sort(key=lambda t: -min(t[1]["na"], t[1]["nb"]))
    print("| 단지 | 구 | 준공 | 59㎡ 중앙값 (건) | 84㎡ 중앙값 (건) | 평당가 차이 |")
    print("|---|---|---:|---:|---:|---:|")
    for r, g in ex[:12]:
        print(f"| {link(r)} | {r['sgg']} | {r['year']} | {eok(g['ta'])} ({g['na']}) | "
              f"{eok(g['tb'])} ({g['nb']}) | {pct(g['gap'])} |")
    print("\n## examples: Gyeonggi complexes, 1000+ units")
    ex = [(r, g) for r in rows if r["sido"] == "경기" and r["units"] >= 1000
          and (g := stat(r, "now", "S", "M"))]
    ex.sort(key=lambda t: -min(t[1]["na"], t[1]["nb"]))
    for r, g in ex[:10]:
        print(f"| {link(r)} | {r['sgg']} | {r['year']} | {eok(g['ta'])} ({g['na']}) | "
              f"{eok(g['tb'])} ({g['nb']}) | {pct(g['gap'])} |")


if __name__ == "__main__":
    main()
