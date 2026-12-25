"""Numbers for the "2022년에 많이 빠진 단지가 더 많이 올랐을까" post.

For every Seoul / Gyeonggi complex (MIN_UNITS+ households) and unit type
(the map's area bands) it takes the median of arm's-length trades (no direct
deals, no cancellations) in three fixed windows:
  PEAK   2021-07-01 .. 2021-12-31  (the 2021 top)
  TROUGH 2022-10-01 .. 2023-03-31  (the 2022-23 bottom)
  NOW    the last six months of contracts in the data
A unit type counts only with at least MIN_N trades in every window.
  drop    = trough / peak - 1
  rebound = now / trough - 1
  vs_peak = now / peak - 1
Reports overall medians, a split by drop bucket (does a deeper fall mean a
bigger rebound, and does it close the gap to the peak?), Spearman rank
correlations, splits by gu, build era and peak price, and lists of large
complexes. A noise check re-runs the bucket split with the trough trades
split in two halves (odd / even by date): one half sets the bucket, the
other half measures the rebound, so trough noise cannot create a fake
"deep fall -> big rebound" pattern.
Duplicate complexes (same gu, dong, households and FAR) keep only the row
with the most trades, as in blog_rebuild30.py.
"""

import json
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
PEAK = ("20210701", "20211231")
TROUGH = ("20221001", "20230331")
NOW = ("20260625", "20261224")  # last six months of contracts in the data
MIN_N = int(sys.argv[1]) if len(sys.argv) > 1 else 3
MIN_UNITS = 100
BIG = 1000
SIDO = {"서울특별시": "서울", "경기도": "경기"}
BUCKETS = [(-1.0, -0.30, "30% 넘게"), (-0.30, -0.20, "20~30%"), (-0.20, -0.10, "10~20%"),
           (-0.10, 0.0, "10% 미만"), (0.0, 9.0, "안 빠짐")]


def clean(r):
    return not r[4] and not r[5]


def band_of(metric, area):
    """Nearest map area band for a trade, None if no band within 2 m2."""
    areas = metric.get("areas", {})
    if not areas:
        return None
    k = min(areas, key=lambda b: abs(areas[b] - area))
    return k if abs(areas[k] - area) <= 2 else None


def within(d, w):
    return w[0] <= d <= w[1]


def spearman(xs, ys):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    mx, my = st.mean(rx), st.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den


def pct(v):
    return f"{v * 100:+.1f}%"


def eok(v):
    return f"{v / 10000:.2f}억"


def bucket(d):
    for lo, hi, lb in BUCKETS:
        if lo <= d < hi:
            return lb
    return BUCKETS[-1][2]


def load():
    cx = [c for c in json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
          if c["sido"] in SIDO]
    metrics = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    by_code = defaultdict(list)
    for c in cx:
        by_code[c["code"]].append(c)
    units = []
    for code, cs in by_code.items():
        path = ROOT / f"web/data/trades/{code}.json"
        if not path.exists():
            continue
        trades = json.loads(path.read_text())["complexes"]
        # duplicate complexes: keep the one with the most trades per group
        groups = defaultdict(list)
        for c in cs:
            m = metrics.get(c["key"], {})
            hh = m.get("units") or 0
            if hh < MIN_UNITS:
                continue
            rows = [r for r in trades.get(str(c["id"]), []) if clean(r)]
            groups[(c["sgg"], c["umd"], hh, round(m.get("far") or 0, 1))].append((len(rows), c, m, rows))
        for g in groups.values():
            _n, c, m, rows = max(g, key=lambda t: t[0])
            per = defaultdict(lambda: ([], [], []))
            for r in rows:
                b = band_of(m, r[1])
                if b is None:
                    continue
                for i, w in enumerate((PEAK, TROUGH, NOW)):
                    if within(r[0], w):
                        per[b][i].append((r[0], r[3]))
            for b, (p, t, n) in per.items():
                if min(len(p), len(t), len(n)) < MIN_N:
                    continue
                mp, mt, mn = (st.median(v for _d, v in x) for x in (p, t, n))
                ts = sorted(t)
                units.append({
                    "key": c["key"], "name": c["nm"], "sido": SIDO[c["sido"]],
                    "gu": c["sgg"], "umd": c["umd"], "band": b, "area": m["areas"][b], "hh": m["units"],
                    "built": int(m["occ"][:4]) if m.get("occ") else c.get("by"),
                    "np": len(p), "nt": len(t), "nn": len(n), "mp": mp, "mt": mt, "mn": mn,
                    "drop": mt / mp - 1, "reb": mn / mt - 1, "vs": mn / mp - 1,
                    "t_odd": [v for _d, v in ts[0::2]], "t_even": [v for _d, v in ts[1::2]],
                })
    return units


