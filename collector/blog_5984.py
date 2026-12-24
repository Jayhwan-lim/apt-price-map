"""Numbers for the "same money: 59 m2 vs 84 m2" post.

Question: in Seoul, a 59 m2 unit and an 84 m2 unit that sold for the same
price in 2016 -- which one went up more by now?

Unit types (map-metrics area bands):
  59 type: exclusive area 55-62 m2
  84 type: exclusive area 83-86 m2
For each Seoul complex and each of these types with at least MIN_N
arm's-length trades (direct and cancelled excluded) in calendar 2016 and at
least MIN_N in the last 12 months (NOW_FROM..NOW_TO, contract date), we take
the 2016 median and the recent median.

Comparisons:
  1. By 2016 price band (0.5억 wide): median multiple (now / 2016) of 59
     types vs 84 types in the same band. Pooled difference = median over
     bands of (59 multiple - 84 multiple), weighted by the smaller count.
  2. Same, restricted to complexes completed 2000 or later (removes most of
     the reconstruction-expectation effect that small old units carry).
  3. Same complex: complexes with both types; ratio p59 / p84 in 2016 and
     now (how much of the 84 price a 59 costs).
  4. Named pairs: for a few 2016 prices, a 59 and an 84 that were within
     2% of each other in 2016 (both types with 5+ trades in each period).

Duplicate records (same gu, dong, households and FAR under two names) are
merged, keeping the record with more recent trades.
Prints the markdown tables the post uses.
"""

import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
MIN_N = 3
BASE_YEAR = "2016"
NOW_FROM, NOW_TO = "20251222", "20261221"
TYPES = {"59": (55.0, 62.0), "84": (83.0, 86.0)}
BAND = 5000  # 0.5억 in 10k KRW


def eok(v, d=2):
    return f"{v / 10000:.{d}f}억"


def short(nm):
    nm = re.sub(r"\(\d+~\d+동\)", "", nm)
    return re.sub(r"\s*BL[\d-]+$", "", nm).strip()


def link(r):
    return f"[{short(r['nm'])}]({SITE}#k={quote(r['key'], safe='')})"


def type_of(area):
    for t, (lo, hi) in TYPES.items():
        if lo <= area <= hi:
            return t
    return None


