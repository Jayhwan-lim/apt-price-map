"""Numbers for the "6억 안팎 84㎡, 서울 vs 부천·기흥·남양주" post.

Takes 84㎡-class complexes (exclusive 83~86㎡) whose last-12-month median
falls in the 5.5억~6.5억 band and compares:
  - Seoul (any district; all of Seoul is a regulated, land-permit area);
  - Gyeonggi Bucheon and Namyangju (not regulated as of the post date) and
    Yongin Giheung (regulated and land-permit since 2026-07-01).

Per complex: arm's-length trades only (no direct deals, no cancellations),
at least MIN_N trades in the window. Reported: age, households, straight-
line distance to the nearest station, land share per pyeong (≈ when
landEst), parking per household (registered values), jeonse ratio (rent
median with at least MIN_RENT contracts), change against the same complex's
2021 median, and change between the two halves of the window. Duplicates
(same district, dong, households and FAR) are merged and land shares that
contradict the FAR are dropped, as in blog_rebuild30.py / blog_9eok84.py.
Also prints how scarce the band is in Seoul (share of Seoul 84㎡ complexes
at or below 6.5억) and the cash a first buyer would need.
"""

import json
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W12 = ("20251215", "20261215")  # contracts through 2026-12-14
Y2021 = ("20210101", "20220101")
HALF = "20260615"
LO, HI = 55000, 65000  # 5.5억 ~ 6.5억 in 10k KRW
MIN_N = 5
MIN_N21 = 3
MIN_RENT = 3
PY = 3.3058
WALK = 70  # m per minute, the map's scale

SEOUL_CODES = None  # filled from complexes.json (sido == 서울특별시)
GYEONGGI = {"41190": "부천", "41463": "용인 기흥", "41360": "남양주"}
REGULATED_GG = {"41463"}


def clean(r):
    return not r[4] and not r[5]


def is84(r):
    return 83 <= r[1] < 86 and clean(r)


def unit_key(m, area):
    keys = m.get("areas") or {}
    return min(keys, key=lambda k: abs(keys[k] - area)) if keys else None


def fits(area, land_py, far):
    """Land share consistent with the FAR (supply ~1.3x exclusive area)."""
    implied = area * 1.3 / (land_py * PY) * 100
    return 0.55 * far <= implied <= 1.8 * far


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    subway = json.loads((ROOT / "data/facts/subway.json").read_text())
    seoul = {c["code"]: c["sgg"] for c in cxs if c["sido"] == "서울특별시"}
    codes = {**seoul, **GYEONGGI}
    rows = []
    for code, lab in codes.items():
        path = ROOT / f"web/data/trades/{code}.json"
        if not path.exists():
            continue
        trades = json.loads(path.read_text())["complexes"]
        for c in cxs:
            if c["code"] != code:
                continue
            m = met.get(c["key"], {})
            occ = m.get("occ") or ""
            year = int(occ[:4]) if occ[:4].isdigit() else c.get("by")
            t = trades.get(str(c["id"]), [])
            now = [r for r in t if is84(r) and W12[0] <= r[0] < W12[1]]
            if len(now) < MIN_N or not year:
                continue
            y21 = [r[3] for r in t if is84(r) and Y2021[0] <= r[0] < Y2021[1]]
            h1 = [r[3] for r in now if r[0] < HALF]
            h2 = [r[3] for r in now if r[0] >= HALF]
            area = st.median(r[1] for r in now)
            med = st.median(r[3] for r in now)
            uk = unit_key(m, area)
            land = (m.get("land") or {}).get(uk)
            land_py = land[1] if land else None
            far = m.get("far")
            if land_py and far and not fits(area, land_py, far):
                land_py = None
            rent = (m.get("rent") or {}).get(uk)
            jeonse = rent[0] / med if rent and rent[1] >= MIN_RENT and uk not in (m.get("rentEst") or []) else None
            s = subway.get(c["key"])
            rows.append({
                "key": c["key"], "nm": c["nm"], "umd": c["umd"], "code": code, "label": lab,
                "seoul": code in seoul, "reg": code in seoul or code in REGULATED_GG,
                "year": year, "units": m.get("units"), "far": far, "n": len(now), "med": med,
                "prices": [r[3] for r in now],
                "med21": st.median(y21) if len(y21) >= MIN_N21 else None,
                "land_py": land_py, "land_est": bool(m.get("landEst")),
                "ppy_land": med / land_py if land_py else None,
                "park": None if m.get("parkEst") else m.get("park"),
                "jeonse": jeonse,
                "dist": s[1] if s else None,
                "station": s[0].split(" ")[0] if s else None,
                "half": st.median(h2) / st.median(h1) - 1 if len(h1) >= 3 and len(h2) >= 3 else None,
            })
    return dedupe(rows)


def dedupe(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["code"], r["umd"], r["units"], round(r["far"] or 0, 1))].append(r)
    out = []
    for g in groups.values():
        if g[0]["units"] is None:
            out.extend(g)
        else:
            out.append(max(g, key=lambda r: r["n"]))
    return out