def summary(us, label):
    print(f"\n[{label}] unit types {len(us)} in {len({u['key'] for u in us})} complexes; "
          f"trades peak {sum(u['np'] for u in us):,} trough {sum(u['nt'] for u in us):,} now {sum(u['nn'] for u in us):,}")
    print(f"  median drop {pct(st.median(u['drop'] for u in us))}, rebound {pct(st.median(u['reb'] for u in us))}, "
          f"now vs peak {pct(st.median(u['vs'] for u in us))}, above peak {sum(u['vs'] >= 0 for u in us) / len(us) * 100:.0f}%")
    print(f"  spearman(drop, rebound) {spearman([u['drop'] for u in us], [u['reb'] for u in us]):+.2f}; "
          f"spearman(drop, now vs peak) {spearman([u['drop'] for u in us], [u['vs'] for u in us]):+.2f}")


def bucket_table(sets):
    print("\n| 2022년 낙폭 | " + " | ".join(f"{lb} 평형 | {lb} 바닥 대비 | {lb} 고점 대비 | {lb} 고점 회복" for lb, _ in sets)
          + " |\n|---|" + "---:|" * (4 * len(sets)))
    for _lo, _hi, b in BUCKETS:
        cells = []
        for _lb, us in sets:
            g = [u for u in us if bucket(u["drop"]) == b]
            if len(g) < 10:
                cells += ["-"] * 4
                continue
            cells += [f"{len(g):,}", pct(st.median(u['reb'] for u in g)), pct(st.median(u['vs'] for u in g)),
                      f"{sum(u['vs'] >= 0 for u in g) / len(g) * 100:.0f}%"]
        print(f"| {b} | " + " | ".join(cells) + " |")


def noise_check(us, label):
    """Bucket by one half of the trough trades, measure rebound from the other."""
    rows = []
    for u in us:
        if len(u["t_odd"]) < 2 or len(u["t_even"]) < 2:
            continue
        a, b = st.median(u["t_odd"]), st.median(u["t_even"])
        rows.append((a / u["mp"] - 1, u["mn"] / b - 1, u["vs"]))
    print(f"\n[{label}] noise check (split trough halves), n={len(rows)}; "
          f"spearman(drop_A, rebound_B) {spearman([r[0] for r in rows], [r[1] for r in rows]):+.2f}")
    for _lo, _hi, bl in BUCKETS:
        g = [r for r in rows if bucket(r[0]) == bl]
        if len(g) >= 10:
            print(f"  {bl}: n={len(g)} rebound_B {pct(st.median(r[1] for r in g))} vs peak {pct(st.median(r[2] for r in g))}")


def by_group(us, keyf, order=None, min_n=20):
    g = defaultdict(list)
    for u in us:
        k = keyf(u)
        if k:
            g[k].append(u)
    keys = order or sorted(g, key=lambda k: st.median(u["drop"] for u in g[k]))
    print("\n| 구분 | 평형 | 2022년 낙폭 | 바닥 대비 | 고점 대비 | 고점 회복 |\n|---|---:|---:|---:|---:|---:|")
    for k in keys:
        x = g.get(k, [])
        if len(x) < min_n:
            continue
        print(f"| {k} | {len(x):,} | {pct(st.median(u['drop'] for u in x))} | {pct(st.median(u['reb'] for u in x))} "
              f"| {pct(st.median(u['vs'] for u in x))} | {sum(u['vs'] >= 0 for u in x) / len(x) * 100:.0f}% |")


def complex_list(us, title, sel, sort, limit=12):
    print(f"\n{title}\n| 단지 | 구·동 | 전용 | 세대수 | 2021 하반기 | 2022~23 바닥 | 최근 6개월 | 낙폭 | 고점 대비 |"
          "\n|---|---|---:|---:|---:|---:|---:|---:|---:|")
    seen = set()
    for u in sorted(filter(sel, us), key=sort):
        if u["key"] in seen:
            continue
        seen.add(u["key"])
        link = f"[{u['name']}]({SITE}#k={quote(u['key'], safe='')})"
        print(f"| {link} | {u['gu']} {u['umd']} | {u['area']:.0f}㎡ | {u['hh']:,} | {eok(u['mp'])} ({u['np']}) "
              f"| {eok(u['mt'])} ({u['nt']}) | {eok(u['mn'])} ({u['nn']}) | {pct(u['drop'])} | {pct(u['vs'])} |")
        if len(seen) >= limit:
            break


def city(u):
    """Gyeonggi city name, folding the gu of large cities into the city."""
    m = re.match(r"(.+?시)", u["gu"])
    return m.group(1) if m else u["gu"]


