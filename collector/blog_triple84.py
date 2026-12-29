"""Numbers for the "신축·대단지·역세권 다 갖춘 서울 84㎡" post.

For every Seoul complex with at least MIN_N arm's-length trades (direct and
cancelled trades excluded) of 83-86 m2 exclusive area in the last 12
months (W12), takes the median price and checks three traits:
  - new:     completed (use approval, map field occ; falls back to the
             build year) in NEW_FROM or later,
  - big:     BIG_UNITS or more households,
  - station: straight-line distance to the nearest subway station
             (Kakao Local, data/facts/subway.json) of at most STATION_M,
             i.e. about 10 minutes at 70 m a minute, the same scale as the
             station-premium post.
Mixed-use towers (FAR above MIXED_FAR) are left out. Complexes recorded
twice under different names (same gu, dong, households and FAR, e.g. one
complex split into 1-4단지 records) are merged and their trades pooled.

Reports the price-band mix of the three traits, the median price of each
trait combination, the full list of complexes with all three, and the
cheapest complex for each pair of traits.
Prints the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict, Counter
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W12 = ("20251229", "20261229")  # contract dates, last 12 months
AREA = (83, 86)
MIN_N = 5
NEW_FROM = 2016
BIG_UNITS = 1000
STATION_M = 700
MIXED_FAR = 500
BANDS = [(0, 10), (10, 12), (12, 15), (15, 20), (20, 25), (25, 999)]


def clean(r):
    return not r[4] and not r[5]


def eok(v):
    return f"{v / 10000:.2f}억"


def link(r):
    return f"[{r['nm']}]({SITE}#k={quote(r['key'], safe='')})"


def load():
    cxs = [c for c in json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
           if c["sido"] == "서울특별시"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    near = json.loads((ROOT / "data/facts/subway.json").read_text())
    trades, rows = {}, []
    for c in cxs:
        m = met.get(c["key"], {})
        if m.get("far") and m["far"] > MIXED_FAR:
            continue
        if c["code"] not in trades:
            trades[c["code"]] = json.loads(
                (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
        p, p21 = [], []
        for r in trades[c["code"]].get(str(c["id"]), []):
            if clean(r) and r[1] and AREA[0] <= r[1] <= AREA[1]:
                if W12[0] <= r[0] < W12[1]:
                    p.append(r[3])
                elif r[0][:4] == "2021":
                    p21.append(r[3])
        occ = m.get("occ") or ""
        year = int(occ[:4]) if occ[:4].isdigit() else c.get("by")
        st_name, dist, _ = near.get(c["key"], [None, None, None])
        rows.append({
            "key": c["key"], "nm": c["nm"], "sgg": c["sgg"], "umd": c["umd"],
            "units": m.get("units") or 0, "far": m.get("far"), "year": year,
            "dist": dist, "station": (st_name or "").split(" ")[0], "p": p, "p21": p21,
        })
    return dedupe(rows)


def dedupe(rows):
    groups = defaultdict(list)
    for r in rows:
        if r["units"] and r["far"]:
            groups[(r["sgg"], r["umd"], r["units"], round(r["far"], 1))].append(r)
        else:
            groups[r["key"]].append(r)
    out = []
    for g in groups.values():
        keep = dict(max(g, key=lambda r: len(r["p"])))
        if len(g) > 1:
            keep["p"] = [v for r in g for v in r["p"]]
            keep["p21"] = [v for r in g for v in r["p21"]]
            keep["merged"] = sorted(r["nm"] for r in g)
            # one name for the merged record: the shared prefix before 단지 numbers
            base = keep["nm"].split("(")[0]
            for s in ("1단지", "2단지", "3단지", "4단지"):
                base = base.replace(s, "")
            keep["nm"] = base.strip()
        out.append(keep)
    return out


def traits(r):
    return (bool(r["year"] and r["year"] >= NEW_FROM), r["units"] >= BIG_UNITS,
            r["dist"] is not None and r["dist"] <= STATION_M)


def main():
    rows = [r for r in load() if len(r["p"]) >= MIN_N]
    for r in rows:
        r["med"] = st.median(r["p"])
        r["n"] = len(r["p"])
        r["med21"] = st.median(r["p21"]) if len(r["p21"]) >= 3 else None
        r["new"], r["big"], r["near"] = traits(r)
        r["k"] = r["new"] + r["big"] + r["near"]
    merged = [r for r in rows if r.get("merged")]
    all_med = st.median([r["med"] for r in rows])
    print(f"window {W12}, complexes {len(rows)}, trades {sum(r['n'] for r in rows)}, "
          f"median of complex medians {eok(all_med)}")
    for r in merged:
        print("merged:", r["nm"], r["merged"])

    print("\n| 84㎡ 중앙값 | 단지 | 신축 | 대단지 | 역 10분 | 셋 다 | 둘 이상 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for lo, hi in BANDS:
        g = [r for r in rows if lo * 1e4 <= r["med"] < hi * 1e4]
        f = lambda key: f"{sum(1 for r in g if r[key]) / len(g) * 100:.0f}%"
        lab = f"{hi}억 미만" if lo == 0 else f"{lo}억 이상" if hi == 999 else f"{lo}~{hi}억"
        print(f"| {lab} | {len(g)} | {f('new')} | {f('big')} | {f('near')} | "
              f"{sum(1 for r in g if r['k'] == 3)} | {sum(1 for r in g if r['k'] >= 2) / len(g) * 100:.0f}% |")
    print(f"| 전체 | {len(rows)} | {sum(r['new'] for r in rows) / len(rows) * 100:.0f}% | "
          f"{sum(r['big'] for r in rows) / len(rows) * 100:.0f}% | {sum(r['near'] for r in rows) / len(rows) * 100:.0f}% | "
          f"{sum(1 for r in rows if r['k'] == 3)} | {sum(1 for r in rows if r['k'] >= 2) / len(rows) * 100:.0f}% |")

    print("\n| 조합 | 단지 | 84㎡ 중앙값 | 가장 싼 곳 |")
    print("|---|---:|---:|---|")
    names = ("신축", "대단지", "역 10분")
    combos = defaultdict(list)
    for r in rows:
        combos[(r["new"], r["big"], r["near"])].append(r)
    for key in sorted(combos, key=lambda k: (-sum(k), k)):
        g = combos[key]
        lab = "·".join(n for n, on in zip(names, key) if on) or "셋 다 없음"
        cheap = min(g, key=lambda r: r["med"])
        print(f"| {lab} | {len(g)} | {eok(st.median([r['med'] for r in g]))} | "
              f"{cheap['nm']} ({cheap['sgg']}) {eok(cheap['med'])} |")

    tri = sorted((r for r in rows if r["k"] == 3), key=lambda r: r["med"])
    print(f"\ntriple: {len(tri)}, median {eok(st.median([r['med'] for r in tri]))}, "
          f"vs all {eok(all_med)} ({st.median([r['med'] for r in tri]) / all_med - 1:+.0%})")
    for lim in (12, 15, 20):
        g = [r for r in tri if r["med"] < lim * 1e4]
        print(f"under {lim}억: {len(g)}", Counter(r["sgg"] for r in g).most_common())
    print("by gu:", Counter(r["sgg"] for r in tri).most_common())
    # same-complex change since 2021: only complexes already built by 2020
    # and not merged (a merged record can mix an old complex's trades)
    old = [r for r in rows if r["med21"] and r["year"] and r["year"] <= 2020 and not r.get("merged")]
    ch = [r["med"] / r["med21"] - 1 for r in old if r["k"] == 3]
    ch_all = [r["med"] / r["med21"] - 1 for r in old]
    print(f"vs 2021: triple {st.median(ch):+.1%} (n={len(ch)}), all {st.median(ch_all):+.1%} (n={len(ch_all)})")
    for lo, hi in BANDS[:3]:
        g = [r for r in rows if lo * 1e4 <= r["med"] < hi * 1e4]
        newbig = [r for r in g if r["new"] and r["big"]]
        print(f"band {lo}-{hi}: new&big {len(newbig)}, new {sum(r['new'] for r in g)}")

    print("\n| 단지 | 구·동 | 준공 | 세대수 | 가까운 역 | 84㎡ 중앙값 (건수) |")
    print("|---|---|---:|---:|---|---:|")
    for r in tri:
        print(f"| {link(r)} | {r['sgg']} {r['umd']} | {r['year']} | {r['units']:,} | "
              f"{r['station']} {r['dist']}m | {eok(r['med'])} ({r['n']}) |")

    # cheapest complexes that miss exactly one trait
    for miss, lab in ((2, "역 10분 밖"), (1, "1,000세대 미만"), (0, "2015년 이전 준공")):
        g = sorted((r for r in rows if r["k"] == 2 and not traits(r)[miss]), key=lambda r: r["med"])
        print(f"\nmissing {lab}: {len(g)}, median {eok(st.median([r['med'] for r in g]))}")
        for r in g[:5]:
            print(f"| {link(r)} | {r['sgg']} {r['umd']} | {r['year']} | {r['units']:,} | "
                  f"{r['station']} {r['dist']}m | {eok(r['med'])} ({r['n']}) |")


if __name__ == "__main__":
    main()
