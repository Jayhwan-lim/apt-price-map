"""Numbers for the "Samsung loans and house-price risk" report.

Event timeline: 2026-05-27 wage deal (5억 in-house loan agreed),
2026-09-01 in-house loan live, 2026-10-01 credit-union purchase loan raised
to 3억. The in-house loan only funds homes of 85㎡ or less (Seoul metro) and
25억 or less, so units above 85㎡ in the same complex are a control group.

Method: for each complex, median price per ㎡ of its <=85㎡ trades and of its
>85㎡ trades in each period; change = ratio of medians between periods
(complexes need MIN_N trades in both periods for that segment). Report the
median change across complexes per region, and the gap between segments
inside complexes that have both. Trade counts are compared with the same
months a year earlier (contracts; November is still being reported).
Direct deals and cancelled trades are excluded.
"""
import json
import statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIN_N = 2
MIXED_FAR = 500
SMALL = 85.0
P = {
    "P0": ("20260301", "20260526"),   # before the wage deal
    "P1": ("20260527", "20260831"),   # agreed, not yet live
    "P2": ("20260901", "20261031"),   # live, fully reported months
}
NOV = ("20261101", "20261130")

DONGTAN = {"반송동", "석우동", "능동", "영천동", "청계동", "오산동", "목동", "산척동",
           "장지동", "송동", "방교동", "신동", "여울동", "중동", "금곡동"}
GANGNAM3 = {"강남구", "서초구", "송파구"}


def region(c):
    if c["sido"].startswith("서울"):
        return "서울 강남3구" if c["sgg"] in GANGNAM3 else "서울 그 외"
    code = c["code"]
    if code == "41590" and c["umd"] in DONGTAN:
        return "반도체 벨트"
    if code in ("41463", "41465", "41117", "41111", "41115", "41135"):
        return "반도체 벨트"   # 기흥 수지 영통 장안 팔달 분당
    if code in ("41210", "41290", "41430", "41450", "41173", "41131", "41133"):
        return "경기 토허 그 외"  # 광명 과천 의왕 하남 안양동안 성남수정 중원
    return None


def med(v):
    return st.median(v) if v else None


def main():
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    by_code = defaultdict(list)
    for c in cxs:
        r = region(c)
        far = (met.get(c["key"]) or {}).get("far")
        if r and not (far and far > MIXED_FAR):
            by_code[c["code"]].append((c, r))

    # per complex: {segment: {period: [ppm]}}, plus monthly counts
    data = []
    monthly = defaultdict(lambda: defaultdict(int))
    seen = set()
    for code, items in by_code.items():
        t = json.loads((ROOT / f"web/data/trades/{code}.json").read_text())["complexes"]
        for c, r in items:
            seg = {"S": defaultdict(list), "L": defaultdict(list)}
            prices_small = []
            for row in t.get(str(c["id"]), []):
                d, area, floor, amt, direct, cancel = row[:6]
                if direct or cancel or not area:
                    continue
                k = (c["sgg"], c["umd"], d, area, floor, amt)
                if k in seen:
                    continue
                seen.add(k)
                s = "S" if area <= SMALL else "L"
                if "20250101" <= d <= "20261130":
                    monthly[(r, s)][d[:6]] += 1
                for p, (a, b) in P.items():
                    if a <= d <= b:
                        seg[s][p].append(amt / area)
                        if s == "S":
                            prices_small.append(amt)
                if NOV[0] <= d <= NOV[1]:
                    seg[s]["NOV"].append(amt / area)
            # in-house loan cap: 25억 (use the complex's small-unit median)
            if prices_small and st.median(prices_small) > 250000:
                seg["S"] = defaultdict(list)
            data.append((c, r, seg))

    regions = ["서울 강남3구", "서울 그 외", "반도체 벨트", "경기 토허 그 외"]
    print("## same-complex change in median price per m2 (median across complexes)")
    print("| 지역 | 구간 | 85㎡ 이하 (단지) | 85㎡ 초과 (단지) | 둘 다 있는 단지: 차이 중앙값 (단지) |")
    print("|---|---|---:|---:|---:|")
    for a, b, lab in (("P0", "P1", "합의 전→합의 후"), ("P1", "P2", "합의 후→시행 후")):
        for r in regions:
            ch = {"S": [], "L": []}
            gap = []
            for c, rr, seg in data:
                if rr != r:
                    continue
                cc = {}
                for s in "SL":
                    if len(seg[s][a]) >= MIN_N and len(seg[s][b]) >= MIN_N:
                        cc[s] = med(seg[s][b]) / med(seg[s][a]) - 1
                        ch[s].append(cc[s])
                if "S" in cc and "L" in cc:
                    gap.append(cc["S"] - cc["L"])
            fs = lambda v: f"{med(v) * 100:+.1f}% ({len(v)})" if v else "-"
            print(f"| {r} | {lab} | {fs(ch['S'])} | {fs(ch['L'])} | "
                  f"{(f'{med(gap) * 100:+.1f}%p ({len(gap)})' if gap else '-')} |")

    print("\n## trades <=85m2 by month, 2026 vs 2025 (contracts)")
    for r in regions:
        m = monthly[(r, "S")]
        line = []
        for mm in ("03", "04", "05", "06", "07", "08", "09", "10", "11"):
            a, b = m.get("2025" + mm, 0), m.get("2026" + mm, 0)
            line.append(f"{mm}:{b}({(b / a - 1) * 100:+.0f}%)" if a else f"{mm}:{b}")
        print(r, " ".join(line))
    for r in regions:
        m = monthly[(r, "L")]
        print(r, ">85", " ".join(f"{mm}:{m.get('2026' + mm, 0)}" for mm in ("06", "07", "08", "09", "10", "11")))

    print("\n## <=85m2 share of trades, Jul-Aug vs Sep-Oct 2026")
    for r in regions:
        s, l = monthly[(r, "S")], monthly[(r, "L")]
        for lab, ms in (("Jul-Aug", ("07", "08")), ("Sep-Oct", ("09", "10"))):
            a = sum(s.get("2026" + x, 0) for x in ms)
            b = sum(l.get("2026" + x, 0) for x in ms)
            print(r, lab, a, b, f"{a / (a + b) * 100:.1f}%")


if __name__ == "__main__":
    main()