def within_area(us, label, keyf, min_n=8):
    """Compare each unit type with the median of its own gu / city: did the
    ones that fell more than their neighbours bounce back more?"""
    g = defaultdict(list)
    for u in us:
        g[keyf(u)].append(u)
    rows = []
    for x in g.values():
        if len(x) < min_n:
            continue
        md, mv, mr = (st.median(u[k] for u in x) for k in ("drop", "vs", "reb"))
        rows += [(u["drop"] - md, u["vs"] - mv, u["reb"] - mr) for u in x]
    print(f"\n[{label}] within gu/city (areas with {min_n}+ types), n={len(rows)}; "
          f"spearman(rel drop, rel vs peak) {spearman([r[0] for r in rows], [r[1] for r in rows]):+.2f}")
    print("| 같은 구·시 안에서 | 평형 | 낙폭 차이 | 바닥 대비 차이 | 고점 대비 차이 |\n|---|---:|---:|---:|---:|")
    for lo, hi, lb in ((-9, -0.05, "이웃보다 5%p 넘게 더 빠짐"), (-0.05, 0.05, "이웃과 비슷 (±5%p)"),
                       (0.05, 9, "이웃보다 5%p 넘게 덜 빠짐")):
        x = [r for r in rows if lo <= r[0] < hi]
        print(f"| {lb} | {len(x):,} | {st.median(r[0] for r in x) * 100:+.1f}%p | {st.median(r[2] for r in x) * 100:+.1f}%p "
              f"| {st.median(r[1] for r in x) * 100:+.1f}%p |")


def main():
    units = load()
    seoul = [u for u in units if u["sido"] == "서울"]
    gg = [u for u in units if u["sido"] == "경기"]
    print(f"MIN_N={MIN_N}, windows peak {PEAK}, trough {TROUGH}, now {NOW}")
    summary(seoul, "서울")
    summary(gg, "경기")
    bucket_table([("서울", seoul), ("경기", gg)])
    noise_check(seoul, "서울")
    noise_check(gg, "경기")

    print("\n서울 구별")
    by_group(seoul, lambda u: u["gu"], min_n=10)
    print("\n경기 시별 (구 단위 시는 시로 묶음)")
    by_group(gg, city)
    for lb, us in (("서울", seoul), ("경기", gg)):
        within_area(us, lb, (lambda u: u["gu"]) if lb == "서울" else city)

    def era(u):
        y = u["built"]
        if not y:
            return None
        return "1989년 이전" if y < 1990 else "1990년대" if y < 2000 else "2000년대" if y < 2010 else "2010~2017년" if y < 2018 else None
    for lb, us in (("서울", seoul), ("경기", gg)):
        print(f"\n{lb} 준공 연도별")
        by_group(us, era, ["1989년 이전", "1990년대", "2000년대", "2010~2017년"])
        tiers = [(0, 50000, "5억 미만"), (50000, 100000, "5~10억"), (100000, 200000, "10~20억"), (200000, 10**9, "20억 이상")]
        print(f"\n{lb} 2021 하반기 가격대별")
        by_group(us, lambda u: next(t for lo, hi, t in tiers if lo <= u["mp"] < hi), [t for *_x, t in tiers])

    big_s = [u for u in seoul if u["hh"] >= BIG and min(u["np"], u["nt"], u["nn"]) >= 5]
    complex_list(big_s, "서울 1,000세대+ 20% 넘게 빠졌다가 고점을 넘은 곳 (지금 고점 대비 높은 순)",
                 lambda u: u["drop"] <= -0.20 and u["vs"] >= 0, lambda u: -u["vs"])
    complex_list(big_s, "서울 1,000세대+ 20% 넘게 빠졌고 아직 고점 아래인 곳 (고점 대비 낮은 순)",
                 lambda u: u["drop"] <= -0.20 and u["vs"] < 0, lambda u: u["vs"])
    big_g = [u for u in gg if u["hh"] >= BIG and min(u["np"], u["nt"], u["nn"]) >= 5]
    complex_list(big_g, "경기 1,000세대+ 30% 넘게 빠졌고 아직 고점 아래인 곳",
                 lambda u: u["drop"] <= -0.30 and u["vs"] < 0, lambda u: u["vs"])
    complex_list(big_g, "경기 1,000세대+ 20% 넘게 빠졌다가 고점을 넘은 곳",
                 lambda u: u["drop"] <= -0.20 and u["vs"] >= 0, lambda u: -u["vs"])
    print(f"\nbig seoul types {len(big_s)}, big gg types {len(big_g)}")


if __name__ == "__main__":
    main()
