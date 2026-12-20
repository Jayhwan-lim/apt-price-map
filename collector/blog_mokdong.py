"""Numbers for the "목동 신시가지 앞단지·뒷단지" post.

The 14 Mokdong Sinsigaji complexes (목동신시가지1~14, built 1985-1988) split
by custom into the "front" complexes 1-7 (Mok-dong) and the "back"
complexes 8-14 (Sinjeong-dong). This script compares them on arm's-length
trades (direct deals and cancelled trades excluded):

  1. Yearly front/back gap in price per 3.3 m2 of exclusive area. The two
     groups have different unit mixes, so the gap is computed inside four
     size classes (<60, 60-80, 80-110, 110+ m2) and averaged over the
     classes that have at least MIN_CLASS trades on both sides.
  2. Per complex, the recent window W (12 data months, matching the jeonse
     medians in map-metrics): trade count, median price per 3.3 m2, the
     most traded unit type and its median, jeonse median and jeonse ratio
     for that type, and the 2016 -> W multiple (median of per-type ratios
     over types with MIN_N+ trades in both periods).
  3. Yearly trade counts (Mokdong became a land-transaction permit zone
     on 2021-04-27).

Land share and FAR in map-metrics are estimates for all 14 complexes (one
FAR value for all), so they are not used here.
Prints the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
PREFIX = "목동신시가지"
PY = 3.3058  # m2 per pyeong
W = ("20251201", "20261201")  # recent window, same data months as map-metrics rent
BASE_YEAR = "2016"
MIN_N = 3  # trades for a per-type median
MIN_CX = 5  # trades for a per-complex median
MIN_CLASS = 10  # trades per side for a size-class gap
YEARS = [2006, 2008, 2010, 2012, 2014, 2016, 2018, 2019, 2020, 2021, 2023, 2024, 2025]


def clean(r):
    return not r[4] and not r[5]


def size_class(area):
    return 0 if area < 60 else 1 if area < 80 else 2 if area < 110 else 3


def band_of(metric, area):
    areas = metric.get("areas", {})
    if not areas:
        return None
    k = min(areas, key=lambda b: abs(areas[b] - area))
    return k if abs(areas[k] - area) <= 2 else None


def eok(v):
    return f"{v / 10000:.2f}억"


def man(v):
    return f"{v:,.0f}만"


def main():
    cxs = [c for c in json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
           if c["code"] == "11470" and c["nm"].startswith(PREFIX)]
    metrics = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    trades = json.loads((ROOT / "web/data/trades/11470.json").read_text())["complexes"]
    assert len(cxs) == 14, [c["nm"] for c in cxs]

    gap = defaultdict(lambda: {"F": [], "B": []})  # (period, class) -> side -> ppy
    vol = defaultdict(lambda: {"F": 0, "B": 0})
    rows = []
    for c in sorted(cxs, key=lambda c: int(c["nm"][len(PREFIX):])):
        no = int(c["nm"][len(PREFIX):])
        side = "F" if no <= 7 else "B"
        m = metrics.get(c["key"], {})
        recent, base = defaultdict(list), defaultdict(list)
        ppy_w = []
        for r in trades[str(c["id"])]:
            if not clean(r):
                continue
            ppy = r[3] / r[1] * PY
            y = r[0][:4]
            vol[int(y)][side] += 1
            gap[(int(y), size_class(r[1]))][side].append(ppy)
            b = band_of(m, r[1])
            if W[0] <= r[0] < W[1]:
                gap[("W", size_class(r[1]))][side].append(ppy)
                ppy_w.append(ppy)
                if b:
                    recent[b].append(r[3])
            elif y == BASE_YEAR and b:
                base[b].append(r[3])
        areas = m.get("areas", {})
        rep = max(recent, key=lambda b: (len(recent[b]), -abs(areas[b] - 84))) if recent else None
        rep_med = st.median(recent[rep]) if rep and len(recent[rep]) >= MIN_N else None
        rent = (m.get("rent") or {}).get(rep) if rep else None
        rent_ok = (rent and rent[1] >= MIN_N and rep not in (m.get("rentEst") or [])
                   and rep not in (m.get("rentLong") or []))
        ratios = [st.median(recent[b]) / st.median(base[b]) for b in recent
                  if len(recent[b]) >= MIN_N and len(base[b]) >= MIN_N]
        rows.append({
            "no": no, "side": side, "key": c["key"], "name": c["nm"], "umd": c["umd"],
            "occ": m.get("occ") or str(c["by"]), "units": m.get("units"),
            "sub": m.get("sub") or [None, None, None], "park": m.get("park"),
            "n": len(ppy_w), "ppy": st.median(ppy_w) if len(ppy_w) >= MIN_CX else None,
            "rep": rep, "rep_area": areas.get(rep), "rep_n": len(recent.get(rep, [])), "rep_med": rep_med,
            "jeonse": rent[0] if rent_ok else None, "jeonse_n": rent[1] if rent_ok else None,
            "mult": st.median(ratios) if ratios else None, "mult_types": len(ratios),
        })

    def class_gap(period):
        out = []
        for k in range(4):
            g = gap[(period, k)]
            if len(g["F"]) >= MIN_CLASS and len(g["B"]) >= MIN_CLASS:
                out.append((k, len(g["F"]), len(g["B"]), st.median(g["B"]) / st.median(g["F"]) - 1,
                            st.median(g["F"]), st.median(g["B"])))
        return out

    print("| 연도 | 앞단지 전용 3.3㎡당 | 뒷단지 | 차이 (크기 맞춤) | 거래 (앞·뒤) |\n|---|---:|---:|---:|---:|")
    gaps = {}
    for y in YEARS + ["W"]:
        cg = class_gap(y)
        g = st.mean(x[3] for x in cg)
        gaps[y] = g
        fa = [r for k in range(4) for r in gap[(y, k)]["F"]]
        ba = [r for k in range(4) for r in gap[(y, k)]["B"]]
        label = "최근 1년" if y == "W" else str(y)
        print(f"| {label} | {man(st.median(fa))} | {man(st.median(ba))} | **{g * 100:+.1f}%** ({len(cg)}개 크기) "
              f"| {len(fa):,}·{len(ba):,} |")
    print(f"\ngap range {min(gaps[y] for y in YEARS) * 100:.1f}% ~ {max(gaps[y] for y in YEARS) * 100:.1f}%, "
          f"mean {st.mean(gaps[y] for y in YEARS) * 100:.1f}%")
    print("\nsize classes in W:")
    for k, nf, nb, g, mf, mb in class_gap("W"):
        print(f"  class {k}: front {nf} {man(mf)}, back {nb} {man(mb)}, gap {g * 100:+.1f}%")
    print("size classes in 2016:")
    for k, nf, nb, g, mf, mb in class_gap(2016):
        print(f"  class {k}: front {nf}, back {nb}, gap {g * 100:+.1f}%")

    def link(r):
        return f"[목동 {r['no']}단지]({SITE}#k={quote(r['key'], safe='')})"

    print("\n| 단지 | 동 | 입주 | 세대수 | 역 (도보) | 최근 1년 거래 | 전용 3.3㎡당 | 많이 거래된 평형 | 중앙값 (건) "
          "| 전세가율 | 2016년 대비 |\n|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        occ = f"{r['occ'][:4]}.{r['occ'][4:6]}" if len(r["occ"]) >= 6 else r["occ"]
        sub = f"{r['sub'][2]} ({r['sub'][0].replace('이내', '')})" if r["sub"][2] else "-"
        jr = f"{r['jeonse'] / r['rep_med'] * 100:.0f}%" if r["jeonse"] and r["rep_med"] else "-"
        print(f"| {link(r)} | {r['umd']} | {occ} | {r['units']:,} | {sub} | {r['n']} | "
              f"{man(r['ppy']) if r['ppy'] else '-'} | {r['rep_area']:.0f}㎡ | "
              f"{eok(r['rep_med']) + f' ({r['rep_n']})' if r['rep_med'] else '-'} | {jr} | "
              f"{f'{r['mult']:.2f}배' if r['mult'] else '-'} |")

    for side, label in (("F", "front 1-7"), ("B", "back 8-14")):
        g = [r for r in rows if r["side"] == side]
        mults = [r["mult"] for r in g if r["mult"]]
        jrs = [r["jeonse"] / r["rep_med"] for r in g if r["jeonse"] and r["rep_med"]]
        print(f"{label}: trades W {sum(r['n'] for r in g)}, households {sum(r['units'] for r in g):,}, "
              f"ppy median of complexes {man(st.median(r['ppy'] for r in g if r['ppy']))}, "
              f"multiple median {st.median(mults):.2f} ({len(mults)}), "
              f"jeonse ratio median {st.median(jrs) * 100:.0f}% ({len(jrs)}), "
              f"park median {st.median(r['park'] for r in g if r['park']):.2f}")
    ranked = sorted((r for r in rows if r["ppy"]), key=lambda r: -r["ppy"])
    print("ppy rank:", ", ".join(f"{r['no']}({r['ppy']:,.0f})" for r in ranked))
    print("mult rank:", ", ".join(f"{r['no']}({r['mult']:.2f})" for r in sorted(
        (r for r in rows if r["mult"]), key=lambda r: -r["mult"])))

    print("\n| 연도 | 14개 단지 거래 |\n|---|---:|")
    for y in range(2015, 2027):
        print(f"| {y} | {vol[y]['F'] + vol[y]['B']:,} |")
    pre = [vol[y]["F"] + vol[y]["B"] for y in range(2015, 2021)]
    post = [vol[y]["F"] + vol[y]["B"] for y in range(2022, 2026)]
    print(f"avg 2015-2020 {st.mean(pre):.0f}, avg 2022-2025 {st.mean(post):.0f}")


if __name__ == "__main__":
    main()
