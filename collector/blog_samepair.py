"""Numbers for the "10년 전 같은 값이던 두 아파트" post.

Takes 84㎡-class sales (exclusive 83~86㎡, no direct deals, no cancellations)
of complexes with 300+ households in Seoul and Gyeonggi. A complex needs
MIN_N trades both in calendar 2016 and in the last 12 months. Complexes whose
2016 medians are within TOL of each other form a pair; the gap is
(dearer now / cheaper now - 1).
"""

import collections
import json
import statistics as st
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SINCE, UNTIL = "20251207", "20261206"
MIN_N, MIN_UNITS, TOL = 5, 300, 0.02
SITE = "https://geuttaeneolma.com/"


def load():
    data = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    metrics = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    by_code = collections.defaultdict(dict)
    for c in data:
        by_code[c["code"]][str(c["id"])] = c
    rows = []
    for code, info in by_code.items():
        f = ROOT / f"web/data/trades/{code}.json"
        if not f.exists():
            print("no trades file", code, file=sys.stderr)
            continue
        for cid, trades in json.loads(f.read_text())["complexes"].items():
            c = info.get(cid)
            if not c:
                continue
            m = metrics.get(c["key"], {})
            if (m.get("units") or 0) < MIN_UNITS or "토지임대부" in c["nm"]:
                continue
            ok = [r for r in trades if 83 <= r[1] < 86 and not r[4] and not r[5]]
            # trade dates may be ints, so compare as strings
            d = lambda r: str(r[0]).replace("-", "")
            old = [r[3] for r in ok if d(r)[:4] == "2016"]
            y21 = [r[3] for r in ok if d(r)[:4] == "2021"]
            now = [r[3] for r in ok if SINCE <= d(r) <= UNTIL]
            if len(old) < MIN_N or len(now) < MIN_N:
                continue
            rows.append(dict(
                nm=c["nm"], key=c["key"], code=code, sgg=c["sgg"], gu=c.get("gu") or "",
                seoul=c["sido"].startswith("서울"), gg=c["sido"].startswith("경기"), umd=c["umd"],
                built=int(str(m["occ"])[:4]) if m.get("occ") else c["by"], by=c["by"],
                units=m["units"], unitsEst=m.get("unitsEst", False), far=m.get("far"),
                sub=m.get("sub"), subEst=m.get("subEst", False), v16=st.median(old), n16=len(old),
                yr={y: st.median(v) for y in range(2006, 2026)
                    if len(v := [r[3] for r in ok if d(r)[:4] == str(y)]) >= 3},
                now=st.median(now), n=len(now), v21=st.median(y21) if len(y21) >= MIN_N else None,
                rent=m.get("rent"), areas=m.get("areas"), rentEst=m.get("rentEst") or []))
    # the same complex under two names: same dong, households and FAR
    g = collections.defaultdict(list)
    for r in rows:
        g[(r["code"], r["umd"], r["units"], round(r["far"] or 0, 1))].append(r)
    out = []
    for k, v in g.items():
        if len(v) > 1:
            print("duplicate:", [x["nm"] for x in v], file=sys.stderr)
        out.append(max(v, key=lambda r: r["n"]))
    for r in out:
        r["x"] = r["now"] / r["v16"]
    return out


def pairs(rows):
    rows = sorted(rows, key=lambda r: r["v16"])
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if b["v16"] > a["v16"] * (1 + TOL):
                break
            yield (a, b) if a["now"] <= b["now"] else (b, a)


def desc(ps):
    ps = list(ps)
    gaps = sorted(h["now"] / l["now"] - 1 for l, h in ps)
    won = sorted(h["now"] - l["now"] for l, h in ps)
    n = len(gaps)
    if not n:
        return "n=0"
    return (f"pairs {n} gap med {st.median(gaps):.3f} p25 {gaps[n//4]:.3f} p75 {gaps[3*n//4]:.3f} "
            f"p90 {gaps[9*n//10]:.3f} won med {st.median(won):.0f} 1.5x+ {sum(g>=.5 for g in gaps)/n:.3f} "
            f"2x+ {sum(g>=1 for g in gaps)/n:.3f} <10% {sum(g<.1 for g in gaps)/n:.3f} <5% {sum(g<.05 for g in gaps)/n:.3f}")


def factor(ps, f, lo, hi):
    """Among pairs where one side is `hi` and the other `lo` by f, how the hi side fares."""
    r = []
    for l, h in ps:
        if f(l) == lo and f(h) == hi:
            r.append(h["now"] / l["now"] - 1)
        elif f(l) == hi and f(h) == lo:
            r.append(l["now"] / h["now"] - 1)
    if not r:
        return "none"
    return f"n {len(r)} hi-vs-lo med {st.median(r):+.3f} win {sum(x>0 for x in r)/len(r):.3f}"


