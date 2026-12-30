"""Numbers for the "마곡지구 아파트" post (2026-12-30).

The Magok district (Gangseo-gu, 마곡동) was built by SH from 2014: the
마곡엠밸리 complexes 1-15 plus two Hillstate complexes inside the district
(마곡힐스테이트, 마곡13단지힐스테이트마스터). For these 16 complexes the
84 m2 unit (exclusive 84-85.99 m2) and the 114 m2 unit (114-115.99 m2)
are followed per year since the first resale.

Price measure: median arm's-length price (direct and cancelled trades
excluded). "Recent" = the last 12 months up to the latest trade in the
Seoul files. Also: 2021 median (previous peak year), 2023 median, jeonse
median of the 84 m2 unit from map-metrics rent, walking bucket/station.

Benchmark on one footing: chained same-complex index of exclusive-area
price per pyeong for units of 75-90 m2 (each year, the median ratio of
this year's to last year's per-complex median over complexes with at least
MIN_C trades in both years), for the Magok complexes, the rest of
Gangseo-gu and all of Seoul. Duplicate records (same gu, dong, households
and FAR) are merged as in blog_rebuild30.py.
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
A114 = (114.0, 116.0)
ABENCH = (75, 90)
MIN_N = 10
MIN_C = 3
GU = "11500"
# Magok district complexes (all in 마곡동), keyed by lot number.
MAGOK = [
    "11500|마곡동|734", "11500|마곡동|735", "11500|마곡동|736", "11500|마곡동|738",
    "11500|마곡동|740", "11500|마곡동|743", "11500|마곡동|743-4", "11500|마곡동|741",
    "11500|마곡동|744", "11500|마곡동|747", "11500|마곡동|746", "11500|마곡동|746-1",
    "11500|마곡동|748", "11500|마곡동|750", "11500|마곡동|751", "11500|마곡동|1589",
]
# 마곡일성트루엘 (2013, 98 households) and 마곡노블리안 (2021, 49) are small
# private buildings at the district edge and are left out.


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


def per_complex_years(cxs, met, sel):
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
    return per


def chain(per, years):
    idx, out = 1.0, {years[0]: (1.0, 0)}
    for y in years[1:]:
        rs = [p[y] / p[y - 1] for p in per if y in p and y - 1 in p]
        idx *= st.median(rs)
        out[y] = (idx, len(rs))
    return out


def main():
    by_key, cxs, met = load()
    magok = set(MAGOK)
    for c in cxs:
        if c["sido"].startswith("서울"):
            trades_for(c)
    last = max(r[0] for code in _T.values() for v in code.values() for r in v)
    d1 = date(int(last[:4]), int(last[4:6]), int(last[6:]))
    start = (d1 - timedelta(days=365)).strftime("%Y%m%d")
    print(f"window {start} ~ {last}")

    rows84, rows114 = {}, {}
    for k in MAGOK:
        t = [r for r in trades_for(by_key[k]) if clean(r)]
        rows84[k] = [r for r in t if A84[0] <= r[1] < A84[1]]
        rows114[k] = [r for r in t if A114[0] <= r[1] < A114[1]]

    print("\n## per complex, 84m2 (recent 12m n; 2021; 2023; jeonse)")
    print("| 단지 | 입주 | 세대 | 역(도보) | 최근 1년 84㎡(건) | 2021 | 2023 | 2021 대비 | 전세(건) | 전세가율 |")
    print("|---|---:|---:|---|---:|---:|---:|---:|---:|---:|")
    out = []
    for k in MAGOK:
        c, m = by_key[k], met.get(k, {})
        rows = rows84[k]
        now = [r[3] for r in rows if r[0] > start]
        y21 = [r[3] for r in rows if r[0][:4] == "2021"]
        y23 = [r[3] for r in rows if r[0][:4] == "2023"]
        rent = (m.get("rent") or {}).get("84")
        mn = st.median(now) if now else None
        out.append((mn or 0, c, m, now, y21, y23, rent))
    for mn, c, m, now, y21, y23, rent in sorted(out, key=lambda x: -x[0]):
        sub = m.get("sub") or ["-", "-", "-"]
        jr = f"{rent[0] / mn * 100:.0f}%" if rent and mn else "-"
        ch = f"{(mn / st.median(y21) - 1) * 100:+.0f}%" if mn and len(y21) >= 3 else "-"
        flag = "" if len(now) >= MIN_N else "*"
        print(f"| {link(c)} | {c['by']} | {m.get('units', 0):,} | {sub[2]} {sub[0]} | "
              f"{eok(mn) if mn else '-'} ({len(now)}){flag} | "
              f"{eok(st.median(y21)) + f' ({len(y21)})' if y21 else '-'} | "
              f"{eok(st.median(y23)) + f' ({len(y23)})' if y23 else '-'} | {ch} | "
              f"{eok(rent[0]) + f' ({rent[1]})' if rent else '-'} | {jr} |")

    print("\n## pooled 84m2 per year (n) and 114m2 per year (n)")
    for y in range(2014, 2027):
        a = [r[3] for k in MAGOK for r in rows84[k] if r[0][:4] == str(y)]
        b = [r[3] for k in MAGOK for r in rows114[k] if r[0][:4] == str(y)]
        print(y, eok(st.median(a)) if a else "-", len(a), "|",
              eok(st.median(b)) if b else "-", len(b))
    now84 = [r[3] for k in MAGOK for r in rows84[k] if r[0] > start]
    now114 = [r[3] for k in MAGOK for r in rows114[k] if r[0] > start]
    print("recent 84", eok(st.median(now84)), len(now84), " recent 114", eok(st.median(now114)), len(now114))

    print("\n## half-year pooled 84m2")
    hy = defaultdict(list)
    for k in MAGOK:
        for r in rows84[k]:
            hy[f"{r[0][:4]}H{1 if r[0][4:6] <= '06' else 2}"].append(r[3])
    for h in sorted(hy):
        print(h, eok(st.median(hy[h])), len(hy[h]))

    print("\n## by station group, recent 12m 84m2")
    grp = defaultdict(list)
    for k in MAGOK:
        sub = met.get(k, {}).get("sub") or ["-", "-", "-"]
        grp[(sub[0], sub[1])] += [r[3] for r in rows84[k] if r[0] > start]
    for g, v in sorted(grp.items()):
        if v:
            print(g, eok(st.median(v)), len(v))

    print("\n## complexes with >=5 recent 84m2 trades vs the rest pooled")
    few = [k for k in MAGOK if sum(r[0] > start for r in rows84[k]) < 5]
    for nm, ks in (("rest", few), ("all", MAGOK)):
        v = [r[3] for k in ks for r in rows84[k] if r[0] > start]
        v21 = [r[3] for k in ks for r in rows84[k] if r[0][:4] == "2021"]
        print(nm, len(ks), eok(st.median(v)), len(v), "2021", eok(st.median(v21)), len(v21))
    print("total 84m2 trades", sum(len(v) for v in rows84.values()))

    print("\n## west (M-Valley 1-5, Sinbanghwa side) vs the rest")
    west = set(MAGOK[:5])
    for nm, ks in (("west", [k for k in MAGOK if k in west]), ("east", [k for k in MAGOK if k not in west])):
        for lab, f in (("2021", lambda r: r[0][:4] == "2021"), ("recent", lambda r: r[0] > start)):
            v = [r[3] for k in ks for r in rows84[k] if f(r)]
            print(nm, lab, eok(st.median(v)), len(v))

    print("\n## chained same-complex index (75-90 m2 per pyeong)")
    yrs = list(range(2016, 2027))
    res = {}
    for nm, sel in (("magok", lambda c: c["key"] in magok),
                    ("gangseo-ex", lambda c: c["code"] == GU and c["key"] not in magok),
                    ("seoul", lambda c: c["sido"].startswith("서울"))):
        res[nm] = chain(per_complex_years(cxs, met, sel), yrs)
        ix = res[nm]
        print(nm, " ".join(f"{y}:{v[0]:.3f}/{v[1]}" for y, v in ix.items()))
    for a in (2016, 2019, 2021, 2023):
        print(f"{a}->2026", " ".join(f"{n} x{res[n][2026][0] / res[n][a][0]:.2f}" for n in res))

    print("\n## per-pyeong level 2026 (75-90 m2): magok vs gangseo-ex vs seoul (median of complexes)")
    for nm, sel in (("magok", lambda c: c["key"] in magok),
                    ("gangseo-ex", lambda c: c["code"] == GU and c["key"] not in magok),
                    ("seoul", lambda c: c["sido"].startswith("서울"))):
        per = per_complex_years(cxs, met, sel)
        v = [p[2026] for p in per if 2026 in p]
        print(nm, f"{st.median(v):,.0f}", len(v))

    print("\n## land share (84) and FAR")
    for k in MAGOK:
        m = met.get(k, {})
        now = [r[3] for r in rows84[k] if r[0] > start]
        land = (m.get("land") or {}).get("84")
        print(by_key[k]["nm"], "land84", land, "landEst", m.get("landEst"), "far", m.get("far"),
              "farEst", m.get("farEst"), "peak84", (m.get("peak") or {}).get("84"),
              "high84", (m.get("high") or {}).get("84"), "rv", m.get("rv"),
              "recent max", eok(max(now)) if now else "-")

    print("\n## dup check: same dong/units/far within Gangseo")
    for k in MAGOK:
        m = met.get(k, {})
        sig = (by_key[k]["umd"], m.get("units"), round(m.get("far") or 0, 1))
        twins = [c["nm"] + " " + c["key"] for c in cxs if c["key"] != k and c["code"] == GU
                 and (c["umd"], met.get(c["key"], {}).get("units"),
                      round(met.get(c["key"], {}).get("far") or 0, 1)) == sig]
        print(by_key[k]["nm"], twins)


if __name__ == "__main__":
    main()
