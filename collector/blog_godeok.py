"""Numbers for the "고덕 재건축 신축 8곳" post (2026-12-27).

The Godeok/Sangil (Gangdong-gu) Jugong redevelopment produced eight large
new complexes completed in 2016-2021. For each one the 84 m2 unit
(exclusive 84-85.99 m2) is followed per year since its first resale.

Price measure: median arm's-length price (direct and cancelled trades
excluded). "Recent" = the last 12 months up to the latest trade in the data.
Also: 2021 median (previous peak year), 2023 median (trough), jeonse median
of the 84 m2 unit from map-metrics rent, walking bucket to the station.

Benchmark on one footing: exclusive-area price per pyeong for units of
75-90 m2, per complex per year, then the median across complexes with at
least MIN_C trades that year, for Seoul, Gangdong-gu (eight excluded) and
the eight pooled. Duplicate records (same gu, dong, households and FAR)
are merged as in blog_rebuild30.py. The old Jugong records whose register
facts were overwritten by their successor complex are not used.
Prints the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
PY = 3.3058
A84 = (84.0, 86.0)
ABENCH = (75, 90)
MIN_N = 10
MIN_C = 3
EIGHT = [
    "11740|고덕동|688",    # 래미안힐스테이트고덕 2016 (고덕시영)
    "11740|상일동|515",    # 고덕숲아이파크 2018 (주공4)
    "11740|고덕동|693",    # 고덕그라시움 2019 (주공2)
    "11740|상일동|513",    # 고덕센트럴IPARK 2019 (주공5)
    "11740|상일동|514",    # 고덕롯데캐슬베네루체 2019 (주공7)
    "11740|상일동|519",    # 고덕아르테온 2020 (주공3)
    "11740|상일동|521",    # 고덕자이 2021 (주공6)
]
# 고덕센트럴푸르지오 (2020, 656 households) is left out: almost no 84 m2
# resales (one in the last 12 months, none in 2021 or 2023).
LEFT_OUT = "11740|고덕동|210-1"


def clean(r):
    return not r[4] and not r[5] and r[1]


def eok(v):
    return f"{v / 10000:.2f}억"


def link(c):
    return f"[{c['nm']}]({SITE}#k={quote(c['key'], safe='')})"


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    return {c["key"]: c for c in cxs}, cxs, met


_T = {}


def trades_for(c):
    if c["code"] not in _T:
        _T[c["code"]] = json.loads(
            (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
    return _T[c["code"]].get(str(c["id"]), [])


def latest_date():
    return max(r[0] for code in _T.values() for v in code.values() for r in v)


def per_pyeong_bench(cxs, met, sel):
    seen, per = set(), defaultdict(list)
    for c in cxs:
        if not sel(c):
            continue
        m = met.get(c["key"], {})
        sig = (c["sgg"], c["umd"], m.get("units"), round(m.get("far") or 0, 1))
        if m.get("units") and sig in seen:
            continue
        seen.add(sig)
        yr = defaultdict(list)
        for r in trades_for(c):
            if clean(r) and ABENCH[0] <= r[1] <= ABENCH[1]:
                yr[int(r[0][:4])].append(r[3] / r[1] * PY)
        for y, v in yr.items():
            if len(v) >= MIN_C:
                per[y].append(st.median(v))
    return {y: (st.median(v), len(v)) for y, v in per.items()}


def chain(cxs, met, sel, years):
    """Same-complex chained index: each year, the median ratio of this year's
    to last year's per-pyeong median over complexes traded in both years."""
    seen, per = set(), []
    for c in cxs:
        if not sel(c):
            continue
        m = met.get(c["key"], {})
        sig = (c["sgg"], c["umd"], m.get("units"), round(m.get("far") or 0, 1))
        if m.get("units") and sig in seen:
            continue
        seen.add(sig)
        yr = defaultdict(list)
        for r in trades_for(c):
            if clean(r) and ABENCH[0] <= r[1] <= ABENCH[1]:
                yr[int(r[0][:4])].append(r[3] / r[1] * PY)
        per.append({y: st.median(v) for y, v in yr.items() if len(v) >= MIN_C})
    idx, out = 1.0, {years[0]: 1.0}
    for y in years[1:]:
        rs = [p[y] / p[y - 1] for p in per if y in p and y - 1 in p]
        idx *= st.median(rs)
        out[y] = (idx, len(rs))
    return out


