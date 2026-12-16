"""Numbers for the "과천 주공 재건축 20년" post (2026-12-16).

Gwacheon (code 41290) is almost entirely the 1980s 주공 estate and what was
rebuilt on it, so it can be read as three generations side by side:

  1st round rebuilds (2007-08): 래미안에코팰리스, 래미안슈르
  2nd round rebuilds (2018-22): 래미안센트럴스위트, 과천푸르지오써밋,
      과천센트럴파크푸르지오써밋, 과천위버필드, 과천자이
  지식정보타운 new towns (2020-24, 갈현동)
  주공 still waiting / in progress: 4, 5, 8, 9, 10

Data quirks handled here:
- 래미안슈르 is split over two records (원문동 3,143 households and a
  별양동 244 record); trades of both are pooled.
- Old 주공 records that now carry the rebuilt complex's register values
  (households, occupancy) are pre-demolition trades only; they are used for
  "before" prices, never for current figures. Their land values are
  estimates (landEst) and not used.

Price measure: median arm's-length price (direct and cancelled trades
excluded). 84 m2 = exclusive 84-85.99 m2. "Last 12 months" = contracts from
WIN_START to the latest trade in the file. Benchmarks use the same-complex
chained per-pyeong index of blog_jamsil5.py (units 75-90 m2, >= 3 trades a
year per complex, duplicates merged).
Prints the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
PY = 3.3058
A84 = (84.0, 86.0)
ABENCH = (75, 90)
MIN_C = 3
GW = "41290"

ROUND1 = ["41290|중앙동|71", "41290|원문동|4"]            # 에코팰리스, 슈르
SHUR_EXTRA = "41290|별양동|17"                               # 슈르 split record
ROUND2 = ["41290|별양동|3#41290-364", "41290|중앙동|101", "41290|부림동|96",
          "41290|원문동|10", "41290|별양동|93"]
# old 주공 record -> rebuilt complex (matched by carried-over register values
# or the well-known rebuild; 주공2 원문동 -> 위버필드)
BEFORE = {"41290|중앙동|37": "41290|중앙동|101",           # 주공1 -> 푸르지오써밋
          "41290|원문동|2": "41290|원문동|10",              # 주공2 -> 위버필드
          "41290|별양동|52": "41290|별양동|93",             # 주공6 -> 자이
          "41290|별양동|3#41290-15": "41290|별양동|3#41290-364"}  # 주공7-1 -> 센트럴스위트
WAITING = ["41290|별양동|7", "41290|별양동|6", "41290|부림동|41#41290-19",
           "41290|부림동|41#41290-20", "41290|중앙동|65"]   # 주공4,5,8,9,10


def clean(r):
    return not r[4] and not r[5] and r[1]


def eok(v):
    return f"{v / 10000:.1f}억"


def link(c, nm=None):
    return f"[{nm or c['nm']}]({SITE}#k={quote(c['key'], safe='')})"


CACHE = {}


def trades(c):
    if c["code"] not in CACHE:
        CACHE[c["code"]] = json.loads(
            (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
    return [r for r in CACHE[c["code"]].get(str(c["id"]), []) if clean(r)]


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    return {c["key"]: c for c in cxs}, cxs, met


def rows84(by, keys, since=None, until=None):
    out = []
    for k in keys:
        out += [r for r in trades(by[k]) if A84[0] <= r[1] < A84[1]
                and (since is None or r[0] >= since) and (until is None or r[0] <= until)]
    return out


def chain(cxs, met, sel, y0, y1):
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
        for r in trades(c):
            if ABENCH[0] <= r[1] <= ABENCH[1]:
                yr[int(r[0][:4])].append(r[3] / r[1] * PY)
        per.append({y: st.median(v) for y, v in yr.items() if len(v) >= MIN_C})
    idx, out = 1.0, {y0: 1.0}
    for y in range(y0 + 1, y1 + 1):
        rs = [p[y] / p[y - 1] for p in per if y in p and y - 1 in p]
        idx *= st.median(rs)
        out[y] = (idx, len(rs))
    return out


def main():
    by, cxs, met = load()
    last = max(r[0] for c in cxs if c["code"] == GW for r in trades(c))
    win = str(int(last[:4]) - 1) + last[4:]          # one year back
    win = str(int(win) + 1)
    print("latest trade", last, "window from", win)

    print("\n## now: 84m2 last 12 months per complex")
    groups = [("1차 재건축", ROUND1), ("2차 재건축", ROUND2),
              ("지식정보타운", [c["key"] for c in cxs if c["code"] == GW
                              and c["umd"] == "갈현동" and (c.get("by") or 0) >= 2020])]
    for g, keys in groups:
        pool = []
        for k in keys:
            ks = [k, SHUR_EXTRA] if k == "41290|원문동|4" else [k]
            rs = rows84(by, ks, since=win)
            pool += rs
            m = met.get(k, {})
            rent = (m.get("rent") or {}).get("84")
            land = (m.get("land") or {}).get("84")
            med = st.median(r[3] for r in rs) if rs else None
            print(f"{g} | {link(by[k])} | {by[k]['by']} | {m.get('units')} | "
                  f"{eok(med) if med else '-'} ({len(rs)}) | "
                  f"jeonse {eok(rent[0]) if rent else '-'} n{rent[1] if rent else 0} "
                  f"{(rent[0] / med if rent and med else 0):.0%} | "
                  f"land {land} est={m.get('landEst')} | sub {m.get('sub')} | far {m.get('far')}")
        if pool:
            print(f"   {g} pooled {eok(st.median(r[3] for r in pool))} n={len(pool)}")

    print("\n## yearly 84m2 median, round1 (pooled) and round2 (pooled)")
    for y in range(2008, 2027):
        r1 = [r[3] for r in rows84(by, ROUND1 + [SHUR_EXTRA]) if r[0][:4] == str(y)]
        r2 = [r[3] for r in rows84(by, ROUND2) if r[0][:4] == str(y)]
        print(y, f"r1 {eok(st.median(r1))} ({len(r1)})" if r1 else "r1 -",
              f"r2 {eok(st.median(r2))} ({len(r2)})" if r2 else "r2 -")

    print("\n## before (old 주공, biggest unit) vs after (rebuilt 84m2 last 12m)")
    for old, new in BEFORE.items():
        o, n = by[old], by[new]
        yr = defaultdict(list)
        for r in trades(o):
            yr[(r[0][:4], round(r[1]))].append(r[3])
        lastyr = max(r[0] for r in trades(o))
        print(o["nm"], o["umd"], "last trade", lastyr)
        for (y, a), v in sorted(yr.items()):
            if y >= "2013" and len(v) >= 3:
                print(f"   {y} {a}㎡ {eok(st.median(v))} ({len(v)})")
        rs = rows84(by, [new], since=win)
        print("   ->", n["nm"], eok(st.median(r[3] for r in rs)), len(rs))

    print("\n## waiting 주공: last 12 months by unit")
    for k in WAITING:
        c, m = by[k], met.get(k, {})
        u = defaultdict(list)
        for r in trades(c):
            if r[0] >= win:
                u[round(r[1])].append(r[3])
        yrs = defaultdict(int)
        for r in trades(c):
            yrs[r[0][:4]] += 1
        print(link(c), c["umd"], m.get("units"), m.get("far"), m.get("sub"),
              {a: f"{eok(st.median(v))}({len(v)})" for a, v in sorted(u.items())},
              dict(sorted(yrs.items())[-5:]))

    print("\n## chained index (per pyeong, 75-90 m2)")
    sels = {
        "gwacheon": lambda c: c["code"] == GW,
        "gangnam3": lambda c: c["sgg"] in ("강남구", "서초구", "송파구") and c["sido"].startswith("서울"),
        "seoul": lambda c: c["sido"].startswith("서울"),
        "bundang": lambda c: c["code"] == "41135",
        "gyeonggi": lambda c: c["sido"].startswith("경기"),
    }
    for nm, sel in sels.items():
        ix = chain(cxs, met, sel, 2013, 2026)
        print(nm, " ".join(f"{y}:{v[0]:.2f}/{v[1]}" for y, v in ix.items() if y > 2013))
        for a in (2016, 2019, 2021):
            base = 1.0 if a == 2013 else ix[a][0]
            print(f"   {a}->2026 x{ix[2026][0] / base:.2f}")

    print("\n## where 2nd-round Gwacheon sits: 2016-2023 built 84m2, last 12m, by gu")
    pergu = defaultdict(list)
    for c in cxs:
        if not (2016 <= (c.get("by") or 0) <= 2023):
            continue
        if not (c["sido"].startswith("서울") or c["code"] in (GW, "41135")):
            continue
        for r in trades(c):
            if A84[0] <= r[1] < A84[1] and r[0] >= win:
                pergu[c["sgg"] or c["code"]].append(r[3])
    ranked = sorted(((st.median(v), g, len(v)) for g, v in pergu.items() if len(v) >= 30),
                    reverse=True)
    for i, (m_, g, n) in enumerate(ranked, 1):
        print(i, g, eok(m_), n)




def extra():
    """Monthly trade counts around the Oct 2025 permit designation, the
    round2/round1 gap by year, and 2025 calendar-year medians of the 주공
    complexes still waiting (2026 has too few trades)."""
    by, cxs, met = load()
    gw = [c for c in cxs if c["code"] == GW]
    cnt = defaultdict(int)
    for c in gw:
        for r in trades(c):
            cnt[r[0][:6]] += 1
    print("\n## monthly arm's-length trades, all Gwacheon")
    for ym in sorted(cnt):
        if ym >= "202501":
            print(ym, cnt[ym])
    a = sum(v for k, v in cnt.items() if "202411" <= k <= "202510")
    b = sum(v for k, v in cnt.items() if "202511" <= k <= "202610")
    print(f"Nov24-Oct25 {a}  Nov25-Oct26 {b}  change {b / a - 1:+.0%}")

    print("\n## round2 / round1 84m2 gap")
    for y in range(2019, 2027):
        r1 = [r[3] for r in rows84(by, ROUND1 + [SHUR_EXTRA]) if r[0][:4] == str(y)]
        r2 = [r[3] for r in rows84(by, ROUND2) if r[0][:4] == str(y)]
        if len(r2) >= 10:
            print(y, f"{st.median(r2) / st.median(r1) - 1:+.1%}")

    print("\n## waiting 주공, 2025 calendar year by unit (n>=3)")
    for k in WAITING:
        c, m = by[k], met.get(k, {})
        u = defaultdict(list)
        for r in trades(c):
            if r[0][:4] == "2025":
                u[round(r[1])].append(r[3])
        print(c["nm"], c["umd"], {a: f"{eok(st.median(v))}({len(v)}) land≈{(m.get('land') or {}).get(str(a))}"
                                  for a, v in sorted(u.items()) if len(v) >= 3})

    print("\n## round1 yearly 84 growth")
    r = {y: st.median([x[3] for x in rows84(by, ROUND1 + [SHUR_EXTRA]) if x[0][:4] == str(y)])
         for y in (2012, 2016, 2021, 2026)}
    print({y: eok(v) for y, v in r.items()}, "2016->2026", round(r[2026] / r[2016], 2),
          "2012->2026", round(r[2026] / r[2012], 2))


if __name__ == "__main__":
    main()
    extra()
