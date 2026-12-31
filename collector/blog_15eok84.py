"""Numbers for the "15억 경계 84㎡, 강동·동작·영등포" post.

Since the 2025-10-15 measures, a home in the Seoul metro regulated area
priced at or below 15억 can carry a mortgage of up to 6억, and one above
15억 (up to 25억) only 4억. This script asks two things of arm's-length
trades (no direct deals, no cancellations):

  1. Seoul-wide: did trades start to bunch just under 15억 after the rule?
     Counts of all-size trades at 14.80~14.99억, exactly 15억 and
     15.01~15.20억 in the year after 2025-10-16, the year before, and the
     year before that, with two neighbouring bands as a volume check.
  2. For three districts whose 84㎡ (exclusive 83~86㎡) median sits near
     15억 (강동, 동작, 영등포): district medians for 2026 and 2021, the share
     of 2026 84㎡ trades at or below 15억, and the complexes whose 2026 84㎡
     median is 14~16억 with at least MIN_N trades (age, households,
     station, land price per pyeong, jeonse ratio, share above 15억).
Prints JSON plus the markdown tables the post uses.
"""

import glob
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
AREAS = {"11740": "강동", "11590": "동작", "11560": "영등포"}
Y = "2026"
BAND = (140000, 160000)  # complex 84㎡ median within 14~16억
PIVOT = 150000  # 15억: the 6억/4억 mortgage cap line
MIN_N = 7
NEAR = {"5분이내", "5~10분이내"}
MIN_FAR_EST = 100
# Windows of equal length for the bunching check (contract dates, inclusive).
WINDOWS = {
    "before (2024-10-16~2025-10-15)": ("20241016", "20251015"),
    "after (2025-10-16~2026-10-15)": ("20251016", "20261015"),
    "control (2023-10-16~2024-10-15)": ("20231016", "20241015"),
}


def clean(r):
    return not r[4] and not r[5]


def is84(r):
    return 83 <= r[1] < 86 and clean(r)


def acquisition_tax(price):
    """1-home acquisition tax plus local education tax, units <= 85 m2."""
    rate = 1.0 if price <= 60000 else 3.0 if price > 90000 else price / 10000 * 2 / 3 - 3
    return price * rate * 1.1 / 100


def cash_needed(price):
    loan = 60000 if price <= PIVOT else 40000 if price <= 250000 else 20000
    loan = min(loan, price * 0.4)  # LTV 40% in regulated areas (non first-time buyers)
    return price - loan + acquisition_tax(price), loan


def unit_key(metric, area):
    keys = metric.get("areas", {})
    return min(keys, key=lambda k: abs(keys[k] - area)) if keys else None


def bunching(seoul_codes):
    """Seoul trades (all sizes) just under, at and just over 15억 per window,
    plus two neighbouring 0.4억 bands as a check on overall volume."""
    bands = {
        "14.80~14.99": (148000, 149999), "=15.00": (150000, 150000), "15.01~15.20": (150001, 152000),
        "13.80~14.20": (138000, 142000), "15.80~16.20": (158000, 162000),
    }
    out = {w: {k: 0 for k in bands} for w in WINDOWS}
    for code in seoul_codes:
        trades = json.loads((ROOT / f"web/data/trades/{code}.json").read_text())["complexes"]
        for v in trades.values():
            for r in v:
                if not clean(r):
                    continue
                for w, (a, b) in WINDOWS.items():
                    if a <= r[0] <= b:
                        for k, (lo, hi) in bands.items():
                            if lo <= r[3] <= hi:
                                out[w][k] += 1
    for o in out.values():
        o["under_per_over"] = (o["14.80~14.99"] + o["=15.00"]) / o["15.01~15.20"]
    return out


def dedupe(picks):
    """Drop a complex listed twice (same dong, households and FAR)."""
    groups = defaultdict(list)
    for p in picks:
        groups[(p["umd"], p["units"], round(p["far"] or 0, 1))].append(p)
    return [max(g, key=lambda p: p["n"]) for g in groups.values()]


