"""Numbers for the "브랜드 아파트 프리미엄" post.

Compares, inside the same legal dong (sgg + umd), complexes carrying a
top-10 builder brand (래미안, 자이, 힐스테이트, ...) with complexes that
carry no top-10 brand (mid-tier brands, public LH/SH, plain names), in
Seoul and Gyeonggi.

Price measure (same as blog_danji.py): per complex, the median arm's-length
price (direct and cancelled trades excluded) per pyeong (3.3 m2) of
exclusive area over the last 12 months (W12), using only 50-100 m2 units.
A complex needs MIN_N such trades.

Controls: both sides completed in YEARS (brands were launched around
2000-2006, so older complexes have no brand to choose), both sides at
least MIN_UNITS households, completion year within AGE_TOL, mixed-use
towers (FAR above MIXED_FAR) left out. Each brand complex is compared with
the median of the matched non-brand complexes in its dong. Duplicate
records of one complex are merged as in blog_danji.py.

Also reported: per-brand gaps, gaps with household tier and subway walk
bucket held equal, the jeonse gap for the same pairs, the 2019 gap for the
same pairs, mid-tier/public/plain breakdown of the comparison side, and
the dongs with the largest and smallest gaps.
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
W12 = ("20251203", "20261203")
Y2019 = ("20190101", "20200101")
PY = 3.3058
AREA = (50, 100)
MIN_N = 5
MIN_N19 = 3
MIN_RENT = 3
MIN_UNITS = 300
YEARS = (2005, 2023)
AGE_TOL = 3
MIXED_FAR = 500

# Brands of the large builders usually called the top 10 and their
# apartment brands (premium sub-brands included).
TOP = {
    "래미안": r"래미안",
    "자이": r"자이",
    "힐스테이트": r"힐스테이트|디에이치",
    "푸르지오": r"푸르지오",
    "e편한세상": r"[eE이]-?편한세상|아크로",
    "아이파크": r"아이파크|IPARK|I-PARK",
    "롯데캐슬": r"롯데캐슬|르엘",
    "더샵": r"더샵",
    "SK뷰": r"SK뷰|에스케이뷰|SKVIEW|SK VIEW",
}
# 써밋 alone is used by both Daewoo (푸르지오써밋) and Hoban (호반써밋).
SUMMIT = r"써밋"
MID = (r"호반|베르디움|중흥|S-클래스|우미|린스트라우스|수자인|하늘채|꿈에그린|포레나|어울림|위브"
       r"|예가|플래티넘|해링턴|센트레빌|블루밍|유보라|스타힐스|노블랜드|디에트르|리슈빌|굿모닝힐"
       r"|파밀리에|아너스빌|브라운스톤|인스빌|로얄듀크|더휴|스타클래스|아이원|메르디앙|하우스토리"
       r"|상떼빌|비발디|데시앙|스위첸|풍경채|예다음|에일린|서희|한양|금호|두산|쌍용|코오롱|한화|대방")
PUBLIC = r"휴먼시아|LH|엘에이치|SH|뜨란채|천년나무|안단테|주공|국민임대|행복"


def brand_of(nm):
    hits = [b for b, p in TOP.items() if re.search(p, nm)]
    if not hits and re.search(SUMMIT, nm) and "호반" not in nm:
        hits = ["푸르지오"]
    if hits:
        return "top", hits
    if re.search(PUBLIC, nm):
        return "public", []
    if re.search(MID, nm):
        return "mid", []
    return "plain", []


def clean(r):
    return not r[4] and not r[5]


def pct(x):
    return f"{x * 100:+.1f}%".replace("+-", "-")


def man(v):
    return f"{v:,.0f}만"


def link(r):
    return f"[{r['nm']}]({SITE}#k={quote(r['key'], safe='')})"


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    trades, rows = {}, []
    for c in cxs:
        if c["sido"][:2] not in ("서울", "경기") or "토지임대" in c["nm"]:
            continue
        m = met.get(c["key"], {})
        units = m.get("units")
        if not units:
            continue
        if c["code"] not in trades:
            trades[c["code"]] = json.loads(
                (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
        now, y19, n_all = [], [], 0
        areas = m.get("areas") or {}
        for r in trades[c["code"]].get(str(c["id"]), []):
            if not clean(r) or not r[1]:
                continue
            if W12[0] <= r[0] < W12[1]:
                n_all += 1
            if not AREA[0] <= r[1] <= AREA[1]:
                continue
            v = r[3] / r[1] * PY
            if W12[0] <= r[0] < W12[1]:
                now.append(v)
            elif Y2019[0] <= r[0] < Y2019[1]:
                y19.append(v)
        rent = [dep / areas[b] * PY for b, (dep, n) in (m.get("rent") or {}).items()
                if b in areas and AREA[0] <= areas[b] <= AREA[1] and n >= MIN_RENT and dep
                and b not in (m.get("rentEst") or [])]
        occ = m.get("occ") or ""
        year = int(occ[:4]) if occ[:4].isdigit() else c.get("by")
        tier, brands = brand_of(c["nm"])
        rows.append({
            "key": c["key"], "nm": c["nm"], "sido": c["sido"][:2], "sgg": c["sgg"],
            "umd": c["umd"], "units": units, "year": year, "far": m.get("far"),
            "sub": (m.get("sub") or [None])[0], "n": len(now), "n_all": n_all,
            "tier": tier, "brands": brands,
            "ppy": st.median(now) if len(now) >= MIN_N else None,
            "ppy19": st.median(y19) if len(y19) >= MIN_N19 else None,
            "jeonse": st.median(rent) if rent else None,
        })
    return dedupe(rows)


def dedupe(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["sgg"], r["umd"], r["units"], round(r["far"] or 0, 1))].append(r)
    return [max(g, key=lambda r: r["n_all"]) for g in groups.values()]


def eligible(r, sido):
    return (r["sido"] == sido and r["ppy"] and r["year"] and YEARS[0] <= r["year"] <= YEARS[1]
            and r["units"] >= MIN_UNITS and not (r["far"] and r["far"] > MIXED_FAR))


def tier_of_units(u):
    return 0 if u < 300 else 1 if u < 1000 else 2


def pairs(rows, sido, same_tier=False, same_sub=False, other=("mid", "public", "plain")):
    """(brand complex, matched non-brand complexes) in the same dong."""
    dong = defaultdict(lambda: {"top": [], "other": []})
    for r in rows:
        if not eligible(r, sido):
            continue
        if r["tier"] == "top":
            dong[(r["sgg"], r["umd"])]["top"].append(r)
        elif r["tier"] in other:
            dong[(r["sgg"], r["umd"])]["other"].append(r)
    out = []
    for g in dong.values():
        for b in g["top"]:
            os_ = [o for o in g["other"] if abs(o["year"] - b["year"]) <= AGE_TOL
                   and (not same_tier or tier_of_units(o["units"]) == tier_of_units(b["units"]))
                   and (not same_sub or (o["sub"] and o["sub"] == b["sub"]))]
            if os_:
                out.append((b, os_))
    return out


def gap(b, os_, field="ppy"):
    ref = [o[field] for o in os_ if o[field]]
    if not b[field] or not ref:
        return None
    return b[field] / st.median(ref) - 1


def summary(ps):
    g = [gap(b, os_) for b, os_ in ps]
    q = st.quantiles(g, n=4)
    return {"n": len(g), "dongs": len({(b["sgg"], b["umd"]) for b, _ in ps}),
            "others": len({o["key"] for _, os_ in ps for o in os_}),
            "median": st.median(g), "pricier": sum(x > 0 for x in g) / len(g),
            "q1": q[0], "q3": q[2]}


def main():
    global AGE_TOL, MIN_UNITS
    rows = load()
    print(f"window {W12[0]}~{W12[1]}, {AREA[0]}-{AREA[1]} m2, min {MIN_N} trades, "
          f"built {YEARS[0]}-{YEARS[1]}, {MIN_UNITS}+ households, age ±{AGE_TOL}y\n")

    print("## universe")
    for sido in ("서울", "경기"):
        el = [r for r in rows if eligible(r, sido)]
        cnt = defaultdict(int)
        for r in el:
            cnt[r["tier"]] += 1
        print(sido, len(el), dict(cnt), "trades", sum(r["n"] for r in el))

    print("\n## headline (top-10 brand vs non-brand, same dong, age ±3, both 300+)")
    print("| 지역 | 비교한 브랜드 단지 | 상대 단지 | 동 | 차이 (중앙값) | 더 비싼 비율 | 중간 50% 범위 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for sido in ("서울", "경기"):
        ps = pairs(rows, sido)
        s = summary(ps)
        nt = sum(b["n"] for b, _ in ps) + sum(o["n"] for o in {o["key"]: o for _, os_ in ps for o in os_}.values())
        print("trades used", nt)
        print(f"| {sido} | {s['n']}곳 | {s['others']}곳 | {s['dongs']}개 | **{pct(s['median'])}** "
              f"| {s['pricier'] * 100:.0f}% | {pct(s['q1'])} ~ {pct(s['q3'])} |")

    print("\n## robustness")
    for sido in ("서울", "경기"):
        for lab, kw in (("same household tier", {"same_tier": True}),
                        ("same walk bucket", {"same_sub": True}),
                        ("tier + walk", {"same_tier": True, "same_sub": True})):
            ps = pairs(rows, sido, **kw)
            s = summary(ps)
            print(sido, lab, s["n"], pct(s["median"]), f"pricier {s['pricier'] * 100:.0f}%")
        # unit counts of the two sides
        ps = pairs(rows, sido)
        print(sido, "median units brand", st.median(b["units"] for b, _ in ps),
              "others", st.median(o["units"] for _, os_ in ps for o in os_))
        print(sido, "median year brand", st.median(b["year"] for b, _ in ps),
              "others", st.median(o["year"] for _, os_ in ps for o in os_))

    print("\n## walk buckets in the pairs (share within 10 min)")
    near = ("5분이내", "5~10분이내")
    for sido in ("서울", "경기"):
        ps = pairs(rows, sido)
        bb = [b["sub"] in near for b, _ in ps if b["sub"]]
        oo = [o["sub"] in near for o in {o["key"]: o for _, os_ in ps for o in os_}.values() if o["sub"]]
        print(sido, f"brand {sum(bb) / len(bb) * 100:.0f}% of {len(bb)}",
              f"others {sum(oo) / len(oo) * 100:.0f}% of {len(oo)}")

    print("\n## looser matching (sensitivity)")
    for tol, mu in ((5, 300), (3, 150), (5, 150)):
        AGE_TOL, MIN_UNITS = tol, mu
        for sido in ("서울", "경기"):
            s_ = summary(pairs(rows, sido))
            w_ = summary(pairs(rows, sido, same_sub=True))
            t_ = summary(pairs(rows, sido, same_tier=True))
            print(f"age ±{tol} units {mu}+", sido, s_["n"], pct(s_["median"]), "| same walk", w_["n"],
                  pct(w_["median"]), "| same tier", t_["n"], pct(t_["median"]))
    AGE_TOL, MIN_UNITS = 3, 300

    print("\n## by comparison side (brand vs mid-tier brand / public / plain name)")
    print("| 상대편 | 서울 (쌍) | 경기 (쌍) |")
    print("|---|---:|---:|")
    for lab, oth in (("중견 브랜드", ("mid",)), ("LH·SH 공공", ("public",)), ("그 밖의 이름", ("plain",))):
        cells = []
        for sido in ("서울", "경기"):
            ps = pairs(rows, sido, other=oth)
            cells.append(f"{pct(summary(ps)['median'])} ({len(ps)})" if len(ps) >= 10 else f"- ({len(ps)})")
        print(f"| {lab} | {cells[0]} | {cells[1]} |")

    print("\n## by brand (Seoul + Gyeonggi pooled, and Seoul)")
    print("| 브랜드 | 서울·경기 (쌍) | 더 비싼 비율 | 서울 (쌍) |")
    print("|---|---:|---:|---:|")
    allp = {s: pairs(rows, s) for s in ("서울", "경기")}
    res = []
    for br in TOP:
        g_all = [gap(b, os_) for s in allp for b, os_ in allp[s] if br in b["brands"]]
        g_se = [gap(b, os_) for b, os_ in allp["서울"] if br in b["brands"]]
        if len(g_all) >= 8:
            res.append((st.median(g_all), br, g_all, g_se))
    for med, br, g_all, g_se in sorted(res, reverse=True):
        se = f"{pct(st.median(g_se))} ({len(g_se)})" if len(g_se) >= 8 else f"- ({len(g_se)})"
        print(f"| {br} | {pct(med)} ({len(g_all)}) | {sum(x > 0 for x in g_all) / len(g_all) * 100:.0f}% | {se} |")

    print("\n## by completion period of the brand complex")
    for sido in ("서울", "경기"):
        for lo, hi in ((2005, 2011), (2012, 2017), (2018, 2023)):
            g = [gap(b, os_) for b, os_ in allp[sido] if lo <= b["year"] <= hi]
            if g:
                print(sido, f"{lo}-{hi}", len(g), pct(st.median(g)))

    print("\n## by price level of the dong (Seoul, comparison side median ppy)")
    for lo, hi, lab in ((0, 4000, "<4000"), (4000, 6000, "4000-6000"), (6000, 9e9, "6000+")):
        g = [gap(b, os_) for b, os_ in allp["서울"]
             if lo <= st.median(o["ppy"] for o in os_) < hi]
        if g:
            print(lab, len(g), pct(st.median(g)))

    print("\n## jeonse vs sale gap, same pairs (both sides with jeonse data)")
    print("| 지역 | 쌍 | 매매 차이 | 전세 차이 | 브랜드 전세가율 | 상대 전세가율 |")
    print("|---|---:|---:|---:|---:|---:|")
    for sido in ("서울", "경기"):
        gs, gj, rb, ro = [], [], [], []
        for b, os_ in allp[sido]:
            oj = [o for o in os_ if o["jeonse"]]
            if not b["jeonse"] or not oj:
                continue
            gs.append(gap(b, oj))
            gj.append(gap(b, oj, "jeonse"))
            rb.append(b["jeonse"] / b["ppy"])
            ro.append(st.median(o["jeonse"] / o["ppy"] for o in oj))
        print(f"| {sido} | {len(gs)} | {pct(st.median(gs))} | {pct(st.median(gj))} "
              f"| {st.median(rb) * 100:.0f}% | {st.median(ro) * 100:.0f}% |")

    print("\n## 2019 vs now, same pairs")
    print("| 지역 | 쌍 | 2019년 차이 | 최근 1년 차이 | 브랜드 상승률 | 상대 상승률 |")
    print("|---|---:|---:|---:|---:|---:|")
    for sido in ("서울", "경기"):
        g19, gnow, ub, uo = [], [], [], []
        for b, os_ in allp[sido]:
            o19 = [o for o in os_ if o["ppy19"]]
            if not b["ppy19"] or not o19:
                continue
            g19.append(gap(b, o19, "ppy19"))
            gnow.append(gap(b, o19))
            ub.append(b["ppy"] / b["ppy19"] - 1)
            uo.append(st.median(o["ppy"] for o in o19) / st.median(o["ppy19"] for o in o19) - 1)
        print(f"| {sido} | {len(g19)} | {pct(st.median(g19))} | {pct(st.median(gnow))} "
              f"| {pct(st.median(ub))} | {pct(st.median(uo))} |")

    print("\n## turnover: arm's-length trades in 12 months per 100 households, same pairs")
    for sido in ("서울", "경기"):
        tb = [b["n_all"] / b["units"] * 100 for b, _ in allp[sido]]
        to = [o["n_all"] / o["units"] * 100 for o in {o["key"]: o for _, os_ in allp[sido] for o in os_}.values()]
        print(sido, f"brand {st.median(tb):.1f}", f"others {st.median(to):.1f}")

    print("\n## example pairs, Seoul (largest and smallest gaps)")
    ps = sorted(((gap(b, os_), b, os_) for b, os_ in allp["서울"]), key=lambda t: -t[0])
    print("| 브랜드 단지 | 구·동 | 준공·세대 | 평당 | 비교 단지 (준공·세대) | 비교 평당 | 차이 |")
    print("|---|---|---:|---:|---|---:|---:|")
    for g, b, os_ in ps[:8] + ps[-6:]:
        o = max(os_, key=lambda x: x["units"])
        ref = st.median(x["ppy"] for x in os_)
        more = f" 외 {len(os_) - 1}곳" if len(os_) > 1 else ""
        print(f"| {link(b)} | {b['sgg']} {b['umd']} | {b['year']}·{b['units']:,} | {man(b['ppy'])} "
              f"| {link(o)} ({o['year']}·{o['units']:,}){more} | {man(ref)} | {pct(g)} |")
        print("  ", b["nm"], b["sub"], b["n"], "| vs", [(x["nm"], x["tier"], x["sub"], x["n"]) for x in os_])

    print("\n## Seoul dongs with 3+ compared brand complexes")
    by = defaultdict(list)
    for b, os_ in allp["서울"]:
        by[(b["sgg"], b["umd"])].append((b, os_))
    for (sgg, umd), lst in sorted(by.items(), key=lambda kv: -len(kv[1])):
        if len(lst) < 3:
            continue
        print(sgg, umd, len(lst), pct(st.median(gap(b, os_) for b, os_ in lst)),
              [b["nm"] for b, _ in lst][:6])


if __name__ == "__main__":
    main()
