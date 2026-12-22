"""Numbers for the "9억이면 서울 59㎡, 수지·영통·광명은 40평대" post.

Same money, different size: compares, at the 9억 price level (complex
median between LOW and HIGH), two groups of complexes:
  - Seoul small: exclusive 57~61㎡ (59㎡ class) in Eunpyeong, Seongbuk,
    Gangseo;
  - Gyeonggi large: exclusive 110~136㎡ (supply 40-pyeong class) in
    Yongin Suji, Suwon Yeongtong, Gwangmyeong.

Per complex: arm's-length trades only (no direct deals, no cancellations),
at least MIN_N trades of that size class in the last-12-month window.
Reported per group: price, price per 3.3㎡ of exclusive area, age,
households, straight-line distance to the nearest subway station (Kakao,
data/facts/subway.json), land share (≈ when landEst), parking per
household (registered values only), jeonse ratio (rent median with at least
MIN_RENT contracts, estimated rents skipped), change against the same
complex's 2021 median of the same size class, and the change between the
two halves of the window. Duplicate records (same district, dong,
households and FAR) are merged and land shares that contradict the FAR are
dropped, as in blog_rebuild30.py / blog_9eok84.py.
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
W12 = ("20251222", "20261222")  # contracts 2025-12-22 ~ 2026-12-21
HALF = "20260622"
Y2021 = ("20210101", "20220101")
LOW, HIGH = 80000, 100000  # 8억 ~ 10억 in 10k KRW
MIN_N = 5
MIN_N21 = 3
MIN_RENT = 3
PY = 3.3058
WALK = 70  # m per minute, the map's scale

SEOUL = {"11380": "은평", "11290": "성북", "11500": "강서"}
GYEONGGI = {"41465": "용인 수지", "41117": "수원 영통", "41210": "광명"}
SMALL = (57, 61)
LARGE = (110, 136)


def size_ok(r, rng):
    return rng[0] <= r[1] < rng[1] and not r[4] and not r[5]


def unit_key(m, area):
    keys = m.get("areas") or {}
    return min(keys, key=lambda k: abs(keys[k] - area)) if keys else None


def fits(area, land_py, far):
    """Land share consistent with the FAR (supply ~1.3x exclusive area)."""
    implied = area * 1.3 / (land_py * PY) * 100
    return 0.55 * far <= implied <= 1.8 * far


def load(codes, rng):
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    subway = json.loads((ROOT / "data/facts/subway.json").read_text())
    rows = []
    for code, name in codes.items():
        trades = json.loads((ROOT / f"web/data/trades/{code}.json").read_text())["complexes"]
        for c in cxs:
            if c["code"] != code:
                continue
            m = met.get(c["key"], {})
            occ = m.get("occ") or ""
            year = int(occ[:4]) if occ[:4].isdigit() else c.get("by")
            t = trades.get(str(c["id"]), [])
            now = [r for r in t if size_ok(r, rng) and W12[0] <= r[0] < W12[1]]
            if len(now) < MIN_N or not year:
                continue
            y21 = [r[3] for r in t if size_ok(r, rng) and Y2021[0] <= r[0] < Y2021[1]]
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
            jeonse = (rent[0] / med if rent and rent[1] >= MIN_RENT
                      and uk not in (m.get("rentEst") or []) else None)
            sw = subway.get(c["key"])
            rows.append({
                "key": c["key"], "nm": c["nm"], "umd": c["umd"], "code": code, "area_label": name,
                "year": year, "units": m.get("units"), "far": far, "n": len(now), "area": area,
                "med": med, "prices": [r[3] for r in now],
                "med21": st.median(y21) if len(y21) >= MIN_N21 else None,
                "land_py": land_py, "land_est": bool(m.get("landEst")),
                "park": None if m.get("parkEst") else m.get("park"),
                "jeonse": jeonse,
                "dist": sw[1] if sw else None,
                "station": sw[0].split(" ")[0] if sw else None,
                "ppy": med / area * PY,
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
        "area": med("area"), "ppy": med("ppy"), "year": med("year"), "units": med("units"),
        "dist": st.median(dist) if dist else None,
        "near10": sum(r["dist"] is not None and r["dist"] <= 10 * WALK for r in rs) / len(rs),
        "land_py": med("land_py"), "n_land": len(with_land),
        "land_est": sum(r["land_est"] for r in with_land) / max(1, len(with_land)),
        "park": med("park"), "n_park": sum(1 for r in rs if r["park"] is not None),
        "jeonse": med("jeonse"), "n_jeonse": sum(1 for r in rs if r["jeonse"] is not None),
        "chg21": st.median(chg) if chg else None, "n21": len(chg),
        "half": st.median(half) if half else None, "n_half": len(half),
    }


def acquisition_tax(price, large):
    """1-home acquisition tax + local education tax (+ 0.2% rural tax above 85 m2)."""
    rate = 1.0 if price <= 60000 else 3.0 if price > 90000 else price / 10000 * 2 / 3 - 3
    return price * (rate * 1.1 + (0.2 if large else 0)) / 100


def cash(price, ltv, large):
    return price - min(price * ltv, 60000) + acquisition_tax(price, large)


def main():
    small_all = load(SEOUL, SMALL)
    large_all = load(GYEONGGI, LARGE)
    band = lambda rs: [r for r in rs if LOW <= r["med"] <= HIGH]
    small, large = band(small_all), band(large_all)
    groups = {"서울 59㎡": small, "경기 40평대": large}
    for code, nm in {**SEOUL, **GYEONGGI}.items():
        groups["  " + nm] = [r for r in small + large if r["code"] == code]
    out = {k: summary(v) for k, v in groups.items() if v}

    # Context: all complexes of that size class in each area, and how many sit in the band.
    ctx = {}
    for nm_map, rs in ((SEOUL, small_all), (GYEONGGI, large_all)):
        for code, nm in nm_map.items():
            sub = [r for r in rs if r["code"] == code]
            inb = [r for r in sub if LOW <= r["med"] <= HIGH]
            ctx[nm] = [len(sub), len(inb), st.median(r["med"] for r in sub) if sub else None,
                       sum(r["med"] < LOW for r in sub), sum(r["med"] > HIGH for r in sub)]
    print(json.dumps({"groups": out, "ctx": ctx}, ensure_ascii=False, indent=1))

    eok = lambda v: f"{v / 10000:.2f}억"
    pct = lambda v: f"{v * 100:+.0f}%".replace("-", "−")
    print("\n| 지역 | 평형 단지 | 8~10억 | 전체 중앙값 | 8억 미만 | 10억 초과 |\n|---|---:|---:|---:|---:|---:|")
    for k, (a, b, p, lo, hi) in ctx.items():
        print(f"| {k} | {a} | {b} | {eok(p)} | {lo} | {hi} |")
    print("\n| | 단지 | 거래 | 중앙값 | 전용 | 전용 3.3㎡당 | 준공 | 세대수 | 역 (직선 ≈) | 역 10분 이내 |"
          "\n|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for k, o in out.items():
        print(f"| {k.strip()} | {o['complexes']} | {o['trades']:,} | {eok(o['price'])} | {o['area']:.0f}㎡ "
              f"| {o['ppy'] / 10000:.2f}억 | {o['year']:.0f} | {o['units']:,.0f} | {o['dist']:,.0f}m "
              f"| {o['near10'] * 100:.0f}% |")
    print("\n| | 대지지분 | 세대당 주차 | 전세가율 | 2021년 대비 | 최근 반년 |\n|---|---:|---:|---:|---:|---:|")
    for k, o in out.items():
        lp = f"{o['land_py']:.1f}평 ({o['n_land']}, 추정 {o['land_est'] * 100:.0f}%)" if o["land_py"] else "-"
        pk = f"{o['park']:.2f}대 ({o['n_park']})" if o["park"] else "-"
        js = f"{o['jeonse'] * 100:.0f}% ({o['n_jeonse']})" if o["jeonse"] else "-"
        c21 = f"{pct(o['chg21'])} ({o['n21']})" if o["chg21"] is not None else "-"
        hf = f"{pct(o['half'])} ({o['n_half']})" if o["half"] is not None else "-"
        print(f"| {k.strip()} | {lp} | {pk} | {js} | {c21} | {hf} |")
    print("\n| | 중앙값 | 취득세 등 | 대출 (LTV 40%) | 필요 현금 | 전세 시세 |\n|---|---:|---:|---:|---:|---:|")
    for k, lg in (("서울 59㎡", False), ("경기 40평대", True)):
        o = out[k]
        p = o["price"]
        print(f"| {k} | {eok(p)} | {eok(acquisition_tax(p, lg))} | {eok(min(p * 0.4, 60000))} "
              f"| **{eok(cash(p, 0.4, lg))}** | {eok(p * o['jeonse'])} |")

    link = lambda r: f"[{r['nm'].split(',')[-1]}]({SITE}#k={quote(r['key'], safe='')})"
    for name, rs in (("서울 59㎡", small), ("경기 40평대", large)):
        print(f"\n{name}: most traded\n| 단지 | 지역 | 중앙값 (건수) | 전용 | 준공 | 세대수 | 역 (직선) | 전세가율 |"
              "\n|---|---|---:|---:|---:|---:|---|---:|")
        for r in sorted(rs, key=lambda r: -r["n"])[:8]:
            dist = f"{r['station']} ≈{r['dist'] / WALK:.0f}분" if r["dist"] is not None else "-"
            jr = f"{r['jeonse'] * 100:.0f}%" if r["jeonse"] else "-"
            print(f"| {link(r)} | {r['area_label']} {r['umd']} | {eok(r['med'])} ({r['n']}건) | {r['area']:.0f}㎡ "
                  f"| {r['year']} | {r['units'] or 0:,} | {dist} | {jr} |")
    # Keys used in links, for the deep-link check.
    print("\nKEYS", json.dumps([r["key"] for r in sorted(small, key=lambda r: -r["n"])[:8]]
                               + [r["key"] for r in sorted(large, key=lambda r: -r["n"])[:8]], ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
