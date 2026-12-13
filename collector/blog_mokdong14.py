"""Numbers for the "목동 신시가지 1~14단지" regional post.

For the 14 Mokdong Sinsigaji complexes (Yangcheon-gu, completed 1985-88)
it reports, from arm's-length trades only (direct deals and cancelled
trades excluded):
  - last-12-month trade count, median price of the most traded unit band,
    median price per 3.3 m2 of exclusive area,
  - a same-complex, same-band ratio to the 2021 median (each trade in the
    window divided by its band's 2021 median; median of those ratios),
    which removes unit-mix effects,
  - the same ratio for the rest of Yangcheon-gu and for all of Seoul,
  - yearly arm's-length trade counts for the 14 complexes (the area became
    a land transaction permit zone on 2021-04-27),
  - half-year ratio-to-2021 series for the 14 vs Seoul,
  - jeonse ratio of the main band (map rent median / sale median).
Prints JSON plus the markdown table the post uses.
"""

import json
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W12 = ("20251212", "20261211")  # last 12 months of data (data ends 2026-12-11)
BASE_YEAR = "2021"
MIN_BASE = 3  # trades for a band's base-year median
MIN_N = 5  # trades for a 12-month median
PY = 3.305785

COMPLEXES = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
METRICS = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]


def clean(r):
    return not r[4] and not r[5]


def band(area):
    return round(area)


def mokdong_ids():
    out = []
    for c in COMPLEXES:
        if c["code"] == "11470" and c["nm"].startswith("목동신시가지"):
            out.append(c["id"])
    return sorted(out, key=lambda i: int(COMPLEXES[i]["nm"].replace("목동신시가지", "")))


def base_medians(rows, year):
    by = defaultdict(list)
    for r in rows:
        if r[0][:4] == year:
            by[band(r[1])].append(r[3])
    return {b: st.median(v) for b, v in by.items() if len(v) >= MIN_BASE}


def ratios(rows, lo, hi, year=BASE_YEAR):
    """Ratios of trades in [lo, hi] to the same band's base-year median."""
    base = base_medians(rows, year)
    return [r[3] / base[band(r[1])] for r in rows
            if lo <= r[0] <= hi and band(r[1]) in base]


def load(code):
    p = ROOT / f"web/data/trades/{code}.json"
    d = json.loads(p.read_text())["complexes"]
    return {int(k): [r for r in v if clean(r)] for k, v in d.items()}


def main():
    ids = mokdong_ids()
    assert len(ids) == 14, ids
    yc = load("11470")
    res = {"window": W12, "complexes": []}
    all_r = []
    for i in ids:
        c = COMPLEXES[i]
        m = METRICS.get(c["key"], {})
        rows = yc.get(i, [])
        win = [r for r in rows if W12[0] <= r[0] <= W12[1]]
        cnt = Counter(band(r[1]) for r in win)
        main_b = cnt.most_common(1)[0][0] if win else None
        mv = [r[3] for r in win if band(r[1]) == main_b]
        ppy = [r[3] / (r[1] / PY) for r in win]
        rr = ratios(rows, *W12)
        all_r += rr
        rent = None
        if main_b is not None:
            for k, a in m.get("areas", {}).items():
                if abs(a - main_b) <= 1 and k in m.get("rent", {}):
                    rent = m["rent"][k][0]
        res["complexes"].append({
            "nm": c["nm"], "key": c["key"], "umd": c["umd"],
            "units": m.get("units"), "occ": m.get("occ"), "sub": m.get("sub"),
            "n12": len(win), "main_band": main_b, "main_n": len(mv),
            "main_med": st.median(mv) if len(mv) >= MIN_N else None,
            "ppy": round(st.median(ppy)) if len(win) >= MIN_N else None,
            "vs2021": round(st.median(rr), 3) if len(rr) >= MIN_N else None,
            "vs2021_n": len(rr),
            "jeonse": round(rent / st.median(mv), 3) if rent and len(mv) >= MIN_N else None,
        })
    res["mok14_vs2021"] = round(st.median(all_r), 3)
    res["mok14_vs2021_n"] = len(all_r)
    res["mok14_units"] = sum(x["units"] or 0 for x in res["complexes"])
    res["mok14_n12"] = sum(x["n12"] for x in res["complexes"])

    # rest of Yangcheon-gu and all of Seoul
    others = []
    for i, rows in yc.items():
        if i not in ids:
            others += ratios(rows, *W12)
    res["yangcheon_rest_vs2021"] = [round(st.median(others), 3), len(others)]

    seoul = []
    halves = defaultdict(lambda: {"mok": [], "seoul": []})
    hal = [(f"{y}H{h}", f"{y}{'01' if h == 1 else '07'}01", f"{y}{'06' if h == 1 else '12'}31")
           for y in range(2021, 2027) for h in (1, 2)]
    codes = sorted({c["code"] for c in COMPLEXES if c["code"].startswith("11")})
    for code in codes:
        d = yc if code == "11470" else load(code)
        for i, rows in d.items():
            seoul += ratios(rows, *W12)
            for lab, lo, hi in hal:
                rr = ratios(rows, lo, hi)
                halves[lab]["seoul"] += rr
                if code == "11470" and i in ids:
                    halves[lab]["mok"] += rr
    res["seoul_vs2021"] = [round(st.median(seoul), 3), len(seoul)]
    res["halves"] = {k: [round(st.median(v["mok"]), 3) if len(v["mok"]) >= 20 else None, len(v["mok"]),
                         round(st.median(v["seoul"]), 3), len(v["seoul"])]
                     for k, v in sorted(halves.items())}

    # yearly trade counts (14 complexes)
    yr = Counter()
    for i in ids:
        for r in yc.get(i, []):
            yr[r[0][:4]] += 1
    res["yearly"] = {y: yr[y] for y in sorted(yr) if y >= "2015"}
    # monthly 2026 (registration lags ~30 days, so the last month is low)
    mo = Counter()
    for i in ids:
        for r in yc.get(i, []):
            if r[0] >= "20250101":
                mo[r[0][:6]] += 1
    res["monthly"] = dict(sorted(mo.items()))

    print(json.dumps(res, ensure_ascii=False, indent=1))

    print("\n| 단지 | 2021년 대비 | 최근 1년 거래 | 주력 평형(건) | 주력 평형 중앙값 | 전용 3.3㎡당 | 세대 |")
    print("|---|---:|---:|---|---:|---:|---:|")
    for x in res["complexes"]:
        nm = x["nm"].replace("목동신시가지", "") + "단지"
        link = f"[{nm}]({SITE}#k={quote(x['key'])})"
        med = f"{x['main_med'] / 1e4:.2f}억" if x["main_med"] else "-"
        ppy = f"{x['ppy'] / 1e4:.2f}억" if x["ppy"] else "-"
        vs = f"{(x['vs2021'] - 1) * 100:+.0f}%" if x["vs2021"] else "-"
        print(f"| {link} | {vs} | {x['n12']} | {x['main_band']}㎡({x['main_n']}) | {med} | {ppy} | {x['units']:,} |")


if __name__ == "__main__":
    main()