def summary(rs):
    def med(field):
        v = [r[field] for r in rs if r[field] is not None]
        return st.median(v) if v else None
    dist = [r["dist"] for r in rs if r["dist"] is not None]
    half = [r["half"] for r in rs if r["half"] is not None]
    chg = [r["med"] / r["med21"] - 1 for r in rs if r["med21"]]
    with_land = [r for r in rs if r["land_py"]]
    return {
        "complexes": len(rs), "trades": sum(r["n"] for r in rs),
        "price": st.median(p for r in rs for p in r["prices"]),
        "year": med("year"), "units": med("units"),
        "dist": st.median(dist) if dist else None,
        "near10": sum(r["dist"] is not None and r["dist"] <= 10 * WALK for r in rs) / len(rs),
        "half": st.median(half) if half else None, "n_half": len(half),
        "land_py": med("land_py"), "ppy_land": med("ppy_land"), "n_land": len(with_land),
        "land_est": sum(r["land_est"] for r in with_land) / max(1, len(with_land)),
        "park": med("park"), "n_park": sum(1 for r in rs if r["park"] is not None),
        "jeonse": med("jeonse"), "n_jeonse": sum(1 for r in rs if r["jeonse"] is not None),
        "chg21": st.median(chg) if chg else None, "n21": len(chg),
        "old20": sum(r["year"] <= 2006 for r in rs) / len(rs),
    }


def acquisition_tax(price):
    """1-home acquisition tax plus local education tax, units <= 85 m2."""
    rate = 1.0 if price <= 60000 else 3.0 if price > 90000 else price / 10000 * 2 / 3 - 3
    return price * rate * 1.1 / 100


def cash(price, ltv):
    return price - min(price * ltv, 60000) + acquisition_tax(price)


def main():
    rows = load()
    band = [r for r in rows if LO <= r["med"] <= HI]
    seoul = [r for r in band if r["seoul"]]
    groups = {"서울": seoul}
    for code, lab in GYEONGGI.items():
        groups[lab] = [r for r in band if r["code"] == code]
    out = {k: summary(v) for k, v in groups.items()}

    seoul_all = [r for r in rows if r["seoul"]]
    scarcity = {
        "seoul_84_complexes": len(seoul_all),
        "at_or_below_6.5": sum(r["med"] <= HI for r in seoul_all),
        "at_or_below_6.0": sum(r["med"] <= 60000 for r in seoul_all),
        "band_by_gu": Counter(r["label"] for r in seoul).most_common(),
    }
    gg_ctx = {lab: [sum(1 for r in rows if r["code"] == code),
                    sum(1 for r in rows if r["code"] == code and LO <= r["med"] <= HI)]
              for code, lab in GYEONGGI.items()}
    print(json.dumps({"groups": out, "scarcity": scarcity, "gg_ctx": gg_ctx}, ensure_ascii=False, indent=1))

    eok = lambda v: f"{v / 10000:.2f}억"
    pct = lambda v: f"{v * 100:+.0f}%".replace("-", "−")
    print("\n| | 단지 | 거래 | 84㎡ 중앙값 | 준공 중앙값 | 20년 넘은 단지 | 세대수 | 역 10분 이내 |"
          "\n|---|---:|---:|---:|---:|---:|---:|---:|")
    for k, o in out.items():
        print(f"| {k} | {o['complexes']} | {o['trades']:,} | {eok(o['price'])} | {o['year']:.0f} "
              f"| {o['old20'] * 100:.0f}% | {o['units']:,.0f} | {o['near10'] * 100:.0f}% |")
    print("\n| | 대지지분 | 대지지분 1평당 | 세대당 주차 | 전세가율 | 2021년 대비 | 최근 반년 |"
          "\n|---|---:|---:|---:|---:|---:|---:|")
    for k, o in out.items():
        f = lambda v, fmt: fmt(v) if v is not None else "-"
        print(f"| {k} | {f(o['land_py'], lambda v: f'{v:.1f}평')} ({o['n_land']}, ≈{o['land_est'] * 100:.0f}%) "
              f"| {f(o['ppy_land'], eok)} | {f(o['park'], lambda v: f'{v:.2f}대')} ({o['n_park']}) "
              f"| {f(o['jeonse'], lambda v: f'{v * 100:.0f}%')} ({o['n_jeonse']}) "
              f"| {f(o['chg21'], pct)} ({o['n21']}) | {f(o['half'], pct)} ({o['n_half']}) |")
    print("\n| | 중앙값 | 취득세 등 | 무주택 LTV | 필요 현금 | 생애최초 70% | 전세 끼면 |"
          "\n|---|---:|---:|---:|---:|---:|---:|")
    for k, o in out.items():
        p = o["price"]
        ltv = 0.4 if k in ("서울", "용인 기흥") else 0.7
        gap = eok(p * (1 - o["jeonse"]) + acquisition_tax(p)) if o["jeonse"] else "-"
        print(f"| {k} | {eok(p)} | {eok(acquisition_tax(p))} | {ltv * 100:.0f}% | **{eok(cash(p, ltv))}** "
              f"| {eok(cash(p, 0.7))} | {gap} |")

    link = lambda r: f"[{r['nm'].split(',')[-1]}]({SITE}#k={quote(r['key'], safe='')})"
    for name, rs in groups.items():
        print(f"\n{name}: most traded\n| 단지 | 동 | 84㎡ 중앙값 (건수) | 준공 | 세대수 | 역 (직선) | 전세가율 | 2021년 대비 |"
              "\n|---|---|---:|---:|---:|---|---:|---:|")
        for r in sorted(rs, key=lambda r: -r["n"])[:6]:
            dist = f"{r['station']} ≈{r['dist'] / WALK:.0f}분" if r["dist"] is not None else "-"
            jr = f"{r['jeonse'] * 100:.0f}%" if r["jeonse"] else "-"
            c21 = pct(r["med"] / r["med21"] - 1) if r["med21"] else "-"
            where = f"{r['label']} {r['umd']}" if r["seoul"] else r["umd"]
            print(f"| {link(r)} | {where} | {eok(r['med'])} ({r['n']}건) | {r['year']} "
                  f"| {r['units'] or 0:,} | {dist} | {jr} | {c21} |")


if __name__ == "__main__":
    sys.exit(main())
