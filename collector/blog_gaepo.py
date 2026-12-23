"""Numbers for the "개포 주공 20년" post (Gaepo-dong reconstruction).

Four Gaepo-dong low-rise public-housing complexes were rebuilt and have
enough resale trades on both sides of reconstruction:
  주공2 -> 래미안블레스티지, 주공3 -> 디에이치아너힐즈,
  시영 -> 개포래미안포레스트, 주공4 -> 개포자이프레지던스.
(주공1 -> 디에이치퍼스티어아이파크 has too few resale trades in the data
after completion and is reported only for the old side.)

Price measure: exclusive-area price per 3.3 m2, median of arm's-length
trades (direct and cancelled excluded) per calendar year; years with fewer
than MIN_N trades are dropped. The chained series uses the old complex up
to its last year with MIN_N trades and the new complex from its first
full year after completion. Last 12 months = W12.

Benchmarks on the same footing:
  - 강남구: per complex yearly median (MIN_C+ trades), then the median
    across complexes (so big complexes do not dominate),
  - 은마 and 개포주공5/6/7단지, which were not rebuilt over the period.
Standing = series / 강남구 benchmark of the same year.

Current table: every 개포동 complex with HH_MIN+ households (or a known
old/new pair member), 84 m2 class (exclusive 83-86 m2) median over W12 with
MIN_84+ trades, plus the all-sizes price per 3.3 m2 over W12 (MIN_P+).
Prints the markdown the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
PY = 3.3058
CODE = "11680"  # Gangnam-gu
W12 = ("20251221", "20261221")
MIN_N = 10  # trades per year for a yearly median
MIN_C = 3  # trades per complex-year for the gu benchmark
MIN_84 = 3
MIN_P = 5
HH_MIN = 300
A84 = (83.0, 86.0)

PAIRS = [  # (old key, new key, completion year-month)
    ("11680|개포동|140", "11680|개포동|1280", "2019.02"),
    ("11680|개포동|138", "11680|개포동|1281", "2019.08"),
    ("11680|개포동|656", "11680|개포동|1282", "2020.09"),
    ("11680|개포동|189", "11680|개포동|1284", "2023.02"),
    ("11680|개포동|141", "11680|개포동|660-4", "2023.11"),
]
STILL = [  # not rebuilt over the period
    "11680|대치동|316",  # 은마
    "11680|개포동|187",  # 개포주공5단지
    "11680|개포동|185#11680-290",  # 개포주공6단지
    "11680|개포동|185#11680-578",  # 개포주공7단지
]


def clean(r):
    return not r[4] and not r[5]


def ppy(r):
    return r[3] / r[1] * PY


def link(key, name):
    return f"[{name}]({SITE}#k={quote(key)})"


def man(v):
    return f"{round(v):,}만"


def main():
    cx = {c["key"]: c for c in json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]}
    metrics = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    trades = json.loads((ROOT / f"web/data/trades/{CODE}.json").read_text())["complexes"]

    def rows(key):
        return [r for r in trades.get(str(cx[key]["id"]), []) if clean(r)]

    def yearly(key):
        y = defaultdict(list)
        for r in rows(key):
            y[r[0][:4]].append(ppy(r))
        return {k: (len(v), st.median(v)) for k, v in y.items() if len(v) >= MIN_N}

    def last12(key, lo=0, hi=999):
        v = [ppy(r) for r in rows(key) if W12[0] <= r[0] < W12[1] and lo <= r[1] < hi]
        return len(v), (st.median(v) if v else None)

    # Gangnam benchmark: median of complex medians per year, and over W12.
    per = defaultdict(list)
    w12 = []
    seen = set()
    for c in cx.values():
        if c["code"] != CODE:
            continue
        m = metrics.get(c["key"], {})
        sig = (c["umd"], m.get("units"), m.get("far"))
        if m.get("units") and sig in seen:  # duplicate record of one complex
            continue
        seen.add(sig)
        y = defaultdict(list)
        cur = []
        for r in trades.get(str(c["id"]), []):
            if clean(r):
                y[r[0][:4]].append(ppy(r))
                if W12[0] <= r[0] < W12[1]:
                    cur.append(ppy(r))
        for k, v in y.items():
            if len(v) >= MIN_C:
                per[k].append(st.median(v))
        if len(cur) >= MIN_C:
            w12.append(st.median(cur))
    gu = {k: st.median(v) for k, v in per.items()}
    gu12 = st.median(w12)
    print(f"강남구 benchmark: {len(w12)} complexes over W12, median {man(gu12)}")
    print("강남구 by year:", {k: round(v) for k, v in sorted(gu.items())})

    # Pair table
    print("\n## pairs")
    print("| 단지 (전→후) | 2006 | 재건축 전 마지막 해 | 신축 첫 해 | 최근 1년 | 2006 대비 |")
    out = []
    for old, new, done in PAIRS:
        yo, yn = yearly(old), yearly(new)
        n12, p12 = last12(new)
        first = min(yo)
        lastold = max(yo)
        first_new = min((k for k in yn if k > done[:4]), default=None)
        r = {
            "old": cx[old]["nm"], "new": cx[new]["nm"], "done": done,
            "p06": yo[first][1], "n06": yo[first][0],
            "lastold": lastold, "plast": yo[lastold][1], "nlast": yo[lastold][0],
            "firstnew": first_new, "pfirst": yn[first_new][1] if first_new else None,
            "n12": n12, "p12": p12,
        }
        r["x"] = p12 / r["p06"] if p12 and n12 >= MIN_N else None
        r["s06"] = r["p06"] / gu[first]
        r["slast"] = r["plast"] / gu[lastold]
        r["sfirst"] = r["pfirst"] / gu[first_new] if first_new else None
        r["s12"] = p12 / gu12 if p12 and n12 >= MIN_N else None
        out.append(r)
        print(json.dumps(r, ensure_ascii=False, default=lambda v: round(v, 3)))
        print(f"| {link(old, r['old'])} → {link(new, r['new'])} | {man(r['p06'])} | "
              f"{lastold} {man(r['plast'])} | {first_new or '-'} {man(r['pfirst']) if r['pfirst'] else '-'} | "
              f"{man(p12) if p12 else '-'} ({n12}건) | {r['x']:.2f}배 |" if r["x"] else
              f"| {r['old']} → {r['new']} | {man(r['p06'])} | {lastold} {man(r['plast'])} | - | ({n12}건) | - |")

    print("\n## standing vs 강남구 (series / gu median)")
    print("| 단지 | 2006 | 재건축 전 마지막 해 | 신축 첫 해 | 최근 1년 |")
    for r in out:
        if r["s12"]:
            print(f"| {r['new']} | {r['s06']:.2f} | {r['slast']:.2f} ({r['lastold']}) | "
                  f"{r['sfirst']:.2f} ({r['firstnew']}) | {r['s12']:.2f} |")

    print("\n## not rebuilt")
    for k in STILL:
        y = yearly(k)
        n12, p12 = last12(k)
        f = min(y)
        print(f"| {link(k, cx[k]['nm'])} | {man(y[f][1])} ({y[f][0]}건) | {man(p12)} ({n12}건) | "
              f"{p12 / y[f][1]:.2f}배 | {y[f][1] / gu[f]:.2f} → {p12 / gu12:.2f} |")
    print(f"| 강남구 단지 중앙값 | {man(gu['2006'])} | {man(gu12)} | {gu12 / gu['2006']:.2f}배 | 1.00 |")

    # Chained yearly series for a chart-free table
    print("\n## chained yearly (선택 연도)")
    yrs = ["2006", "2009", "2012", "2015", "2018", "2021", "2024"]
    print("| 연도 | 강남구 | " + " | ".join(r["new"] for r in out if r["s12"]) + " | 은마 |")
    em = yearly(STILL[0])
    for yy in yrs:
        cells = []
        for (old, new, _), r in zip(PAIRS, out):
            if not r["s12"]:
                continue
            v = yearly(new).get(yy) or yearly(old).get(yy)
            cells.append(man(v[1]) if v else "-")
        print(f"| {yy} | {man(gu[yy])} | " + " | ".join(cells) + f" | {man(em[yy][1]) if yy in em else '-'} |")

    # 84 m2 class, same unit size on both sides: new builds vs old complexes.
    print("\n## 84㎡ class: 2020 vs last 12 months")
    sets = [PAIRS[0][1], PAIRS[1][1], PAIRS[2][1], PAIRS[3][1], "11680|대치동|1027"] + STILL

    def p84(key, lo, hi):
        v = [r[3] for r in rows(key) if lo <= r[0] < hi and A84[0] <= r[1] < A84[1]]
        return len(v), (st.median(v) if v else None)

    print("| 단지 | 준공 | 2020 (건) | 2019~20 (건) | 최근 1년 (건) | 2020 대비 |")
    for k in sets:
        n0, b0 = p84(k, "20200101", "20210101")
        nb, bb = p84(k, "20190301", "20210101")
        n1, b1 = p84(k, *W12)
        ch = f"{(b1 / b0 - 1) * 100:+.0f}%" if n0 >= 5 and n1 >= MIN_84 else "-"
        print(f"| {link(k, cx[k]['nm'])} | {cx[k].get('by')} | "
              f"{(f'{b0 / 1e4:.2f}억 ({n0})') if b0 else '-'} | {(f'{bb / 1e4:.2f}억 ({nb})') if bb else '-'} | "
              f"{(f'{b1 / 1e4:.2f}억 ({n1})') if b1 else '-'} | {ch} |")
    print("\n## 84㎡ class by year")
    yk = ["11680|개포동|1280", "11680|개포동|1281", "11680|대치동|316",
          "11680|개포동|185#11680-290", "11680|개포동|185#11680-578"]
    print("| 연도 | " + " | ".join(cx[k]["nm"] for k in yk) + " |")
    for yy in range(2019, 2027):
        cells = []
        for k in yk:
            n, v = p84(k, f"{yy}0101", f"{yy + 1}0101")
            cells.append(f"{v / 1e4:.1f}억 ({n})" if n >= 3 else (f"({n})" if n else "-"))
        print(f"| {yy} | " + " | ".join(cells) + " |")
    gu20, gu_now = gu["2020"], gu12
    print(f"강남구 3.3㎡당 2020 {man(gu20)} -> 최근 1년 {man(gu_now)}: {(gu_now / gu20 - 1) * 100:+.0f}%")

    # Current 개포동 table
    print("\n## 개포동 now")
    cur = []
    for c in cx.values():
        if c["code"] != CODE or c["umd"] != "개포동":
            continue
        m = metrics.get(c["key"], {})
        n84 = [r[3] for r in rows(c["key"]) if W12[0] <= r[0] < W12[1] and A84[0] <= r[1] < A84[1]]
        n, p = last12(c["key"])
        if n < MIN_P:
            continue
        occ = m.get("occ") or ""
        by = c.get("by")
        cur.append((p, c, n, by, len(n84), st.median(n84) if len(n84) >= MIN_84 else None,
                    (m.get("rent") or {}).get("84"), m.get("units")))
    cur.sort(key=lambda t: -t[0])
    print("| 단지 | 준공 | 3.3㎡당 (전 평형) | 거래 | 84㎡ 중앙값 | 84㎡ 거래 |")
    for p, c, n, by, n84, p84, rent, units in cur:
        print(f"| {link(c['key'], c['nm'])} | {by} | {man(p)} | {n} | "
              f"{(f'{p84 / 10000:.1f}억') if p84 else '-'} | {n84} |  units={units}")


if __name__ == "__main__":
    main()
