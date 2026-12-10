"""Numbers for the "11억 안팎 84㎡, 서대문·동대문·강서 vs 하남" post.

For four regulated areas whose 84㎡ medians sit around 11억 it takes
arm's-length 84㎡-class trades (exclusive area 83~86㎡, no direct deals, no
cancellations) and reports:
  - area medians for the last 12 months and 2021, and the share of 84㎡
    trades at or below PIVOT,
  - the complexes whose 84㎡ median over the last 12 months is inside BAND
    with at least MIN_N trades: age, households, station walk bucket, FAR,
    land share, price per pyeong of land, jeonse ratio, change since 2021,
  - a per-area summary of those complexes.
Duplicate records (same district, dong, households and FAR) are merged and
land shares that contradict the FAR are dropped, as in blog_rebuild30.py.
Prints JSON plus the markdown tables the post uses.
"""

import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
AREAS = {"11410": "서대문", "11230": "동대문", "11500": "강서", "41450": "하남"}
W12 = ("20251210", "20261210")  # contract dates, last 12 months
Y2021 = ("20210101", "20220101")
BAND = (100000, 120000)  # complex 84㎡ median within 10~12억
PIVOT = 110000
MIN_N = 7  # min trades in 12 months for a complex median
MIN_N21 = 3
MIN_RENT = 3
MIN_JEONSE = 0.25  # below this the rent median is public-rental (NHF) deposits, not market jeonse
NEAR = {"5분이내", "5~10분이내"}
PY = 3.3058
LTV = 0.40  # regulated area, non-first-time buyer
LOAN_CAP = 60000  # home price 15억 or below


def acquisition_tax(price):
    """1-home acquisition tax plus local education tax, units <= 85 m2."""
    rate = 1.0 if price <= 60000 else 3.0 if price > 90000 else price / 10000 * 2 / 3 - 3
    return price * rate * 1.1 / 100


def is84(r):
    return 83 <= r[1] < 86 and not r[4] and not r[5]


def unit_key(m, area):
    keys = m.get("areas") or {}
    return min(keys, key=lambda k: abs(keys[k] - area)) if keys else None


def fits(area, land_py, far):
    """Land share consistent with the FAR (supply ~1.3x exclusive area)."""
    implied = area * 1.3 / (land_py * PY) * 100
    return 0.55 * far <= implied <= 1.8 * far


def dedupe(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["code"], r["umd"], r["units"], round(r["far"] or 0, 1))].append(r)
    out = []
    for g in groups.values():
        out.extend(g) if g[0]["units"] is None else out.append(max(g, key=lambda r: r["n"]))
    return out


def complexes(code, cxs, met, trades):
    rows = []
    for c in cxs:
        if c["code"] != code:
            continue
        t = trades.get(str(c["id"]), [])
        now = [r for r in t if is84(r) and W12[0] <= r[0] < W12[1]]
        if len(now) < MIN_N:
            continue
        med = st.median(r[3] for r in now)
        if not BAND[0] <= med <= BAND[1]:
            continue
        m = met.get(c["key"], {})
        occ = m.get("occ") or ""
        year = int(occ[:4]) if occ[:4].isdigit() else c.get("by")
        area = st.median(r[1] for r in now)
        uk = unit_key(m, area)
        land = (m.get("land") or {}).get(uk)
        land_py = land[1] if land else None
        far = m.get("far")
        if land_py and far and not fits(area, land_py, far):
            land_py = None
        rent = (m.get("rent") or {}).get(uk)
        jeonse = (rent[0] / med if rent and rent[1] >= MIN_RENT
                  and uk not in (m.get("rentEst") or []) else None)
        if jeonse is not None and jeonse < MIN_JEONSE:
            jeonse = None
        y21 = [r[3] for r in t if is84(r) and Y2021[0] <= r[0] < Y2021[1]]
        rows.append({
            "key": c["key"], "nm": c["nm"], "umd": c["umd"], "code": code, "n": len(now), "med": med,
            "prices": [r[3] for r in now], "year": year, "units": m.get("units"), "far": far,
            "farEst": bool(m.get("farEst")), "sub": m.get("sub"), "subEst": bool(m.get("subEst")),
            "land_py": land_py, "landEst": bool(m.get("landEst")),
            "ppy_land": med / land_py if land_py else None, "jeonse": jeonse,
            "med21": st.median(y21) if len(y21) >= MIN_N21 else None,
        })
    return sorted(dedupe(rows), key=lambda r: r["med"])


