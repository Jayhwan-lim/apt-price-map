"""Numbers for the "Samsung in-house loan in permit zones" post.

Recent-year 84㎡-class (80~85㎡ exclusive, the in-house loan's 85㎡ cap)
trade medians in Seoul and the permit-zone towns around Samsung's Gyeonggi
sites, then the most a buyer can borrow under the current rules:

- ordinary buyer: bank mortgage = min(40% LTV, cap by price), cap 6억 up to
  15억, 4억 up to 25억, 2억 above.
- Samsung employee: in-house 5억 with a first-priority lien of 110% of the
  loan (5.5억) + a second-lien bank mortgage = min(40% LTV - lien, cap).
- Samsung Electronics MG credit union "보증보험구입대출": 3억 (2억 above
  25억), guaranteed by insurance with no lien on the home, so it sits outside
  the LTV and price caps (it still counts in DSR).
- unsecured loans: kept at 1억 or less in total, since more than 1억 bars a
  purchase in a regulated area for a year (and is capped at annual income).

DSR is assumed not to bind; it only lowers the bank part, never the
in-house part. Prices in 10k KRW in the data, 억 in the output.
"""
import json
import statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
W12 = ("20251204", "20261203")
AREA = (80.0, 85.0)
MIN_N = 3
MIXED_FAR = 500

DONGTAN = {"반송동", "석우동", "능동", "영천동", "청계동", "오산동", "목동", "산척동",
           "장지동", "송동", "방교동", "신동", "여울동", "중동", "금곡동"}


def group(c):
    if c["sido"].startswith("서울"):
        return "서울"
    if c["code"] == "41590" and c["umd"] in DONGTAN:
        return "화성 동탄"
    return {"41463": "용인 기흥구", "41465": "용인 수지구", "41117": "수원 영통구",
            "41135": "성남 분당구"}.get(c["code"])


def cap(price):
    return 6.0 if price <= 15 else (4.0 if price <= 25 else 2.0)


def ordinary(price):
    return min(0.4 * price, cap(price))


def samsung(price, inhouse=5.0, lien=1.1):
    if price > 25:
        return None
    bank = max(0.0, min(0.4 * price - inhouse * lien, cap(price)))
    return inhouse, bank


def main():
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    by_code = defaultdict(list)
    for c in cxs:
        g = group(c)
        far = (met.get(c["key"]) or {}).get("far")
        if g and not (far and far > MIXED_FAR):
            by_code[c["code"]].append((c, g))
    meds, trades = defaultdict(list), defaultdict(list)
    seen = set()
    for code, items in by_code.items():
        t = json.loads((ROOT / f"web/data/trades/{code}.json").read_text())["complexes"]
        for c, g in items:
            rows = [r for r in t.get(str(c["id"]), [])
                    if W12[0] <= r[0] <= W12[1] and not r[4] and not r[5]
                    and AREA[0] <= r[1] <= AREA[1]]
            # drop exact duplicates filed under two names
            rows = [r for r in rows if (c["sgg"], c["umd"], r[0], r[1], r[2], r[3]) not in seen]
            seen.update((c["sgg"], c["umd"], r[0], r[1], r[2], r[3]) for r in rows)
            trades[g] += [r[3] / 1e4 for r in rows]
            if len(rows) >= MIN_N:
                meds[g].append((st.median(r[3] for r in rows) / 1e4, c["nm"], len(rows)))

    print(f"window {W12[0]}~{W12[1]}, {AREA[0]}~{AREA[1]} m2, complexes with {MIN_N}+ trades\n")
    print("| 지역 | 단지 | 거래 | 단지별 중앙값의 중앙값 | 거래 중앙값 |")
    print("|---|---:|---:|---:|---:|")
    for g in ("서울", "성남 분당구", "용인 수지구", "수원 영통구", "용인 기흥구", "화성 동탄"):
        m = [x[0] for x in meds[g]]
        print(f"| {g} | {len(m)} | {len(trades[g]):,} | {st.median(m):.2f}억 | {st.median(trades[g]):.2f}억 |")

    print("\n## Seoul 84 by price band (complex medians / trades)")
    bands = [(0, 10), (10, 12.5), (12.5, 15), (15, 20), (20, 25), (25, 999)]
    m = [x[0] for x in meds["서울"]]
    tr = trades["서울"]
    for lo, hi in bands:
        nc = sum(lo < p <= hi for p in m)
        nt = sum(lo < p <= hi for p in tr)
        print(f"{lo}~{hi}: complexes {nc} ({nc / len(m) * 100:.0f}%), trades {nt} ({nt / len(tr) * 100:.0f}%)")

    print("\n## funding by price (억): ordinary bank / samsung in-house + bank / gain")
    for p in (6, 8, 10, 12, 12.5, 13, 14, 15, 16, 18, 20, 22, 24, 25):
        o = ordinary(p)
        s = samsung(p)
        ih, bk = s
        print(f"{p:>5}: ordinary {o:.2f} | samsung {ih:.1f}+{bk:.2f}={ih + bk:.2f} | diff {ih + bk - o:+.2f}"
              f" | lien120 {sum(samsung(p, lien=1.2)):.2f}")

    print("\n## cash left to pay at each complex median (share of complexes)")
    print("| 지역 | 8억 only covers | 8억+bank+1억 credit, cash<=3억 | ordinary (bank+1억), cash<=3억 |")
    for g in ("서울", "용인 기흥구", "화성 동탄", "수원 영통구", "용인 수지구", "성남 분당구"):
        m = [x[0] for x in meds[g]]
        base = [p for p in m if p <= 25 and p <= 8.0]
        full = [p for p in m if p <= 25 and p - (8.0 + samsung(p)[1] + 1.0) <= 3]
        ordn = [p for p in m if p - (ordinary(p) + 1.0) <= 3]
        print(f"| {g} | {len(base) / len(m):.0%} | {len(full) / len(m):.0%} | {len(ordn) / len(m):.0%} |")

    print("\n## interest per year at 5억: in-house 1.5% vs bank 4.0~4.5%, tax on the 3.1%p benefit")
    gap = 5e8 * 0.031
    for rate in (0.264, 0.385, 0.418, 0.462):
        print(f"marginal {rate:.1%}: tax {gap * rate / 1e4:,.0f}만 -> effective {1.5 + 3.1 * rate:.2f}%")


if __name__ == "__main__":
    main()