AGE = lambda r: "old" if r["by"] < 1990 else "90s" if r["by"] < 2000 else "00s" if r["by"] < 2010 else "10s"
SIZE = lambda r: "big" if r["units"] >= 1000 else "small"
def SUB(r):
    if not r["sub"] or r["subEst"]:
        return None
    return "near" if r["sub"][0] in ("5분이내", "5~10분이내", "5분 이내", "5~10분", "5~10분 이내") else "far"


def main():
    rows = load()
    seoul = [r for r in rows if r["seoul"]]
    gg = [r for r in rows if r["gg"]]
    print("seoul", len(seoul), "gg", len(gg), "trades", sum(r["n"]+r["n16"] for r in seoul), sum(r["n"]+r["n16"] for r in gg))
    print("sub values", collections.Counter(r["sub"][0] for r in seoul if r["sub"]), sum(r["subEst"] is not False for r in seoul))
    for nm, rs in (("seoul", seoul), ("gg", gg)):
        print(nm, "x med", st.median(r["x"] for r in rs), desc(pairs(rs)))
        # 2021 snapshot of the same pairs
        p = [(a, b) for a, b in pairs(rs) if a["v21"] and b["v21"]]
        print("  gap in 2021", st.median(max(a["v21"], b["v21"]) / min(a["v21"], b["v21"]) - 1 for a, b in p), "now", desc(p))
        print("  2021 leader still leads", sum(b["v21"] > a["v21"] for a, b in p) / len(p))
        same = [p for p in pairs(rs) if p[0]["code"] == p[1]["code"]]
        umd = [p for p in same if p[0]["umd"] == p[1]["umd"]]
        print("  same gu", desc(same)); print("  same dong", desc(umd))
        for lab, q in (("all", list(pairs(rs))), ("same gu", same), ("same dong", umd)):
            print("  ", lab, "size", factor(q, SIZE, "small", "big"), "| sub", factor(q, SUB, "far", "near"))
            for a, b in (("90s", "old"), ("00s", "old"), ("10s", "old"), ("00s", "90s"), ("90s", "10s"), ("00s", "10s")):
                print("     age", a, "->", b, factor(q, AGE, a, b))
        for lo, hi in ((20000, 30000), (30000, 40000), (40000, 50000), (50000, 60000), (60000, 70000), (70000, 90000), (90000, 120000), (120000, 200000)):
            b = [r for r in rs if lo <= r["v16"] < hi]
            if len(b) > 9:
                s = sorted(b, key=lambda r: r["now"])
                q = lambda f: s[int(f * (len(s) - 1))]["now"]
                print("   band", lo, len(b), "now p10/50/90", q(.1), q(.5), q(.9), "min", s[0]["nm"], s[0]["now"], "max", s[-1]["nm"], s[-1]["now"], desc(pairs(b)))
    print("cross", desc((a, b) for a, b in pairs(seoul + gg) if a["seoul"] != b["seoul"]))
    cr = [(a, b) for a, b in pairs(seoul + gg) if a["seoul"] != b["seoul"]]
    print("seoul wins", sum(b["seoul"] for a, b in cr) / len(cr), st.median((b["now"]/a["now"] if b["seoul"] else a["now"]/b["now"]) - 1 for a, b in cr))
    pergu = collections.defaultdict(list)
    for r in seoul: pergu[r["sgg"]].append(r["x"])
    print([(k, len(v), round(st.median(v), 2)) for k, v in sorted(pergu.items(), key=lambda t: -st.median(t[1]))])
    def show(p):
        return " <> ".join(f"{r['nm']}({r['sgg']}{r['gu']} {r['umd']} {r['by']} {r['units']}세대 far{r['far']} {r['sub']}{'E' if r['subEst'] else ''}) {r['v16']:.0f}/{r['n16']}→21:{r['v21']}→{r['now']:.0f}/{r['n']}" for r in p)
    solid = [r for r in seoul if r["n16"] >= 10 and r["n"] >= 10]
    ggs = [r for r in gg if r["n16"] >= 10 and r["n"] >= 10]
    print("SOLID", len(solid))
    for lab, rs, cond in (("SEOUL any", solid, lambda a, b: a["units"] >= 1000 and b["units"] >= 1000), ("SEOUL same gu", solid, lambda a, b: a["code"] == b["code"]), ("SEOUL same dong", solid, lambda a, b: a["code"] == b["code"] and a["umd"] == b["umd"]),
            ("CROSS", solid + ggs, lambda a, b: a["seoul"] != b["seoul"] and min(a["units"], b["units"]) >= 800), ("GG", ggs, lambda a, b: min(a["units"], b["units"]) >= 800)):
        print("##", lab)
        seen = collections.Counter(); k = 0
        for p in sorted((p for p in pairs(rs) if cond(*p)), key=lambda p: -(p[1]["now"] / p[0]["now"])):
            if max(seen[x["key"]] for x in p): continue
            for x in p: seen[x["key"]] += 1
            print(show(p)); k += 1
            if k >= 16: break
        if lab == "SEOUL any":
            print("-- closest")
            for p in sorted((p for p in pairs(rs) if cond(*p) and p[0]["code"] != p[1]["code"]), key=lambda p: p[1]["now"] / p[0]["now"])[:12]: print(show(p))