def main():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    out = {}
    for code, label in AREAS.items():
        trades = json.loads((ROOT / f"web/data/trades/{code}.json").read_text())["complexes"]
        rows = [r for v in trades.values() for r in v if is84(r)]
        r12 = [r[3] for r in rows if W12[0] <= r[0] < W12[1]]
        r21 = [r[3] for r in rows if Y2021[0] <= r[0] < Y2021[1]]
        picks = complexes(code, cxs, met, trades)
        val = lambda k: [p[k] for p in picks if p[k] is not None]
        chg = [p["med"] / p["med21"] - 1 for p in picks if p["med21"]]
        out[label] = {
            "n12": len(r12), "med12": st.median(r12), "n21": len(r21), "med21": st.median(r21),
            "below_pivot": sum(p <= PIVOT for p in r12) / len(r12),
            "band_complexes": len(picks), "band_trades": sum(p["n"] for p in picks),
            "built_med": st.median(val("year")), "units_med": st.median(val("units")),
            "near_share": sum(bool(p["sub"]) and p["sub"][0] in NEAR for p in picks) / len(picks),
            "far_med": st.median(val("far")), "land_py_med": st.median(val("land_py")),
            "ppy_land_med": st.median(val("ppy_land")),
            "land_est_share": sum(p["landEst"] for p in picks if p["land_py"]) / max(1, len(val("land_py"))),
            "jeonse_med": st.median(val("jeonse")) if val("jeonse") else None, "n_jeonse": len(val("jeonse")),
            "chg21_med": st.median(chg) if chg else None, "n21": len(chg),
            "picks": picks,
        }
    print(json.dumps({k: {**o, "picks": [{**p, "prices": None} for p in o["picks"]]} for k, o in out.items()},
                     ensure_ascii=False, indent=1))

    eok = lambda v: f"{v / 10000:.1f}억"
    print("\n| 지역 | 최근 1년 중앙값 (건수) | 2021년 | 2021년 대비 | 11억 이하 거래 비중 |\n|---|---:|---:|---:|---:|")
    for k, o in out.items():
        print(f"| {k} | **{eok(o['med12'])}** ({o['n12']:,}건) | {eok(o['med21'])} "
              f"| {(o['med12'] / o['med21'] - 1) * 100:+.0f}% | {o['below_pivot'] * 100:.0f}% |")
    p = PIVOT
    loan = min(p * LTV, LOAN_CAP)
    print(f"\ncash at 11억: price {p} - loan {loan:.0f} + tax {acquisition_tax(p):.0f} = {p - loan + acquisition_tax(p):.0f}")
    print("\n| 지역 | 단지 수 (거래) | 준공 중앙값 | 세대수 중앙값 | 역 10분 이내 | 대지지분 중앙값 | 대지지분 1평당 | 전세가율 | 2021년 대비 |"
          "\n|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for k, o in out.items():
        js = f"{o['jeonse_med'] * 100:.0f}%" if o["jeonse_med"] else "-"
        print(f"| {k} | {o['band_complexes']}곳 ({o['band_trades']}건) | {o['built_med']:.0f} | {o['units_med']:,.0f} "
              f"| {o['near_share'] * 100:.0f}% | {o['land_py_med']:.1f}평 | {o['ppy_land_med'] / 10000:.2f}억 | {js} "
              f"| {o['chg21_med'] * 100:+.0f}% |")
        print(f"  FAR median {o['far_med']:.0f}%, land est share {o['land_est_share']:.0%}, "
              f"jeonse n {o['n_jeonse']}, 2021 n {o['n21']}")
    for k, o in out.items():
        print(f"\n{k}\n| 단지 | 동 | 1년 중앙값 (건수) | 준공 | 세대수 | 역 | 대지지분 1평당 | 전세가율 |"
              "\n|---|---|---:|---:|---:|---|---:|---:|")
        for q in o["picks"]:
            link = f"[{q['nm']}]({SITE}#k={quote(q['key'], safe='')})"
            sub = (f"{q['sub'][2].split(',')[0].removesuffix('역')} {q['sub'][0].replace('이내', '')}"
                   if q["sub"] else "-")
            if q["sub"] and q["subEst"]:
                sub = "≈" + sub
            land = (("≈" if q["landEst"] else "") + f"{q['ppy_land'] / 10000:.2f}억") if q["ppy_land"] else "-"
            js = f"{q['jeonse'] * 100:.0f}%" if q["jeonse"] else "-"
            c21 = f" 21:{(q['med'] / q['med21'] - 1) * 100:+.0f}%" if q["med21"] else ""
            print(f"| {link} | {q['umd']} | {eok(q['med'])} ({q['n']}건) | {q['year']} | {q['units'] or 0:,} "
                  f"| {sub} | {land} | {js} |{c21} far {q['far']}{'≈' if q['farEst'] else ''}")


if __name__ == "__main__":
    sys.exit(main())
