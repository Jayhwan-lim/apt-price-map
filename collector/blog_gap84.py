"""Numbers for the "서울 84㎡, 전세에서 매매로 갈아타려면 얼마 더" post.

For every Seoul district it takes 84㎡-class units (exclusive area 83~86㎡)
and compares, per complex:
  - the median arm's-length sale over the window (no direct deals, no
    cancellations), at least MIN_SALE trades,
  - the median jeonse deposit for the same unit type from map-metrics
    (`rent`, last 12 data months, at least MIN_RENT contracts; estimated
    rents and 24-month fallbacks are left out),
and the gap = sale median - jeonse median, i.e. the extra money a tenant
living in that unit needs to buy it (before loans, taxes and fees).
Filters follow blog_gangnam_jeonse.py: one 84 type per complex, no
land-lease complexes, skip a complex whose 84 jeonse is below a smaller
type's (public rentals mixed in), drop duplicate complexes.
Prints district medians, the gap distribution, the same-price-band
comparison (complexes with similar sale prices, different gaps) and the
markdown tables the post uses.
"""

import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
SINCE = "20251201"  # same 12 data months as map-metrics rent (2025-12 ~ 2026-11)
UNTIL = "20261201"
MIN_SALE = 5
MIN_RENT = 10
GU_MIN = 5  # complexes needed to report a district median


def is84(r):
    return 83 <= r[1] < 86 and not r[4] and not r[5]


def dedupe(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["gu"], r["umd"], r["units"], round(r["far"] or 0, 1))].append(r)
    out = []
    for g in groups.values():
        if len(g) > 1:
            print("duplicate group:", [x["name"] for x in g], file=sys.stderr)
        out.append(max(g, key=lambda r: r["n_sale"]))
    return out


def built_of(c, m):
    occ = m.get("occ") or ""
    return int(occ[:4]) if occ[:4].isdigit() else c.get("by")


def collect():
    data = [c for c in json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
            if c["sido"] == "서울특별시"]
    metrics = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    by_code = defaultdict(list)
    for c in data:
        by_code[c["code"]].append(c)
    rows, gu_sales = [], defaultdict(list)
    for code, cs in by_code.items():
        trades = json.loads((ROOT / f"web/data/trades/{code}.json").read_text())["complexes"]
        for c in cs:
            m = metrics.get(c["key"], {})
            sales = [r for r in trades.get(str(c["id"]), []) if is84(r) and SINCE <= r[0] < UNTIL]
            gu_sales[c["sgg"]] += [r[3] for r in sales]
            if len(sales) < MIN_SALE or "토지임대부" in c["nm"]:
                continue
            areas = m.get("areas") or {}
            units = [u for u, a in areas.items() if 83 <= a < 86]
            if len(units) != 1:
                continue
            u = units[0]
            rent = (m.get("rent") or {}).get(u)
            if (not rent or u in (m.get("rentEst") or []) or u in (m.get("rentLong") or [])
                    or rent[1] < MIN_RENT):
                continue
            smaller = [v[0] for b, v in (m.get("rent") or {}).items()
                       if areas.get(b, 99) < 80 and b not in (m.get("rentEst") or [])]
            if smaller and rent[0] < max(smaller):
                print(f"skip {c['nm']}: 84 jeonse {rent[0]} < smaller {max(smaller)}", file=sys.stderr)
                continue
            sale = st.median(r[3] for r in sales)
            rows.append({
                "gu": c["sgg"], "name": c["nm"], "key": c["key"], "umd": c["umd"],
                "n_sale": len(sales), "sale": sale, "jeonse": rent[0], "n_rent": rent[1],
                "gap": sale - rent[0], "ratio": rent[0] / sale, "built": built_of(c, m),
                "units": m.get("units"), "far": m.get("far"), "sub": m.get("sub"),
            })
    return dedupe(rows), gu_sales


LTV = 0.40  # non-owners in regulated areas after the 2025-10-15 measures
def loan_cap(sale):
    """Mortgage cap by price in Seoul (2025-10-15 measures): 6억 up to 15억,
    4억 up to 25억, 2억 above, and never more than LTV x price."""
    cap = 60000 if sale <= 150000 else 40000 if sale <= 250000 else 20000
    return min(cap, LTV * sale)


def acq_tax(sale):
    """Acquisition tax + local education tax for one home under 85㎡
    (no rural special tax): 1.1% to 6억, sliding to 3.3% at 9억."""
    e = sale / 10000
    rate = 1.0 if e <= 6 else 3.0 if e > 9 else e * 2 / 3 - 3
    return sale * rate * 1.1 / 100


def cash_need(r):
    """Money beyond the returned jeonse deposit: sale + tax - jeonse - loan."""
    return r["sale"] + acq_tax(r["sale"]) - r["jeonse"] - loan_cap(r["sale"])


def eok(v):
    return f"{v / 10000:.2f}억"


