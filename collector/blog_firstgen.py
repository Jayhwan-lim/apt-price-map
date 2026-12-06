"""Numbers for the "1기 신도시 5곳" post.

The five first-generation new towns, complexes occupied 1989-1997:

- 분당: 성남 분당구 서현·수내·정자·이매·야탑·금곡·구미·분당동
- 일산: 고양 일산동구 마두·백석·장항, 일산서구 주엽·일산동·대화동
- 평촌: 안양 동안구 평촌·호계·비산·관양동
- 산본: 군포 산본동·금정동
- 중동: 부천 중동·상동

In dongs that mix new-town and older blocks only the new-town village
names are kept (VILLAGE, NOT_NEWTOWN); rental blocks are dropped.

Benchmark: Seoul complexes occupied in the same years (1989-1997).

Price measure: median arm's-length price (direct and cancelled trades
excluded). Mixed-use towers (FAR above MIXED_FAR) are left out and duplicate
records (same city, gu, dong, households and FAR) are merged.

1. Same-complex chained index of price per pyeong of exclusive area,
   units of 50-100 m2 (MIN_NY+ trades in both years), from 2006.
2. Now (last 12 months, W12): pooled 84 m2 median, trade count, and the
   share of complexes whose 12-month per-pyeong median is above their 2021
   calendar-year median.
3. FAR, land share and price per pyeong of land share for the most-traded
   84 m2 band (estimates counted separately), jeonse ratio.
4. Top complexes by 84 m2 median in each town.
Prints the tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
PY = 3.3058
AREA = (50, 100)
A84 = (84.0, 86.0)
MIN_NY = 3
MIN_N84 = 5
MIXED_FAR = 500
YEARS = (1989, 1997)
W12 = ("20251207", "20261207")

TOWNS = {
    "분당": ("성남시", {"서현동", "수내동", "정자동", "이매동", "야탑동", "금곡동", "구미동", "분당동"}),
    "일산": ("고양시", {"마두동", "백석동", "장항동", "주엽동", "일산동", "대화동"}),
    "평촌": ("안양시", {"평촌동", "호계동", "비산동", "관양동"}),
    "산본": ("군포시", {"산본동", "금정동"}),
    "중동": ("부천시", {"중동", "상동"}),
}

# Dongs that also hold pre-new-town or neighbouring blocks: keep only the
# new-town village names there (checked by hand against the complex list).
VILLAGE = {
    ("일산", "일산동"): ("후곡",),
    ("평촌", "호계동"): ("목련", "무궁화", "샘마을"),
    ("평촌", "비산동"): ("샛별", "은하수", "관악"),
    ("평촌", "관양동"): ("한가람", "공작"),
}
# Old small blocks in 금정동 / 상동 that predate the new town.
NOT_NEWTOWN = {("산본", "장미"), ("산본", "한양"), ("산본", "대흥"), ("산본", "신환"),
               ("산본", "우주"), ("중동", "우남")}
ORDER = list(TOWNS) + ["서울(같은 연식)"]


def clean(r):
    return not r[4] and not r[5] and r[1]


def eok(v):
    return f"{v / 10000:.2f}억"


def link(r):
    return f"[{r['nm']}]({SITE}#k={quote(r['key'], safe='')})"


def is_est(flag, band=None):
    if isinstance(flag, list):
        return band in flag if band is not None else bool(flag)
    return bool(flag)


def town_of(c):
    if c["sido"].startswith("서울"):
        return "서울(같은 연식)"
    for t, (sgg, dongs) in TOWNS.items():
        if c["sgg"] == sgg and c["umd"] in dongs:
            keep = VILLAGE.get((t, c["umd"]))
            if keep and not c["nm"].startswith(keep):
                return None
            if (t, c["nm"]) in NOT_NEWTOWN or "임대" in c["nm"]:
                return None
            return t
    return None


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    trades, rows = {}, []
    for c in cxs:
        town = town_of(c)
        if not town:
            continue
        m = met.get(c["key"], {})
        occ = m.get("occ") or ""
        year = int(occ[:4]) if occ[:4].isdigit() else c.get("by")
        if not year or not YEARS[0] <= year <= YEARS[1]:
            continue
        if (m.get("far") or 0) > MIXED_FAR:
            continue
        if c["code"] not in trades:
            trades[c["code"]] = json.loads(
                (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
        rs = [r for r in trades[c["code"]].get(str(c["id"]), []) if clean(r)]
        rows.append({"key": c["key"], "nm": c["nm"], "town": town, "sgg": c["sgg"],
                     "gu": c["gu"], "umd": c["umd"], "year": year, "units": m.get("units"),
                     "far": m.get("far"), "farEst": is_est(m.get("farEst")),
                     "areas": m.get("areas", {}), "land": m.get("land", {}),
                     "landEst": m.get("landEst"), "sub": m.get("sub"),
                     "rent": m.get("rent", {}), "rentEst": m.get("rentEst", []), "rows": rs})
    return dedupe(rows)


def dedupe(rows):
    groups = defaultdict(list)
    for r in rows:
        if not r["units"]:
            groups[("solo", r["key"])].append(r)
        else:
            groups[(r["sgg"], r["gu"], r["umd"], r["units"], round(r["far"] or 0, 1))].append(r)
    out, merged_n = [], 0
    for g in groups.values():
        best = max(g, key=lambda r: len(r["rows"]))
        if len(g) > 1:  # merge trades of duplicate records, keep one name
            merged_n += len(g) - 1
            seen, merged = set(), []
            for r in g:
                for t in r["rows"]:
                    sig = (t[0], t[1], t[2], t[3])
                    if sig not in seen:
                        seen.add(sig)
                        merged.append(t)
            best = dict(best, rows=merged)
        out.append(best)
    print("duplicate records merged:", merged_n)
    return out


def ppy(rows, lo, hi):
    v = [t[3] / t[1] * PY for t in rows if AREA[0] <= t[1] <= AREA[1] and lo <= t[0] < hi]
    return st.median(v) if len(v) >= MIN_NY else None


def yearly_ppy(r):
    acc = defaultdict(list)
    for t in r["rows"]:
        if AREA[0] <= t[1] <= AREA[1]:
            acc[int(t[0][:4])].append(t[3] / t[1] * PY)
    return {y: st.median(v) for y, v in acc.items() if len(v) >= MIN_NY}


def chain(rows, base=2006):
    per = [yearly_ppy(r) for r in rows]
    idx, out, used = 1.0, {base: 1.0}, {}
    for y in range(base + 1, 2027):
        rs = [p[y] / p[y - 1] for p in per if y in p and y - 1 in p]
        idx *= st.median(rs)
        out[y], used[y] = idx, len(rs)
    return out, used


def band84(r):
    """Map band key for the 84 m2 unit type, if the complex has one."""
    for b, a in r["areas"].items():
        if A84[0] <= a < A84[1]:
            return b
    return None


def main():
    rows = load()
    g = defaultdict(list)
    for r in rows:
        g[r["town"]].append(r)
    print("latest trade", max(t[0] for r in rows for t in r["rows"]))

    print("\n## 0. stock")
    for t in ORDER:
        fars = [r["far"] for r in g[t] if r["far"] and not r["farEst"]]
        fars_all = [r["far"] for r in g[t] if r["far"]]
        print(f"| {t} | {len(g[t])} | {sum(r['units'] or 0 for r in g[t]):,} | "
              f"{st.median(fars):.0f}% ({len(fars)}) / all {st.median(fars_all):.0f}% ({len(fars_all)}) |")

    print("\n## 1. chained index, 2006=100, 50-100 m2 per pyeong (pairs)")
    ix = {t: chain(g[t]) for t in ORDER}
    for y in range(2006, 2027):
        print(f"| {y} | " + " | ".join(f"{ix[t][0][y] * 100:.0f} ({ix[t][1].get(y, '-')})"
                                       for t in ORDER) + " |")
    for a, b in ((2006, 2026), (2016, 2026), (2021, 2026), (2021, 2023), (2023, 2026), (2025, 2026)):
        print(f"{a}->{b}: " + "  ".join(f"{t} {ix[t][0][b] / ix[t][0][a] - 1:+.1%}" for t in ORDER))
    for t in ORDER:
        s = ix[t][0]
        pk = max((y for y in s if y <= 2012), key=lambda y: s[y])
        back = next((y for y in range(pk + 1, 2027) if s[y] >= s[pk]), None)
        print(t, "pre-2013 peak", pk, f"{s[pk] * 100:.0f}", "first year back above", back,
              "trough", min(range(2006, 2016), key=lambda y: s[y]))

    print(f"\n## 2. now {W12[0]}~{W12[1]}")
    for t in ORDER:
        v = [x[3] for r in g[t] for x in r["rows"] if A84[0] <= x[1] < A84[1] and W12[0] <= x[0] < W12[1]]
        n_all = sum(1 for r in g[t] for x in r["rows"] if W12[0] <= x[0] < W12[1])
        v21 = [x[3] for r in g[t] for x in r["rows"] if A84[0] <= x[1] < A84[1] and x[0][:4] == "2021"]
        above, n = 0, 0
        for r in g[t]:
            a, b = ppy(r["rows"], "2021", "2022"), ppy(r["rows"], *W12)
            if a and b:
                n += 1
                above += b > a
        print(f"| {t} | 84 now {eok(st.median(v))} ({len(v)}) | 2021 {eok(st.median(v21))} ({len(v21)}) | "
              f"trades12 all {n_all} | above 2021: {above}/{n} = {above / n:.0%} |")

    print("\n## 3. 84 m2 land share, price per land pyeong, jeonse ratio (complexes with 5+ trades)")
    tops = {}
    for t in ORDER:
        items = []
        for r in g[t]:
            b = band84(r)
            a = [x[3] for x in r["rows"] if A84[0] <= x[1] < A84[1] and W12[0] <= x[0] < W12[1]]
            if not b or len(a) < MIN_N84:
                continue
            p = st.median(a)
            land = (r["land"].get(b) or [None, None])[1]
            lest = is_est(r["landEst"], b)
            dep = r["rent"].get(b)
            jr = dep[0] / p if dep and dep[1] >= 5 and b not in r["rentEst"] else None
            items.append({"r": r, "p": p, "n": len(a), "land": land, "lest": lest, "jr": jr})
        tops[t] = sorted(items, key=lambda x: -x["p"])
        lands = [x["land"] for x in items if x["land"] and not x["lest"]]
        lands_e = [x["land"] for x in items if x["land"] and x["lest"]]
        ppl = [x["p"] / x["land"] for x in items if x["land"] and not x["lest"]]
        jrs = [x["jr"] for x in items if x["jr"]]
        print(f"| {t} | complexes {len(items)} | land {st.median(lands):.1f}py ({len(lands)}, est {len(lands_e)}) | "
              f"per land py {eok(st.median(ppl))} | jeonse {st.median(jrs):.1%} ({len(jrs)}) |")

    print("\n## 4. top / bottom by 84 m2 median")
    for t in ORDER[:5]:
        print(f"\n{t}")
        for x in tops[t][:5] + [None] + tops[t][-2:]:
            if x is None:
                print("  ...")
                continue
            r = x["r"]
            print(f"| {link(r)} | {r['umd']} | {r['year']} | {r['units']:,} | {eok(x['p'])} | {x['n']} | "
                  f"{(r['sub'] or ['-'])[0]} |")


if __name__ == "__main__":
    main()