def main():
    data = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    metrics = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    seoul = sorted({c["code"] for c in data if c["sido"] == "서울특별시"})
    out = {"bunch": bunching(seoul), "areas": {}}
    last = ""
    for code, label in AREAS.items():
        trades = json.loads((ROOT / f"web/data/trades/{code}.json").read_text())["complexes"]
        info = {str(c["id"]): c for c in data if c["code"] == code}
        rows = [r for v in trades.values() for r in v if is84(r)]
        last = max(last, max(r[0] for r in rows))
        ry = [r[3] for r in rows if r[0][:4] == Y]
        r21 = [r[3] for r in rows if r[0][:4] == "2021"]
        picks = []
        for cid, v in trades.items():
            c = info.get(cid)
            ly = [r for r in v if is84(r) and r[0][:4] == Y]
            if c is None or len(ly) < MIN_N:
                continue
            med = st.median(r[3] for r in ly)
            if not BAND[0] <= med <= BAND[1]:
                continue
            m = metrics.get(c["key"], {})
            uk = unit_key(m, st.median(r[1] for r in ly))
            land = m.get("land", {}).get(uk)
            far = m.get("far")
            if m.get("farEst") and far is not None and far < MIN_FAR_EST:
                land, far = None, None
            rent = m.get("rent", {}).get(uk)
            rent_est = uk in (m.get("rentEst") or [])
            picks.append({
                "name": c["nm"], "key": c["key"], "umd": c["umd"], "n": len(ly), "med": med,
                "above": sum(r[3] > PIVOT for r in ly) / len(ly),
                "built": int(m["occ"][:4]) if m.get("occ") else c.get("by"), "units": m.get("units"),
                "sub": m.get("sub"), "subEst": m.get("subEst", False),
                "far": far, "farEst": m.get("farEst", False),
                "land_py": land[1] if land else None, "landEst": m.get("landEst", False),
                "ppy_land": med / land[1] if land else None,
                "jeonse": rent[0] / med if rent and not rent_est else None,
            })
        picks = sorted(dedupe(picks), key=lambda p: p["med"])
        val = lambda k: [p[k] for p in picks if p[k] is not None]
        out["areas"][label] = {
            "n": len(ry), "med": st.median(ry), "n21": len(r21), "med21": st.median(r21),
            "at_or_below": sum(p <= PIVOT for p in ry) / len(ry),
            "in_band": sum(BAND[0] <= p <= BAND[1] for p in ry) / len(ry),
            "band_complexes": len(picks), "band_trades": sum(p["n"] for p in picks),
            "built_med": st.median(val("built")), "units_med": st.median(val("units")),
            "near_share": sum(p["sub"][0] in NEAR for p in picks if p["sub"]) / len(picks),
            "ppy_land_med": st.median(val("ppy_land")),
            "jeonse_med": st.median(val("jeonse")) if val("jeonse") else None,
            "picks": picks,
        }
    out["last_trade"] = last
    print(json.dumps(out, ensure_ascii=False, indent=1))

    eok = lambda v: f"{v / 10000:.1f}억"
    print("\nbunching (Seoul, all sizes):")
    for w, o in out["bunch"].items():
        print(f"  {w}: {o}")
    for p in (149000, 150000, 151000, 155000):
        c, loan = cash_needed(p)
        print(f"cash at {p}: loan {loan:.0f}, tax {acquisition_tax(p):.0f}, cash {c:.0f}")
    print(f"\n| 지역 | {Y}년 중앙값 (건수) | 2021년 | 2021년 대비 | 15억 이하 비중 | 14~16억 비중 |\n|---|---:|---:|---:|---:|---:|")
    for k, o in out["areas"].items():
        print(f"| {k} | **{eok(o['med'])}** ({o['n']:,}건) | {eok(o['med21'])} | {(o['med'] / o['med21'] - 1) * 100:+.0f}% "
              f"| {o['at_or_below'] * 100:.0f}% | {o['in_band'] * 100:.0f}% |")
    print("\n| 지역 | 단지 수 (거래) | 준공 중앙값 | 세대수 중앙값 | 역 10분 이내 | 대지지분 1평당 | 전세가율 |\n|---|---:|---:|---:|---:|---:|---:|")
    for k, o in out["areas"].items():
        js = f"{o['jeonse_med'] * 100:.0f}%" if o["jeonse_med"] else "-"
        print(f"| {k} | {o['band_complexes']}곳 ({o['band_trades']}건) | {o['built_med']:.0f} | {o['units_med']:,.0f} "
              f"| {o['near_share'] * 100:.0f}% | {o['ppy_land_med'] / 10000:.2f}억 | {js} |")
    for k, o in out["areas"].items():
        print(f"\n{k}\n| 단지 | {Y}년 중앙값 (건수) | 15억 초과 | 준공 | 세대수 | 역 | 대지지분 1평당 | 전세가율 |"
              "\n|---|---:|---:|---:|---:|---|---:|---:|")
        for q in o["picks"]:
            link = f"[{q['name']}]({SITE}#k={quote(q['key'], safe='')})"
            sub = f"{q['sub'][2].split(',')[0].removesuffix('역')} {q['sub'][0].replace('이내', '')}" if q["sub"] else "-"
            if q["subEst"]:
                sub = "≈" + sub
            land = (("≈" if q["landEst"] else "") + f"{q['ppy_land'] / 10000:.2f}억") if q["ppy_land"] else "-"
            js = f"{q['jeonse'] * 100:.0f}%" if q["jeonse"] else "-"
            print(f"| {link} | {eok(q['med'])} ({q['n']}건) | {q['above'] * 100:.0f}% | {q['built']} | {q['units'] or 0:,} "
                  f"| {sub} | {land} | {js} |")


if __name__ == "__main__":
    sys.exit(main())