def main():
    rows, gu_sales = collect()
    link = lambda r: f"[{r['name']}]({SITE}#k={quote(r['key'], safe='')})"
    print(f"complexes {len(rows)}, sale trades {sum(r['n_sale'] for r in rows)}, "
          f"rent contracts {sum(r['n_rent'] for r in rows)}")
    print(f"Seoul: sale {eok(st.median(r['sale'] for r in rows))} jeonse {eok(st.median(r['jeonse'] for r in rows))} "
          f"gap {eok(st.median(r['gap'] for r in rows))} ratio {st.median(r['ratio'] for r in rows) * 100:.1f}%")

    # District table, sorted by median gap
    gus = defaultdict(list)
    for r in rows:
        gus[r["gu"]].append(r)
    print("\n| 구 | 단지 | 매매 중앙값 | 전세 중앙값 | 차액 중앙값 | 전세가율 | 대출 뒤 현금 |\n|---|---:|---:|---:|---:|---:|---:|")
    table = []
    for gu, g in gus.items():
        if len(g) < GU_MIN:
            print(f"(skip {gu}: {len(g)} complexes)", file=sys.stderr)
            continue
        table.append((st.median(r["gap"] for r in g), gu, g))
    for gap, gu, g in sorted(table):
        print(f"| {gu} | {len(g)} | {eok(st.median(r['sale'] for r in g))} | {eok(st.median(r['jeonse'] for r in g))} "
              f"| **{eok(gap)}** | {st.median(r['ratio'] for r in g) * 100:.0f}% | ≈{eok(st.median(cash_need(r) for r in g))} |")

    # Gap distribution
    print("\ngap distribution:")
    edges = [0, 30000, 50000, 70000, 100000, 150000, 10 ** 9]
    for lo, hi in zip(edges, edges[1:]):
        b = [r for r in rows if lo <= r["gap"] < hi]
        print(f"  {lo / 10000:.0f}~{hi / 10000:.0f}억: {len(b)} ({len(b) / len(rows) * 100:.1f}%)")

    # Same sale band, different gaps
    print("\nby sale band (gap median, min, max, ratio median):")
    sb = [0, 80000, 100000, 120000, 150000, 200000, 300000, 10 ** 9]
    for lo, hi in zip(sb, sb[1:]):
        b = [r for r in rows if lo <= r["sale"] < hi]
        if b:
            print(f"    cash need med ≈{eok(st.median(cash_need(r) for r in b))}")
            print(f"  sale {lo / 10000:.0f}~{hi / 10000:.0f}억: {len(b)} complexes, gap med {eok(st.median(r['gap'] for r in b))} "
                  f"[{eok(min(r['gap'] for r in b))} ~ {eok(max(r['gap'] for r in b))}], ratio {st.median(r['ratio'] for r in b) * 100:.1f}%")

    # The 15억 loan cliff: just under vs just over
    for lo, hi in ((140000, 150000), (150000, 160000)):
        b = [r for r in rows if lo <= r["sale"] < hi]
        print(f"cliff {lo / 10000:.0f}~{hi / 10000:.0f}억: {len(b)} complexes, sale {eok(st.median(r['sale'] for r in b))} "
              f"gap {eok(st.median(r['gap'] for r in b))} cash ≈{eok(st.median(cash_need(r) for r in b))}")

    # Focus band: 10~12억 sale, smallest and largest gaps
    band = sorted([r for r in rows if 100000 <= r["sale"] < 120000], key=lambda r: r["gap"])
    head = ("| 단지 | 구·동 | 준공 | 매매 중앙값 (건) | 전세 중앙값 (건) | 차액 | 전세가율 |"
            "\n|---|---|---:|---:|---:|---:|---:|")
    for title, sel in (("10~12억 smallest gap", band[:8]), ("10~12억 largest gap", band[-8:])):
        print(f"\n{title}\n{head}")
        for r in sel:
            print(f"| {link(r)} | {r['gu']} {r['umd']} | {r['built']} | {eok(r['sale'])} ({r['n_sale']}) "
                  f"| {eok(r['jeonse'])} ({r['n_rent']}) | **{eok(r['gap'])}** | {r['ratio'] * 100:.0f}% |")
    # Age split inside the band
    for name, cond in (("2010+", lambda r: (r["built"] or 0) >= 2010), ("pre-2000", lambda r: (r["built"] or 9999) < 2000)):
        u = [r for r in band if cond(r)]
        if u:
            print(f"10~12억 {name}: {len(u)} gap {eok(st.median(r['gap'] for r in u))} ratio {st.median(r['ratio'] for r in u) * 100:.1f}%")
    for name, cond in (("2010+", lambda r: (r["built"] or 0) >= 2010), ("2000s", lambda r: 2000 <= (r["built"] or 0) < 2010),
                       ("pre-2000", lambda r: (r["built"] or 9999) < 2000)):
        u = [r for r in rows if cond(r)]
        print(f"all {name}: {len(u)} gap {eok(st.median(r['gap'] for r in u))} ratio {st.median(r['ratio'] for r in u) * 100:.1f}% sale {eok(st.median(r['sale'] for r in u))}")
    # Smallest gaps overall
    print(f"\nsmallest gaps overall\n{head}")
    for r in sorted(rows, key=lambda r: r["gap"])[:10]:
        print(f"| {link(r)} | {r['gu']} {r['umd']} | {r['built']} | {eok(r['sale'])} ({r['n_sale']}) "
              f"| {eok(r['jeonse'])} ({r['n_rent']}) | **{eok(r['gap'])}** | {r['ratio'] * 100:.0f}% |")
    json.dump(rows, open(ROOT / "collector/.blog_gap84.json", "w"), ensure_ascii=False) if "--dump" in sys.argv else None


if __name__ == "__main__":
    sys.exit(main())
