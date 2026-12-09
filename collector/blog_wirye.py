"""Numbers for the "위례신도시 송파·성남·하남" post.

Wirye new town spans three jurisdictions: Songpa-gu (장지동, 거여동),
Seongnam Sujeong-gu (창곡동) and Hanam (학암동). All prices are arm's-length
(direct and cancelled trades excluded) medians.

  1. flagship 84 m2 units per jurisdiction: yearly median, count, jeonse,
  2. exclusive price per pyeong per complex over the last 12 months,
  3. cross-border pairs: complexes on two sides of a boundary within
     PAIR_KM, completion within 3 years, unit areas within 8 m2,
  4. robustness: log price per m2 regressed on log area, age, position and
     quarter with jurisdiction dummies (trades of the last 12 months),
  5. jeonse gap for the same units (map-metrics rent median, 3+ contracts).

Left out: Geoyeo complexes outside the new town (거여동 696/697/698), an
officetel-type block (장지동 842-1) and 위례포레스트부영 (a rental complex
sold to tenants since 2025, so its prices are not market resales).
"""

import json
import math
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
PY = 3.3058
W12 = ("20251209", "20261208")
PAIR_KM = 0.8
DROP = {"11710|거여동|696", "11710|거여동|697", "11710|거여동|698",
        "11710|장지동|842-1", "41131|창곡동|597"}
CITY = {"11710": "송파", "41131": "성남", "41450": "하남"}
FLAG = ["11710|장지동|901", "41131|창곡동|504", "41131|창곡동|567", "41450|학암동|672"]


def eok(v):
    return f"{v / 10000:.2f}억"