def main():
    by_key, cxs, met = load()
    for k in EIGHT:
        trades_for(by_key[k])
    trades_for(by_key["11110|견지동|110"])  # ensure a Seoul file is loaded
    # recent window: 12 months ending at the latest trade in all loaded files
    for c in cxs:
        if c["sido"].startswith("서울"):
            trades_for(c)
    last = latest_date()
    d1 = date(int(last[:4]), int(last[4:6]), int(last[6:]))
    start = (d1 - timedelta(days=365)).strftime("%Y%m%d")
    print(f"window {start} ~ {last}")

    print("\n## eight complexes, 84m2")
    print("| 단지 | 입주 | 세대 | 역까지 | 최근 1년 중앙값(건) | 2021 | 2023 | 2021 대비 | 전세 중앙값 | 전세가율 |")
    print("|---|---:|---:|---|---:|---:|---:|---:|---:|---:|")
    pool_now, pool21, pool23, rows_all = [], [], [], {}
    for k in EIGHT:
        c, m = by_key[k], met.get(k, {})
        rows = [r for r in trades_for(c) if clean(r) and A84[0] <= r[1] < A84[1]]
        rows_all[k] = rows
        now = [r[3] for r in rows if r[0] > start]
        y21 = [r[3] for r in rows if r[0][:4] == "2021"]
        y23 = [r[3] for r in rows if r[0][:4] == "2023"]
        pool_now += now; pool21 += y21; pool23 += y23
        rent = (m.get("rent") or {}).get("84")
        mn = st.median(now) if now else None
        jr = f"{rent[0] / mn * 100:.0f}%" if rent and mn else "-"
        ch = f"{(mn / st.median(y21) - 1) * 100:+.0f}%" if mn and y21 else "-"
        flag = "" if len(now) >= MIN_N else " *"
        print(f"| {link(c)} | {c['by']} | {m.get('units', 0):,} | {(m.get('sub') or ['-'])[0]} | "
              f"{eok(mn) if mn else '-'} ({len(now)}){flag} | "
              f"{eok(st.median(y21)) + f' ({len(y21)})' if y21 else '-'} | "
              f"{eok(st.median(y23)) + f' ({len(y23)})' if y23 else '-'} | {ch} | "
              f"{eok(rent[0]) + f' ({rent[1]})' if rent else '-'} | {jr} |")
    print(f"pooled now {eok(st.median(pool_now))} ({len(pool_now)})  "
          f"2021 {eok(st.median(pool21))} ({len(pool21)})  2023 {eok(st.median(pool23))} ({len(pool23)})  "
          f"now/2021 {st.median(pool_now) / st.median(pool21) - 1:+.1%}  "
          f"now/2023 {st.median(pool_now) / st.median(pool23) - 1:+.1%}")

    print("\n## pooled 84m2 per year (n)")
    for y in range(2017, 2027):
        v = [r[3] for k in EIGHT for r in rows_all[k] if r[0][:4] == str(y)]
        if v:
            print(y, eok(st.median(v)), len(v))

    print("\n## half-year pooled 84m2")
    hy = defaultdict(list)
    for k in EIGHT:
        for r in rows_all[k]:
            hy[f"{r[0][:4]}H{1 if r[0][4:6] <= '06' else 2}"].append(r[3])
    for h in sorted(hy):
        print(h, eok(st.median(hy[h])), len(hy[h]))

    print("\n## per-pyeong benchmark (75-90 m2)")
    eight = set(EIGHT)
    seoul = per_pyeong_bench(cxs, met, lambda c: c["sido"].startswith("서울"))
    gd = per_pyeong_bench(cxs, met, lambda c: c["sgg"] == "강동구" and c["key"] not in eight)
    g8 = per_pyeong_bench(cxs, met, lambda c: c["key"] in eight)
    print("| 연도 | 고덕 8곳 | 강동구(8곳 제외) | 서울 |")
    print("|---|---:|---:|---:|")
    for y in range(2019, 2027):
        print(f"| {y} | {g8[y][0]:,.0f} ({g8[y][1]}) | {gd[y][0]:,.0f} ({gd[y][1]}) | "
              f"{seoul[y][0]:,.0f} ({seoul[y][1]}) |")
    for a in (2020, 2021, 2023):
        print(f"{a}->2026: eight {g8[2026][0] / g8[a][0] - 1:+.1%}  gangdong {gd[2026][0] / gd[a][0] - 1:+.1%}  "
              f"seoul {seoul[2026][0] / seoul[a][0] - 1:+.1%}")

    print("\n## chained same-complex index (2021 = 1)")
    yrs = list(range(2021, 2027))
    for nm, sel in (("eight", lambda c: c["key"] in eight),
                    ("gangdong-ex8", lambda c: c["sgg"] == "강동구" and c["key"] not in eight),
                    ("seoul", lambda c: c["sido"].startswith("서울"))):
        ix = chain(cxs, met, sel, yrs)
        print(nm, " ".join(f"{y}:{v[0]:.3f}/{v[1]}" for y, v in ix.items() if y > 2021),
              f" 2023->2026 x{ix[2026][0] / ix[2023][0]:.3f}")

    print("\n## recent max and land-share price (84)")
    for k in EIGHT:
        c, m = by_key[k], met.get(k, {})
        now = [r for r in rows_all[k] if r[0] > start]
        land = (m.get("land") or {}).get("84")
        mx = max(now, key=lambda r: r[3])
        est = "≈" if m.get("landEst") else ""
        print(c["nm"], "max", eok(mx[3]), mx[0], "land", land,
              f"per land pyeong {est}{st.median([r[3] for r in now]) / land[1]:,.0f}" if land else "")
    lo = by_key[LEFT_OUT]
    print("left out", lo["nm"], [r[:4] for r in trades_for(lo) if clean(r) and A84[0] <= r[1] < A84[1]][:5])

    print("\n## recent new highs (84) and peaks")
    for k in EIGHT:
        m = met.get(k, {})
        print(by_key[k]["nm"], "high84", (m.get("high") or {}).get("84"), "peak84",
              (m.get("peak") or {}).get("84"), "land84", (m.get("land") or {}).get("84"),
              "landEst", m.get("landEst"), "far", m.get("far"), "farEst", m.get("farEst"))

    print("\n## dup check: same gu/dong/units/far")
    for k in EIGHT:
        m = met.get(k, {})
        sig = (by_key[k]["umd"], m.get("units"), round(m.get("far") or 0, 1))
        twins = [c["nm"] + " " + c["key"] for c in cxs if c["key"] != k and c["sgg"] == "강동구"
                 and (c["umd"], met.get(c["key"], {}).get("units"),
                      round(met.get(c["key"], {}).get("far") or 0, 1)) == sig]
        print(by_key[k]["nm"], twins)


if __name__ == "__main__":
    main()
