"""Numbers for the "아파트 값이 두 배 되는 데 몇 년 걸렸나" post.

For every Seoul / Gyeonggi complex and map area band with exclusive area
50-100 m2, take the yearly median of arm's-length trades (direct deals and
cancelled trades excluded) with at least MIN_N trades that year. For each
base year Y (2006-2021) with a valid median P, the doubling time is the
first later year whose valid median is >= 2P. Series that have not doubled
by the last year are censored; we report
  - the share doubled within 5 / 10 years (only base years that have been
    observed for that long),
  - the share doubled by 2026 and the median doubling time among those,
  - a Kaplan-Meier style median that accounts for censoring,
split by region, by base year, by Seoul gu (base 2013-2016) and by the
base price tier.
Duplicate complexes (same gu, dong, households and FAR) are merged, keeping
the one with more trades. Prints JSON and the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIDO = {"서울특별시": "서울", "경기도": "경기"}
AREA = (50, 100)
MIN_N = 5  # trades per year for a yearly median
BASES = range(2006, 2022)
LAST = 2026
MIN_UNITS = 100


def clean(r):
    return not r[4] and not r[5]


def band_of(areas, area):
    if not areas:
        return None
    k = min(areas, key=lambda b: abs(areas[b] - area))
    return k if abs(areas[k] - area) <= 2 else None


def km_median(durations):
    """durations: list of (years, doubled). Returns the smallest t at which
    the estimated share not yet doubled falls to <= 0.5, or None."""
    surv, t_all = 1.0, sorted({d for d, _ in durations})
    for t in t_all:
        at_risk = sum(1 for d, _ in durations if d >= t)
        events = sum(1 for d, e in durations if d == t and e)
        if at_risk:
            surv *= 1 - events / at_risk
        if surv <= 0.5:
            return t
    return None


def load_series():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    metrics = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    by_code = defaultdict(list)
    for c in cxs:
        if c["sido"] in SIDO:
            by_code[c["code"]].append(c)
    rows = []
    for code, group in by_code.items():
        trades = json.loads((ROOT / f"web/data/trades/{code}.json").read_text())["complexes"]
        for c in group:
            m = metrics.get(c["key"], {})
            units = m.get("units") or 0
            if units < MIN_UNITS:
                continue
            areas = {b: a for b, a in (m.get("areas") or {}).items() if AREA[0] <= a <= AREA[1]}
            yearly = defaultdict(lambda: defaultdict(list))
            n_all = 0
            for r in trades.get(str(c["id"]), []):
                if not clean(r):
                    continue
                b = band_of(areas, r[1])
                if b:
                    yearly[b][int(r[0][:4])].append(r[3])
                    n_all += 1
            med = {b: {y: st.median(v) for y, v in ys.items() if len(v) >= MIN_N}
                   for b, ys in yearly.items()}
            rows.append({"key": c["key"], "name": c["nm"], "sido": SIDO[c["sido"]],
                         "gu": c["sgg"] + (" " + c["gu"] if c.get("gu") else ""),
                         "city": c["sgg"], "umd": c["umd"], "units": units,
                         "far": round(m.get("far") or 0, 1), "n": n_all,
                         "areas": areas, "med": med})
    # merge duplicates
    groups = defaultdict(list)
    for r in rows:
        groups[(r["gu"], r["umd"], r["units"], r["far"])].append(r)
    return [max(g, key=lambda r: r["n"]) for g in groups.values()]


def spells(rows):
    """One record per complex x band x base year."""
    out = []
    for r in rows:
        for b, med in r["med"].items():
            for y0 in BASES:
                if y0 not in med:
                    continue
                p0 = med[y0]
                hit = next((y for y in range(y0 + 1, LAST + 1) if med.get(y, 0) >= 2 * p0), None)
                obs_last = max(y for y in med)  # last year with a valid median
                if hit is None and obs_last <= y0:
                    continue  # never observed again
                out.append({"key": r["key"], "name": r["name"], "sido": r["sido"], "gu": r["gu"],
                            "band": b, "area": r["areas"][b], "y0": y0, "p0": p0,
                            "years": (hit - y0) if hit else (obs_last - y0), "doubled": hit is not None,
                            "hit": hit, "p_hit": med.get(hit) if hit else None,
                            "p_last": med[obs_last], "y_last": obs_last})
    return out


def summarize(sp):
    n = len(sp)
    if not n:
        return None
    dbl = [s for s in sp if s["doubled"]]
    w5 = [s for s in sp if s["y0"] + 5 <= LAST]
    w10 = [s for s in sp if s["y0"] + 10 <= LAST]
    return {
        "n": n,
        "within5": sum(s["doubled"] and s["years"] <= 5 for s in w5) / len(w5) if w5 else None,
        "within10": sum(s["doubled"] and s["years"] <= 10 for s in w10) / len(w10) if w10 else None,
        "n10": len(w10),
        "doubled": len(dbl) / n,
        "med_years_doubled": st.median([s["years"] for s in dbl]) if dbl else None,
        "km_median": km_median([(s["years"], s["doubled"]) for s in sp]),
        "ratio_now": st.median([s["p_last"] / s["p0"] for s in sp if s["y_last"] == LAST] or [0]),
    }


def pct(v):
    return "-" if v is None else f"{v * 100:.0f}%"


def main():
    rows = load_series()
    sp = spells(rows)
    out = {"complexes": {k: sum(1 for r in rows if r["sido"] == k and r["med"]) for k in ("서울", "경기")}}

    # by region x base year
    tab = {}
    for sido in ("서울", "경기"):
        for y0 in BASES:
            tab[f"{sido}{y0}"] = summarize([s for s in sp if s["sido"] == sido and s["y0"] == y0])
    out["by_year"] = tab

    # Which calendar year did the doubled spells hit? (for base 2006-2016)
    hit_year = defaultdict(int)
    for s in sp:
        if s["doubled"] and s["sido"] == "서울" and s["y0"] <= 2016:
            hit_year[s["hit"]] += 1
    out["seoul_hit_year"] = dict(sorted(hit_year.items()))

    # Seoul gu, base 2013-2016 pooled (one record per spell)
    gu = {}
    for g in sorted({s["gu"] for s in sp if s["sido"] == "서울"}):
        x = summarize([s for s in sp if s["gu"] == g and 2013 <= s["y0"] <= 2016])
        if x and x["n"] >= 40:
            gu[g] = x
    out["seoul_gu_2013_16"] = gu

    # Gyeonggi city, base 2013-2016
    city = {}
    for g in sorted({s["gu"].split()[0] for s in sp if s["sido"] == "경기"}):
        x = summarize([s for s in sp if s["sido"] == "경기" and s["gu"].split()[0] == g
                       and 2013 <= s["y0"] <= 2016])
        if x and x["n"] >= 60:
            city[g] = x
    out["gg_city_2013_16"] = city

    # Seoul base 2014-2016 by price tier at base
    tiers = [(0, 30000), (30000, 50000), (50000, 70000), (70000, 10 ** 9)]
    out["seoul_tier_2014_16"] = {
        f"{lo // 10000}-{hi // 10000 if hi < 10 ** 8 else '+'}": summarize(
            [s for s in sp if s["sido"] == "서울" and 2014 <= s["y0"] <= 2016 and lo <= s["p0"] < hi])
        for lo, hi in tiers}

    # Fastest Seoul doublers from base 2016-2019 (big complexes only, for the list)
    big = {r["key"] for r in rows if r["units"] >= 500}
    fast = sorted([s for s in sp if s["sido"] == "서울" and s["doubled"] and 2016 <= s["y0"] <= 2019
                   and s["key"] in big], key=lambda s: (s["years"], -s["p_hit"] / s["p0"]))
    out["seoul_fast"] = [{k: s[k] for k in ("name", "key", "gu", "area", "y0", "p0", "hit", "p_hit", "years")}
                         for s in fast[:15]]
    # 2006-07 base in Seoul never doubled (big complexes)
    slow = [s for s in sp if s["sido"] == "서울" and not s["doubled"] and s["y0"] == 2006
            and s["key"] in big and s["y_last"] == LAST]
    out["seoul_2006_not"] = len(slow)
    # Largest Seoul complexes with an 84 m2 band valid in both 2006 and 2013
    ex = []
    for r in sorted(rows, key=lambda r: -r["units"]):
        if r["sido"] != "서울":
            continue
        b = next((b for b, a in r["areas"].items() if 83 <= a <= 86
                  and 2006 in r["med"].get(b, {}) and 2013 in r["med"].get(b, {})
                  and LAST in r["med"].get(b, {})), None)
        if not b:
            continue
        med = r["med"][b]
        row = {"name": r["name"], "key": r["key"], "gu": r["gu"], "units": r["units"], "area": r["areas"][b],
               "now": med[LAST]}
        for y0 in (2006, 2013):
            hit = next((y for y in range(y0 + 1, LAST + 1) if med.get(y, 0) >= 2 * med[y0]), None)
            row[y0] = [med[y0], hit]
        ex.append(row)
        if len(ex) == 12:
            break
    out["big_examples"] = ex
    print(json.dumps(out, ensure_ascii=False, indent=1))

    print("\n| 기준 해 | 서울 단지·평형 | 10년 안 2배 | 지금까지 2배 | 걸린 해(중앙값) | 경기 | 10년 안 2배 | 지금까지 2배 | 걸린 해 |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for y0 in BASES:
        a, b = tab[f"서울{y0}"], tab[f"경기{y0}"]
        print(f"| {y0} | {a['n']:,} | {pct(a['within10'])} | {pct(a['doubled'])} | "
              f"{a['km_median'] or '-'} | {b['n']:,} | {pct(b['within10'])} | {pct(b['doubled'])} | {b['km_median'] or '-'} |")


if __name__ == "__main__":
    main()