def build():
    cxs = [c for c in json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
           if c["sido"] == "서울특별시"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    trades, rows = {}, []
    for c in cxs:
        m = met.get(c["key"]) or {}
        if "토지임대부" in c["nm"]:
            continue
        if c["code"] not in trades:
            trades[c["code"]] = json.loads(
                (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
        old, now = defaultdict(list), defaultdict(list)
        n12 = 0
        for r in trades[c["code"]].get(str(c["id"]), []):
            if r[4] or r[5] or not r[3] or not r[1]:
                continue
            t = type_of(r[1])
            if r[0][:4] == BASE_YEAR and t:
                old[t].append(r[3])
            elif NOW_FROM <= r[0] <= NOW_TO:
                n12 += 1
                if t:
                    now[t].append(r[3])
        occ = str(m.get("occ") or c.get("by") or "")
        for t in TYPES:
            if len(old[t]) >= MIN_N and len(now[t]) >= MIN_N:
                p0, p1 = st.median(old[t]), st.median(now[t])
                rows.append({
                    "key": c["key"], "nm": c["nm"], "gu": c["sgg"], "umd": c["umd"],
                    "units": m.get("units"), "far": m.get("far"), "occ": occ,
                    "yr": int(occ[:4]) if occ[:4].isdigit() else None,
                    "t": t, "p0": p0, "p1": p1, "n0": len(old[t]), "n1": len(now[t]),
                    "x": p1 / p0, "n12": n12, "sub": (m.get("sub") or [None])[0],
                })
    # merge duplicate complex records (per type)
    groups = defaultdict(list)
    for r in rows:
        sig = ((r["gu"], r["umd"], r["units"], round(r["far"] or 0, 1), r["t"])
               if r["units"] else (r["key"], r["t"]))
        groups[sig].append(r)
    out = [max(g, key=lambda r: (r["n12"], r["n0"])) for g in groups.values()]
    return out, len(rows) - len(out)


def band_table(rows, title, lo=30000, hi=90000):
    print(f"\n## {title}")
    print("| 2016년 가격 | 59㎡ 단지 | 59㎡ 지금 | 59㎡ 배수 | 84㎡ 단지 | 84㎡ 지금 | 84㎡ 배수 | 차이 |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    diffs = []
    for b in range(lo, hi, BAND):
        g = {t: [r for r in rows if r["t"] == t and b <= r["p0"] < b + BAND] for t in TYPES}
        if len(g["59"]) < 5 or len(g["84"]) < 5:
            continue
        x59, x84 = st.median(r["x"] for r in g["59"]), st.median(r["x"] for r in g["84"])
        diffs.append((x59 - x84, min(len(g["59"]), len(g["84"]))))
        print(f"| {b / 1e4:.1f}~{(b + BAND) / 1e4:.1f}억 | {len(g['59'])} | "
              f"{eok(st.median(r['p1'] for r in g['59']))} | {x59:.2f}배 | {len(g['84'])} | "
              f"{eok(st.median(r['p1'] for r in g['84']))} | {x84:.2f}배 | {(x59 / x84 - 1):+.1%} |")
    w = sum(n for _, n in diffs)
    print(f"weighted mean diff in multiple: {sum(d * n for d, n in diffs) / w:+.3f} over {len(diffs)} bands,"
          f" 59 ahead in {sum(d > 0 for d, _ in diffs)}/{len(diffs)}")


def main():
    rows, merged = build()
    print(f"rows {len(rows)} (merged {merged}); 59 {sum(r['t'] == '59' for r in rows)}, "
          f"84 {sum(r['t'] == '84' for r in rows)}; trades 2016 {sum(r['n0'] for r in rows):,}, "
          f"now {sum(r['n1'] for r in rows):,}")
    for t in TYPES:
        g = [r for r in rows if r["t"] == t]
        print(t, "2016 median", eok(st.median(r["p0"] for r in g)), "now", eok(st.median(r["p1"] for r in g)),
              f"x{st.median(r['x'] for r in g):.2f}",
              "built<1990", sum((r['yr'] or 0) < 1990 for r in g),
              "median yr", st.median(r["yr"] for r in g if r["yr"]))

    band_table(rows, "all Seoul, by 2016 band")
    new = [r for r in rows if r["yr"] and r["yr"] >= 2000]
    band_table(new, "completed 2000+, by 2016 band")
    mid = [r for r in rows if r["yr"] and 2000 <= r["yr"] <= 2012]
    band_table(mid, "completed 2000-2012, by 2016 band")

    # where are 59s and 84s at the same price? gu mix in 5.0-6.0억
    print("\n## gu mix, 2016 5.0~6.0억")
    for t in TYPES:
        g = [r for r in rows if r["t"] == t and 50000 <= r["p0"] < 60000]
        cnt = defaultdict(int)
        for r in g:
            cnt[r["gu"]] += 1
        print(t, len(g), sorted(cnt.items(), key=lambda kv: -kv[1])[:6],
              "median yr", st.median(r["yr"] for r in g if r["yr"]))

    # same complex
    by = defaultdict(dict)
    for r in rows:
        by[r["key"]][r["t"]] = r
    both = [v for v in by.values() if len(v) == 2]
    r0 = [v["59"]["p0"] / v["84"]["p0"] for v in both]
    r1 = [v["59"]["p1"] / v["84"]["p1"] for v in both]
    print(f"\n## same complex: {len(both)}  59/84 2016 {st.median(r0):.1%}  now {st.median(r1):.1%}")
    print(f"59 rose more in {sum(b > a for a, b in zip(r0, r1))} of {len(both)}")
    print("| 준공 | 단지 | 59/84 (2016) | 59/84 (지금) | 59㎡ 배수 | 84㎡ 배수 |")
    print("|---|---:|---:|---:|---:|---:|")
    for nm, lo, hi in (("1999년 이전", 0, 2000), ("2000~2009년", 2000, 2010), ("2010년 이후", 2010, 2100)):
        g = [v for v in both if v["59"]["yr"] and lo <= v["59"]["yr"] < hi]
        if not g:
            continue
        print(f"| {nm} | {len(g)} | {st.median(v['59']['p0'] / v['84']['p0'] for v in g):.1%} | "
              f"{st.median(v['59']['p1'] / v['84']['p1'] for v in g):.1%} | "
              f"{st.median(v['59']['x'] for v in g):.2f}배 | {st.median(v['84']['x'] for v in g):.2f}배 |")
    print("by price tier of the 84 now:")
    for nm, lo, hi in (("84 now <10억", 0, 1e5), ("10~15억", 1e5, 1.5e5), ("15~20억", 1.5e5, 2e5), ("20억+", 2e5, 1e9)):
        g = [v for v in both if lo <= v["84"]["p1"] < hi]
        if g:
            print(f"| {nm} | {len(g)} | {st.median(v['59']['p0'] / v['84']['p0'] for v in g):.1%} | "
                  f"{st.median(v['59']['p1'] / v['84']['p1'] for v in g):.1%} | "
                  f"{st.median(v['59']['x'] for v in g):.2f}배 | {st.median(v['84']['x'] for v in g):.2f}배 |")

    # named pairs: 59 and 84 at near-identical 2016 prices, both 5+ trades
    print("\n## pairs")
    good = [r for r in rows if r["n0"] >= 5 and r["n1"] >= 5 and r["yr"] and r["yr"] >= 2000]
    s59 = [r for r in good if r["t"] == "59"]
    s84 = [r for r in good if r["t"] == "84"]
    for target in (40000, 50000, 60000, 70000):
        c59 = sorted(s59, key=lambda r: abs(r["p0"] - target))[:12]
        c84 = sorted(s84, key=lambda r: abs(r["p0"] - target))[:12]
        print(f"-- around {eok(target)}")
        for r in c59 + c84:
            print(f"  {r['t']} {short(r['nm'])} {r['gu']} {r['umd']} {r['yr']} {eok(r['p0'])}({r['n0']}) -> "
                  f"{eok(r['p1'])}({r['n1']}) x{r['x']:.2f} sub={r['sub']} key={r['key']}")



def eok_bands():
    """1억-wide 2016 bands with spread and overlap, for the headline table."""
    rows, _ = build()
    print("\n## 1억 bands")
    print("| 2016년 가격 | 59㎡ 단지 | 59㎡ 지금 | 59㎡ 배수 (중간 50%) | 84㎡ 단지 | 84㎡ 지금 | 84㎡ 배수 (중간 50%) | 59가 84 중앙값보다 비싼 비율 |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for b in range(30000, 80000, 10000):
        g = {t: [r for r in rows if r["t"] == t and b <= r["p0"] < b + 10000] for t in TYPES}
        q = {t: st.quantiles([r["x"] for r in g[t]], n=4) for t in TYPES}
        m84 = st.median(r["p1"] for r in g["84"])
        print(f"| {b // 10000}억대 | {len(g['59'])} | {eok(st.median(r['p1'] for r in g['59']))} | "
              f"{st.median(r['x'] for r in g['59']):.2f}배 ({q['59'][0]:.2f}~{q['59'][2]:.2f}) | {len(g['84'])} | "
              f"{eok(m84)} | {st.median(r['x'] for r in g['84']):.2f}배 ({q['84'][0]:.2f}~{q['84'][2]:.2f}) | "
              f"{sum(r['p1'] > m84 for r in g['59']) / len(g['59']):.0%} |")
        for t in TYPES:
            yrs = [r["yr"] for r in g[t] if r["yr"]]
            sub = sum(r["sub"] in ("5분이내", "5~10분이내") for r in g[t]) / len(g[t])
            print(f"    {t}: median yr {st.median(yrs)}, within 10min {sub:.0%}, "
                  f"median units {st.median(r['units'] or 0 for r in g[t])}")


if __name__ == "__main__":
    main()
    eok_bands()