def link(c):
    return f"[{c['nm']}]({SITE}#k={quote(c['key'], safe='')})"


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    tr, out = {}, []
    for c in cxs:
        ok = (c["code"] == "11710" and c["umd"] in ("장지동", "거여동")) or \
             (c["code"] == "41131" and c["umd"] == "창곡동") or \
             (c["code"] == "41450" and c["umd"] == "학암동")
        if not ok or c["by"] < 2012 or c["key"] in DROP:
            continue
        t = tr.setdefault(c["code"], json.loads(
            (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"])
        rows = [r for r in t.get(str(c["id"]), []) if not r[4] and not r[5] and r[1]]
        out.append({**c, "rows": rows, "m": met.get(c["key"], {}), "city": CITY[c["code"]]})
    return out


def in12(c):
    return [r for r in c["rows"] if W12[0] <= r[0] <= W12[1]]


def km(a, b):
    dy = (a["lat"] - b["lat"]) * 111.0
    dx = (a["lng"] - b["lng"]) * 111.0 * math.cos(math.radians(37.478))
    return math.hypot(dx, dy)


def flagship(by):
    print("## yearly median by unit band")
    for lo, hi in ((50.5, 52), (58.5, 60), (84, 86)):
        print("band", lo, hi)
        for k in FLAG:
            yr = defaultdict(list)
            for r in by[k]["rows"]:
                if lo <= r[1] < hi:
                    yr[r[0][:4]].append(r[3])
            if yr:
                print(" ", by[k]["nm"], " ".join(f"{y}:{eok(st.median(v))}({len(v)})"
                                                 for y, v in sorted(yr.items())))
            v = [r[3] for r in in12(by[k]) if lo <= r[1] < hi]
            h = [r[3] for r in in12(by[k]) if lo <= r[1] < hi and r[0] >= "20260609"]
            if v:
                print("    12m", eok(st.median(v)), len(v), "6m", h and eok(st.median(h)), len(h))


def complexes(cs):
    print("\n## complexes, last 12 months")
    tot = defaultdict(list)
    for c in cs:
        rows = in12(c)
        if not rows:
            continue
        band = defaultdict(list)
        for r in rows:
            band[int(r[1])].append(r)
        b = max(band, key=lambda x: len(band[x]))
        ppy = st.median(r[3] / r[1] * PY for r in rows)
        if len(rows) >= 3:
            tot[c["city"]].append((ppy, c, len(rows), b, st.median(r[3] for r in band[b]), len(band[b])))
    for city, v in tot.items():
        print(city, len(v), "median ppy", round(st.median(x[0] for x in v)),
              "trades", sum(x[2] for x in v))
        for ppy, c, n, b, p, bn in sorted(v, key=lambda x: -x[0]):
            rent = c["m"].get("rent", {}).get(str(b))
            print(f"| {link(c)} | {c['m'].get('occ')} | {c['m'].get('units')} | {b} | "
                  f"{eok(p)} ({bn}) | {ppy:,.0f} | n={n} rent={rent} | {c['lat']:.4f},{c['lng']:.4f}")


def pairs(cs):
    print("\n## cross-border pairs")
    diffs = defaultdict(list)
    for i, a in enumerate(cs):
        for b in cs[i + 1:]:
            if a["city"] == b["city"] or km(a, b) > PAIR_KM or abs(a["by"] - b["by"]) > 3:
                continue
            best = None
            ga, gb = defaultdict(list), defaultdict(list)
            for r in in12(a):
                ga[int(r[1])].append(r)
            for r in in12(b):
                gb[int(r[1])].append(r)
            for x, va in ga.items():
                for y, vb in gb.items():
                    if abs(x - y) <= 8 and min(len(va), len(vb)) >= 3:
                        w = min(len(va), len(vb)) - abs(x - y) / 10
                        if best is None or w > best[0]:
                            best = (w, x, y, va, vb)
            if not best:
                continue
            _, x, y, va, vb = best
            pa = st.median(r[3] / r[1] * PY for r in va)
            pb = st.median(r[3] / r[1] * PY for r in vb)
            ra, rb = a["m"]["rent"].get(str(x)), b["m"]["rent"].get(str(y))
            jd = (rb[0] / y) / (ra[0] / x) - 1 if ra and rb and min(ra[1], rb[1]) >= 3 else None
            diffs[a["city"], b["city"]].append((pb / pa - 1, jd))
            print(a["city"], a["nm"], x, eok(st.median(r[3] for r in va)), len(va), "|", b["city"],
                  b["nm"], y, eok(st.median(r[3] for r in vb)), len(vb),
                  f"{km(a, b):.2f}km ppy {pa:,.0f}/{pb:,.0f} {pb / pa - 1:+.1%}",
                  f"jeonse {ra}/{rb} {jd:+.1%}" if jd is not None else "jeonse -")
    for k, v in diffs.items():
        j = [x[1] for x in v if x[1] is not None]
        print(k, len(v), f"sale {st.median(x[0] for x in v):+.1%}",
              f"jeonse {st.median(j):+.1%} ({len(j)})" if j else "")


def regress(cs):
    print("\n## regression, log price per m2")
    for spec in ("area+quarter", "+age+position"):
        X, y, w = [], [], []
        for c in cs:
            for r in in12(c):
                q = (int(r[0][:4]) - 2025) * 4 + (int(r[0][4:6]) - 1) // 3
                row = [1, c["city"] == "성남", c["city"] == "하남", math.log(r[1])]
                row += [q == k for k in (4, 5, 6, 7)]
                if spec != "area+quarter":
                    la, ln = (c["lat"] - 37.476) * 111, (c["lng"] - 127.143) * 88
                    row += [c["by"] - 2016, la, ln, math.log(c["m"]["units"])]
                X.append([float(v) for v in row])
                y.append(math.log(r[3] / r[1]))
                w.append(c["key"])
        X, y = np.array(X), np.array(y)
        bt, *_ = np.linalg.lstsq(X, y, rcond=None)
        e = y - X @ bt
        inv = np.linalg.inv(X.T @ X)
        meat = sum(np.outer(g, g) for g in (
            X[[i for i, k in enumerate(w) if k == kk]].T @ e[[i for i, k in enumerate(w) if k == kk]]
            for kk in set(w)))
        se = np.sqrt(np.diag(inv @ meat @ inv))
        print(spec, "n", len(y), "complexes", len(set(w)), "R2", round(1 - e.var() / y.var(), 2))
        print("   seongnam", f"{math.exp(bt[1]) - 1:+.1%} se {se[1]:.3f}",
              "hanam", f"{math.exp(bt[2]) - 1:+.1%} se {se[2]:.3f}",
              "other", np.round(bt[3:], 3), np.round(se[3:], 3))


def index(cs):
    print("\n## same-unit change vs 2021 and 2018 per city (median of unit ratios, n>=3 each)")
    for y0 in ("2018", "2019", "2021", "2024"):
        for city in ("송파", "성남", "하남"):
            rs = []
            for c in cs:
                if c["city"] != city:
                    continue
                g0, g1 = defaultdict(list), defaultdict(list)
                for r in c["rows"]:
                    if r[0][:4] == y0:
                        g0[int(r[1])].append(r[3])
                for r in in12(c):
                    g1[int(r[1])].append(r[3])
                rs += [st.median(g1[a]) / st.median(g0[a]) for a in g0
                       if len(g0[a]) >= 3 and len(g1.get(a, [])) >= 3]
            print(y0, city, f"{st.median(rs) - 1:+.1%} ({len(rs)})" if rs else "-")


def main():
    cs = load()
    by = {c["key"]: c for c in cs}
    print("complexes", {k: (sum(c["city"] == k for c in cs),
          sum(c["m"].get("units") or 0 for c in cs if c["city"] == k),
          sum(len(in12(c)) for c in cs if c["city"] == k)) for k in ("송파", "성남", "하남")},
          "last", max(r[0] for c in cs for r in c["rows"]))
    flagship(by)
    complexes(cs)
    pairs(cs)
    regress(cs)
    index(cs)


if __name__ == "__main__":
    main()
