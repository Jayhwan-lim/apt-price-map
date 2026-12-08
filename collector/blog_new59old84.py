"""Numbers for the "신축 59㎡ vs 구축 84㎡, 같은 값이면" post.

new 59: completed within the last NEW_AGE years, 58-61 m2 exclusive.
old 84: completed OLD_LO..OLD_HI years ago, 83-86 m2 exclusive.
Both: MIN_UNITS+ households and MIN_N+ arm's-length trades in the window
(direct and cancelled trades excluded); price = median.

1. Same dong: for every dong that has both, ratio of the median new-59
   complex to the median old-84 complex (one value per dong).
2. Same gu, same price (within TOL): what each side gives (land share,
   station, parking, jeonse). Jeonse/land use only non-missing values.
3. Same gu, same price in a past year (same age rules applied at that
   year): which one costs more now. Pairs overlap heavily, so gu-level
   medians and distinct complex counts are printed as well.
Duplicate records (same gu, dong, households, FAR) are merged.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W = ("20251206", "20261205")  # last contract date in the data: 2026-12-05
W6 = ("20260606", "20261205")
NOW = 2026
NEW_AGE, OLD_LO, OLD_HI = 10, 20, 29
MIN_UNITS, MIN_N, TOL = 300, 3, 0.03
SIZE = {"59": (58, 61), "84": (83, 86)}


def eok(v, d=2):
    return f"{v / 10000:.{d}f}억"


def link(c):
    return f"[{c['nm']}]({SITE}#k={quote(c['key'], safe='')})"


def med(v):
    v = [x for x in v if x is not None]
    return st.median(v) if v else None


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    cache, groups = {}, defaultdict(list)
    for c in cxs:
        m = met.get(c["key"]) or {}
        units = m.get("units") or 0
        occ = str(m.get("occ") or "")
        y = int(occ[:4]) if occ[:4].isdigit() else c.get("by")
        # a register year far from the trade-report build year is a mismatch
        if units < MIN_UNITS or not y or "토지임대부" in c["nm"] or (c.get("by") and abs(c["by"] - y) > 2):
            continue
        if c["code"] not in cache:
            cache[c["code"]] = json.loads((ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
        p = {k: defaultdict(list) for k in SIZE}
        for r in cache[c["code"]].get(str(c["id"]), []):
            if r[4] or r[5] or not r[3] or not r[1]:
                continue
            for k, (lo, hi) in SIZE.items():
                if lo <= r[1] < hi:
                    p[k][r[0][:4]].append(r[3])
                    if W[0] <= r[0] <= W[1]:
                        p[k]["now"].append(r[3])
                    if W6[0] <= r[0] <= W6[1]:
                        p[k]["now6"].append(r[3])
        # trades older than the building mean the register year is wrong
        # (or the record mixes the demolished complex with the new one)
        old_rows = sum(1 for r in cache[c["code"]].get(str(c["id"]), []) if int(r[0][:4]) < y - 1)
        if old_rows >= 3:
            print("year mismatch, dropped:", c["sgg"], c["umd"], c["nm"], y, old_rows)
            continue
        o = dict(key=c["key"], nm=c["nm"], sido=c["sido"][:2], gu=(c["sgg"] + " " + c["gu"]).strip(),
                 umd=c["umd"], y=y, units=units, far=m.get("far"), sub=(m.get("sub") or [None])[0],
                 park=m.get("park"), parkEst=m.get("parkEst"), n=sum(len(p[k]["now"]) for k in SIZE))
        for k, (lo, hi) in SIZE.items():
            o[k] = {t: (st.median(v), len(v)) for t, v in p[k].items() if len(v) >= MIN_N}
            b = next((b for b, a in (m.get("areas") or {}).items() if lo <= a < hi), None)
            o["land" + k] = ((m.get("land") or {}).get(b) or [None, None])[1]
            o["sup" + k] = (m.get("supply") or {}).get(b)
            rent = (m.get("rent") or {}).get(b)
            o["rent" + k] = rent[0] if rent and rent[1] >= MIN_N else None
            le = m.get("landEst")
            o["est" + k] = (b in le) if isinstance(le, list) else bool(le)
            if o["land" + k] and o["far"]:  # land share inconsistent with FAR -> unknown
                imp = sum(SIZE[k]) / 2 * 1.3 / (o["land" + k] * 3.3058) * 100
                if not 0.55 * o["far"] <= imp <= 1.8 * o["far"]:
                    o["land" + k] = None
        groups[(o["gu"], o["umd"], units, round(o["far"] or 0, 1))].append(o)
    return [max(g, key=lambda o: o["n"]) for g in groups.values()]


def sides(cx, t, year, old=(OLD_LO, OLD_HI)):
    new = [c for c in cx if 0 <= year - c["y"] <= NEW_AGE and t in c["59"]]
    olds = [c for c in cx if old[0] <= year - c["y"] <= old[1] and t in c["84"]]
    return new, olds


def by(cs, f):
    d = defaultdict(list)
    for c in cs:
        d[f(c)].append(c)
    return d


def dong_ratio(cx, t="now", old=(OLD_LO, OLD_HI), year=NOW):
    new, olds = sides(cx, t, year, old)
    f = lambda c: (c["gu"], c["umd"])
    a, b = by(new, f), by(olds, f)
    return [(k, med(c["59"][t][0] for c in a[k]), med(c["84"][t][0] for c in b[k]), a[k], b[k])
            for k in a if k in b]


def pairs(cx, t, year, tol=TOL, old=(OLD_LO, OLD_HI), key=lambda c: c["gu"]):
    new, olds = sides(cx, t, year, old)
    b = by(olds, key)
    return [(n, o) for n in new for o in b.get(key(n), [])
            if abs(n["59"][t][0] / o["84"][t][0] - 1) <= tol]


def main():
    allcx = load()
    for sido in ("서울", "경기"):
        cx = [c for c in allcx if c["sido"] == sido]
        new, olds = sides(cx, "now", NOW)
        print(f"\n# {sido}: new59 {len(new)} ({sum(c['59']['now'][1] for c in new)} trades) "
              f"median {eok(med(c['59']['now'][0] for c in new))}; old84 {len(olds)} "
              f"({sum(c['84']['now'][1] for c in olds)}) {eok(med(c['84']['now'][0] for c in olds))}")
        for nm, kw in (("20-29y", {}), ("30+", {"old": (30, 99)}), ("6m", {"t": "now6"}), ("15-19y", {"old": (15, 19)}),
                       ("then 2016", {"t": "2016", "year": 2016}), ("then 2019", {"t": "2019", "year": 2019}),
                       ("then 2021", {"t": "2021", "year": 2021}), ("then 2023", {"t": "2023", "year": 2023})):
            d = dong_ratio(cx, **kw)
            xs = sorted(a / b for _, a, b, *_ in d)
            if len(xs) > 3:
                q = st.quantiles(xs, n=4)
                print(f"dong {nm}: {len(xs)} dongs, new59 complexes {sum(len(x[3]) for x in d)}, old84 {sum(len(x[4]) for x in d)} "
                      f"ratio {st.median(xs):.3f} IQR {q[0]:.2f}-{q[2]:.2f}; new pricier {sum(x > 1.03 for x in xs)}, "
                      f"same +-3% {sum(abs(x - 1) <= .03 for x in xs)}, old pricier {sum(x < .97 for x in xs)}")
        for (gu, umd), a, b, na, ob in sorted(dong_ratio(cx), key=lambda x: -x[1] / x[2]):
            print(f"| {gu} {umd} | {eok(a)} ({len(na)}곳 {sum(c['59']['now'][1] for c in na)}건) | "
                  f"{eok(b)} ({len(ob)}곳 {sum(c['84']['now'][1] for c in ob)}건) | {a / b - 1:+.1%} | {eok(a-b)} |")
        pr = pairs(cx, "now", NOW)
        N = {n["key"]: n for n, _ in pr}.values()
        O = {o["key"]: o for _, o in pr}.values()
        print(f"matched now: {len(pr)} pairs, new {len(N)}, old {len(O)}, gus {len({n['gu'] for n in N})}")
        for lab, S, k in (("new59", N, "59"), ("old84", O, "84")):
            if not S:
                continue
            subs = defaultdict(int)
            for c in S:
                subs[c["sub"]] += 1
            jr = [c["rent" + k] / c[k]["now"][0] for c in S if c["rent" + k]]
            lp = [c[k]["now"][0] / c["land" + k] for c in S if c["land" + k]]
            print(lab, "price", eok(med(c[k]["now"][0] for c in S)), "y", med(c["y"] for c in S), "units", med(c["units"] for c in S),
                  "far", med(c["far"] for c in S), "land", med(c["land" + k] for c in S), f"n{len(lp)} est{sum(c['est'+k] for c in S if c['land'+k])}",
                  "landppy", eok(med(lp)) if lp else None, "sup", med(c["sup" + k] for c in S),
                  "park", med(c["park"] for c in S), f"n{sum(c['park'] is not None for c in S)} est{sum(bool(c['parkEst']) for c in S)}",
                  "jeonse", eok(med(c["rent" + k] for c in S)), f"ratio {st.median(jr):.3f} n{len(jr)}", dict(subs))
        for y0 in (2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024):
            t = str(y0)
            for tol, nm, kf in ((TOL, "gu", lambda c: c["gu"]), (.1, "dong", lambda c: (c["gu"], c["umd"]))):
                P = [(n, o) for n, o in pairs(cx, t, y0, tol=tol, key=kf) if "now" in n["59"] and "now" in o["84"]]
                if len(P) < 5:
                    print(t, nm, len(P)); continue
                gn = [n["59"]["now"][0] / n["59"][t][0] for n, _ in P]
                go = [o["84"]["now"][0] / o["84"][t][0] for _, o in P]
                g = by([dict(gu=n["gu"], d=(n["59"]["now"][0] / n["59"][t][0]) / (o["84"]["now"][0] / o["84"][t][0])) for n, o in P], lambda x: x["gu"])
                gm = [med(x["d"] for x in v) for v in g.values()]
                print(f"{t} {nm}: pairs {len(P)} new {len({n['key'] for n, _ in P})} old {len({o['key'] for _, o in P})} "
                      f"growth new {st.median(gn):.2f} old {st.median(go):.2f}; new/old {st.median(a / b for a, b in zip(gn, go)):.3f}, "
                      f"new higher {sum(a > b for a, b in zip(gn, go)) / len(P):.0%}; gu-median {st.median(gm):.3f} n{len(gm)} up{sum(x>1 for x in gm)}")
        # nearest-priced example pairs, same dong
        ex = pairs(cx, "now", NOW, tol=.03, key=lambda c: (c["gu"], c["umd"]))
        ex = sorted(ex, key=lambda p: -min(p[0]["59"]["now"][1], p[1]["84"]["now"][1]))
        for n, o in ex[:40]:
            print(f"| {n['gu']} {n['umd']} | {link(n)} {n['y']} {n['units']} {eok(n['59']['now'][0])} ({n['59']['now'][1]}) L{n['land59']} est{n['est59']} R{n['rent59']} {n['sub']} | "
                  f"{link(o)} {o['y']} {o['units']} {eok(o['84']['now'][0])} ({o['84']['now'][1]}) L{o['land84']} est{o['est84']} R{o['rent84']} {o['sub']} |")

        extras(sido, cx)


def extras(sido, cx):
    """Robustness checks and the rows behind the post's tables."""
    print(f"\n## extras {sido}")
    near = ("5분이내", "5~10분이내")
    for nm, f in (("both <=10min", lambda c: c["sub"] in near),
                  ("both >10min", lambda c: c["sub"] and c["sub"] not in near),
                  ("both 1000+", lambda c: c["units"] >= 1000),
                  ("both <1000", lambda c: c["units"] < 1000)):
        xs = [a / b for _, a, b, *_ in dong_ratio([c for c in cx if f(c)])]
        print(nm, len(xs), f"{st.median(xs):.3f}" if xs else "-")
    d = dong_ratio(cx)
    xs = [a / b for _, a, b, na, ob in d if min(sum(c["59"]["now"][1] for c in na), sum(c["84"]["now"][1] for c in ob)) >= 10]
    print("10+ trades both", len(xs), f"{st.median(xs):.3f}")
    print("diff median", eok(st.median(a - b for _, a, b, *_ in d)), "trades new", sum(c["59"]["now"][1] for x in d for c in x[3]),
          "old", sum(c["84"]["now"][1] for x in d for c in x[4]))
    # same dongs in every year, so the mix of neighbourhoods is fixed
    yrs = [2016, 2019, 2021, 2023]
    R = {y: {k: a / b for k, a, b, *_ in dong_ratio(cx, t=str(y), year=y)} for y in yrs}
    R["now"] = {k: a / b for k, a, b, *_ in d}
    common = set.intersection(*(set(v) for v in R.values()))
    print("fixed dongs", len(common), {y: round(st.median(v[k] for k in common), 3) for y, v in R.items()} if common else "")
    for y in yrs:
        k2 = set(R[y]) & set(R["now"])
        print(y, "vs now", len(k2), round(st.median(R[y][k] for k in k2), 3), round(st.median(R["now"][k] for k in k2), 3))
    # price of the same area as a share: per-m2 view
    print("per-m2 premium", f"{st.median(a / b for _, a, b, *_ in d) * 84.8 / 59.8 - 1:+.1%}")
    d.sort(key=lambda x: -x[1] / x[2])
    print("TABLE (2+ complexes and 20+ trades on both sides)")
    for (gu, umd), a, b, na, ob in d:
        tn, to = sum(c["59"]["now"][1] for c in na), sum(c["84"]["now"][1] for c in ob)
        if min(len(na), len(ob)) >= 2 and min(tn, to) >= 20:
            print(f"| {gu} {umd} | {eok(a)} ({len(na)}곳·{tn}건) | {eok(b)} ({len(ob)}곳·{to}건) | {a / b - 1:+.0%} |")
    show = d[:9] + d[-9:] if sido == "서울" else d[:4] + d[-4:]
    for (gu, umd), a, b, na, ob in show:
        print(gu, umd, f"{a / b - 1:+.1%}")
        for c in na:
            print("   N", link(c), c["y"], c["units"], c["59"]["now"], c["sub"])
        for c in ob:
            print("   O", link(c), c["y"], c["units"], c["84"]["now"], c["sub"])


if __name__ == "__main__":
    main()