def extra():
    """Yearly path, sensitivity, previous decade and ranked tables for the post."""
    global TOL
    rows = load()
    seoul = [r for r in rows if r["seoul"]]
    gg = [r for r in rows if r["gg"]]
    gap = lambda a, b: max(a, b) / min(a, b) - 1
    ps = list(pairs(seoul))
    won = [h["now"] - l["now"] for l, h in ps]
    print("won: >=1eok", *(round(sum(w >= k * 10000 for w in won) / len(won), 3) for k in (1, 2, 3, 5)), "diff gu share", sum(a["code"] != b["code"] for a, b in ps) / len(ps))
    print("diff gu", desc(p for p in ps if p[0]["code"] != p[1]["code"]))
    for rs, lab in ((seoul, "seoul"), (gg, "gg")):
        years = [2016, 2017, 2018, 2019, 2020, 2021, 2023, 2024, 2025]
        full = [(a, b) for a, b in pairs(rs) if all(y in a["yr"] and y in b["yr"] for y in years)]
        print(lab, "constant pairs", len(full), len({r["key"] for p in full for r in p}), [(y, round(st.median(gap(a["yr"][y], b["yr"][y]) for a, b in full), 3)) for y in years], "now", round(st.median(gap(a["now"], b["now"]) for a, b in full), 3))
        # previous decade: matched in 2006, seen in 2016
        base = [r for r in rs if 2006 in r["yr"]]
        srt = sorted(base, key=lambda r: r["yr"][2006])
        g = [gap(a["v16"], b["v16"]) for i, a in enumerate(srt) for b in srt[i+1:] if b["yr"][2006] <= a["yr"][2006] * 1.02]
        print("  2006-matched seen in 2016", len(base), len(g), st.median(g))
        g = [gap(a["now"], b["now"]) for a, b in pairs(base)]
        print("  the same complexes, 2016-matched seen now", len(g), st.median(g))
    for t in (.01, .03):
        TOL = t
        print("tol", t, desc(pairs(seoul)))
    TOL = .02
    solid = [r for r in seoul if r["n16"] >= 10 and r["n"] >= 10]
    print("10+ trades", len(solid), desc(pairs(solid)), "same gu", desc(p for p in pairs(solid) if p[0]["code"] == p[1]["code"]), "dong", desc(p for p in pairs(solid) if p[0]["code"] == p[1]["code"] and p[0]["umd"] == p[1]["umd"]))
    eok = lambda v: f"{v / 10000:.2f}억"
    link = lambda r: f"[{r['nm']}]({SITE}#k={quote(r['key'], safe='')})"
    cell = lambda r: f"{link(r)} ({r['sgg'].replace('시', '시 ') if r['gg'] else r['sgg']} {r['umd']}, {r['by']})"
    def table(ps, k, uniq=True):
        seen, n = set(), 0
        for l, h in ps:
            if uniq and (l["key"] in seen or h["key"] in seen):
                continue
            seen |= {l["key"], h["key"]}
            print(f"| {cell(h)} | {eok(h['v16'])} → **{eok(h['now'])}** | {cell(l)} | {eok(l['v16'])} → **{eok(l['now'])}** | {eok(h['now'] - l['now'])} | n {h['n16']}/{h['n']} {l['n16']}/{l['n']} sub {h['sub'][0] if h['sub'] else None} {l['sub'][0] if l['sub'] else None}")
            n += 1
            if n == k:
                break
    big = lambda p: min(p[0]["units"], p[1]["units"]) >= 1000
    key = lambda p: -p[1]["now"] / p[0]["now"]
    sp = sorted(pairs(solid), key=key)
    print("## diff gu"); table([p for p in sp if big(p) and p[0]["code"] != p[1]["code"]], 8)
    print("## same gu"); table([p for p in sp if p[0]["code"] == p[1]["code"]], 8)
    print("## same dong"); table([p for p in sp if p[0]["code"] == p[1]["code"] and p[0]["umd"] == p[1]["umd"]], 4)
    print("## closest"); table([p for p in sp[::-1] if big(p) and p[0]["code"] != p[1]["code"]], 6)
    ggs = [r for r in gg if r["n16"] >= 10 and r["n"] >= 10]
    cr = [p for p in sorted(pairs(solid + ggs), key=key) if p[0]["seoul"] != p[1]["seoul"] and big(p)]
    print("## Seoul beats GG"); table([p for p in cr if p[1]["seoul"]], 4)
    print("## GG beats Seoul"); table([p for p in cr if p[1]["gg"]], 5)


if __name__ == "__main__":
    main()
    extra()
