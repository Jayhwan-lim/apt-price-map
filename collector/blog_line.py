"""Numbers for the "같은 역세권이라도 노선 따라 다르다" post.

Question: among Seoul complexes near a subway station, how much does it
matter which station it is near - a transfer station, a light-rail
station, or a given line?

Nearest station: Kakao Local (data/facts/subway.json), one place per
complex with the station name and one line ("사당역 2호선"). Kakao files a
transfer station as one place per line, so the lines of a station are the
union of lines seen under the same station name. Same-named stations that
are different places (양평역 5호선 vs 경의중앙선 양평역, 신촌역 2호선 vs
경의중앙선 신촌역) are split by the position of the complexes that point
at them: lines whose complexes' centroids are more than SPLIT_M apart are
treated as separate stations.

Distance: straight-line metres, 70 m a minute as on the map. "Near" =
within NEAR_M (10 min); the earlier station post found Seoul's 5-10 min
complexes priced almost like the 5 min ones.

Price measure (as in blog_station.py): per complex, the median
arm's-length price (direct and cancelled trades excluded) per pyeong of
exclusive area over the last 12 months (W12), units of 50-100 m2 only, at
least MIN_N trades. Mixed-use towers (FAR above MIXED_FAR) are left out and
duplicate records merged.

Comparisons:
  1. raw medians by line of the nearest station (descriptive only);
  2. matched pairs: a complex near a single-line station vs complexes near
     a transfer station in the same legal dong, completed within AGE_TOL
     years, same household tier, same 5-min distance band;
  3. the same for light-rail-only stations vs heavy-rail stations;
  4. a fixed-effects regression (dong + 5y cohort + tier + distance band +
     line dummies) to rank lines net of location, with a minimum number of
     complexes per line.
Prints the markdown tables the post uses.
"""

import json
import math
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W12 = ("20251128", "20261128")
PY = 3.3058
AREA = (50, 100)
MIN_N = 5
AGE_TOL = 5
MIXED_FAR = 500
WALK = 70
NEAR_M = 700
SPLIT_M = 1500
MIN_LINE = 25
LIGHT = {"우이신설선", "신림선", "의정부경전철", "김포골드라인", "에버라인", "용인에버라인"}
GANGNAM = {"강남구", "서초구", "송파구"}


def clean(r):
    return not r[4] and not r[5]


def pct(x):
    return f"{x * 100:+.1f}%".replace("+-", "-")


def man(v):
    return f"{v:,.0f}만"


def link(r):
    return f"[{r['nm']}]({SITE}#k={quote(r['key'], safe='')})"


def tier(units):
    return 0 if units < 300 else 1 if units < 1000 else 2


def km(a, b):
    dy = (a[0] - b[0]) * 111.0
    dx = (a[1] - b[1]) * 111.0 * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy) * 1000


def station_lines(cxs, near):
    """(station name, line) -> station id, station id -> set of lines."""
    pos = {c["key"]: (c["lat"], c["lng"]) for c in cxs if c.get("lat")}
    pts = defaultdict(list)
    for key, (place, dist, _) in near.items():
        if not place or " " not in place or key not in pos or dist > 1000:
            continue
        name, line = place.split(" ", 1)
        pts[(name, line)].append(pos[key])
    cen = {k: (st.mean(p[0] for p in v), st.mean(p[1] for p in v)) for k, v in pts.items()}
    by_name = defaultdict(list)
    for name, line in cen:
        by_name[name].append(line)
    sid, lines = {}, defaultdict(set)
    for name, ls in by_name.items():
        groups = []  # greedy clustering of the lines of one name by centroid
        for line in sorted(ls, key=lambda l: -len(pts[(name, l)])):
            for g in groups:
                if km(cen[(name, g[0])], cen[(name, line)]) <= SPLIT_M:
                    g.append(line)
                    break
            else:
                groups.append([line])
        for i, g in enumerate(groups):
            s = name if i == 0 else f"{name}#{i}"
            for line in g:
                sid[(name, line)] = s
                lines[s].add(line)
    return sid, lines


def load():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    near = json.loads((ROOT / "data/facts/subway.json").read_text())
    sid, slines = station_lines(cxs, near)
    trades, rows = {}, []
    for c in cxs:
        if c["sido"][:2] not in ("서울", "경기") or c["key"] not in near:
            continue
        place, dist, _ = near[c["key"]]
        if not place or " " not in place:
            continue
        m = met.get(c["key"], {})
        units = m.get("units")
        if not units:
            continue
        if c["code"] not in trades:
            trades[c["code"]] = json.loads(
                (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
        now, n_all = [], 0
        for r in trades[c["code"]].get(str(c["id"]), []):
            if not clean(r) or not r[1] or not W12[0] <= r[0] < W12[1]:
                continue
            n_all += 1
            if AREA[0] <= r[1] <= AREA[1]:
                now.append(r[3] / r[1] * PY)
        occ = m.get("occ") or ""
        year = int(occ[:4]) if occ[:4].isdigit() else c.get("by")
        name, line = place.split(" ", 1)
        s = sid.get((name, line), name)
        ls = slines.get(s) or {line}
        rows.append({
            "key": c["key"], "nm": c["nm"], "sido": c["sido"][:2], "sgg": c["sgg"],
            "umd": c["umd"], "units": units, "year": year, "far": m.get("far"),
            "dist": dist, "band": 0 if dist <= 350 else 1 if dist <= 700 else 2,
            "station": s.split("#")[0], "line": line, "lines": ls, "nl": len(ls),
            "light": ls <= LIGHT, "n": len(now), "n_all": n_all,
            "ppy": st.median(now) if len(now) >= MIN_N else None,
        })
    groups = defaultdict(list)
    for r in rows:
        groups[(r["sgg"], r["umd"], r["units"], round(r["far"] or 0, 1))].append(r)
    return [max(g, key=lambda r: r["n_all"]) for g in groups.values()]


def usable(r, sido="서울"):
    return (r["sido"] == sido and r["ppy"] and r["year"] and r["dist"] <= NEAR_M
            and not (r["far"] and r["far"] > MIXED_FAR))


def matched(rows, is_ref, is_test, sido="서울"):
    """(test complex, gap to median of matched reference complexes)."""
    dong = defaultdict(list)
    for r in rows:
        if usable(r, sido):
            dong[(r["sgg"], r["umd"])].append(r)
    out = []
    for g in dong.values():
        refs = [r for r in g if is_ref(r)]
        for r in g:
            if not is_test(r):
                continue
            ns = [n for n in refs if abs(n["year"] - r["year"]) <= AGE_TOL
                  and tier(n["units"]) == tier(r["units"]) and n["band"] == r["band"]]
            if ns:
                out.append((r, ns, r["ppy"] / st.median(n["ppy"] for n in ns) - 1))
    return out


def summary(label, ps):
    g = [x for _, _, x in ps]
    if len(g) < 10:
        return f"| {label} | {len(g)} | - | - | - |"
    q = st.quantiles(g, n=4)
    return (f"| {label} | {len(g)} | {len({(r['sgg'], r['umd']) for r, _, _ in ps})} "
            f"| **{pct(st.median(g))}** | {sum(x < 0 for x in g) / len(g) * 100:.0f}% "
            f"| {pct(q[0])} ~ {pct(q[2])} |")


def regression(rows, sido="서울"):
    rs = [r for r in rows if usable(r, sido)]
    cnt = Counter(r["line"] for r in rs if r["nl"] == 1)
    keep = sorted(l for l, n in cnt.items() if n >= MIN_LINE)
    base = "7호선" if "7호선" in keep else keep[0]
    feats = [l for l in keep if l != base] + ["transfer"]
    rs = [r for r in rs if r["nl"] > 1 or r["line"] in keep]
    dongs = sorted({(r["sgg"], r["umd"]) for r in rs})
    cohorts = sorted({min(r["year"] // 5 * 5, 2025) for r in rs})
    di = {d: i for i, d in enumerate(dongs)}
    ci = {d: i for i, d in enumerate(cohorts)}
    fi = {f: i for i, f in enumerate(feats)}
    nd, nc = len(dongs), len(cohorts) - 1
    k = nd + nc + 2 + 1 + len(feats)
    x = np.zeros((len(rs), k))
    y = np.log([r["ppy"] for r in rs])
    for i, r in enumerate(rs):
        x[i, di[(r["sgg"], r["umd"])]] = 1
        c = ci[min(r["year"] // 5 * 5, 2025)]
        if c:
            x[i, nd + c - 1] = 1
        t = tier(r["units"])
        if t:
            x[i, nd + nc + t - 1] = 1
        if r["band"]:
            x[i, nd + nc + 2] = 1
        if r["nl"] > 1:
            x[i, nd + nc + 3 + fi["transfer"]] = 1
        elif r["line"] != base:
            x[i, nd + nc + 3 + fi[r["line"]]] = 1
    beta = np.linalg.lstsq(x, y, rcond=None)[0]
    # identified only from dongs with complexes near more than one line
    multi = defaultdict(set)
    for r in rs:
        multi[(r["sgg"], r["umd"])].add("T" if r["nl"] > 1 else r["line"])
    ident = Counter()
    for r in rs:
        if len(multi[(r["sgg"], r["umd"])]) > 1:
            ident["T" if r["nl"] > 1 else r["line"]] += 1
    eff = {f: float(np.exp(beta[nd + nc + 3 + i]) - 1) for i, f in enumerate(feats)}
    return len(rs), base, cnt, eff, ident


def main():
    rows = load()
    seoul = [r for r in rows if usable(r)]
    print(f"window {W12[0]}~{W12[1]} (contract date), {AREA[0]}-{AREA[1]} m2, min {MIN_N} trades,"
          f" near = within {NEAR_M} m straight line")
    allp = [r for r in rows if r["sido"] == "서울" and r["ppy"] and not (r["far"] and r["far"] > MIXED_FAR)]
    print("Seoul priced", len(allp), "near", len(seoul),
          "transfer", sum(r["nl"] > 1 for r in seoul), "light only", sum(r["light"] for r in seoul))

    print("\n## raw: Seoul near complexes by line of nearest station (single-line stations)")
    print("| 노선 | 단지 | 전용 3.3㎡당 중앙값 | 강남3구 비중 | 준공 중앙값 |")
    print("|---|---:|---:|---:|---:|")
    by = defaultdict(list)
    for r in seoul:
        by["환승역(2개 노선+)" if r["nl"] > 1 else r["line"]].append(r)
    for l, rs in sorted(by.items(), key=lambda kv: -st.median(r["ppy"] for r in kv[1])):
        if len(rs) < 15:
            continue
        print(f"| {l} | {len(rs)} | {man(st.median(r['ppy'] for r in rs))} "
              f"| {sum(r['sgg'] in GANGNAM for r in rs) / len(rs) * 100:.0f}% "
              f"| {st.median(r['year'] for r in rs):.0f} |")

    print("\n## by number of lines at the nearest station (raw)")
    for n in (1, 2, 3):
        rs = [r for r in seoul if min(r["nl"], 3) == n]
        print(n, len(rs), man(st.median(r["ppy"] for r in rs)))

    print("\n## matched: near a single-line station vs near a transfer station, same dong/age/tier/band")
    print("| 비교 | 단지 | 동 | 환승역 대비 | 더 싼 비율 | 중간 50% 범위 |")
    print("|---|---:|---:|---:|---:|---:|")
    single = matched(rows, lambda r: r["nl"] > 1, lambda r: r["nl"] == 1 and not r["light"])
    print(summary("서울 단일 노선역(중전철)", single))
    print(summary("  강남3구", [p for p in single if p[0]["sgg"] in GANGNAM]))
    print(summary("  그 외", [p for p in single if p[0]["sgg"] not in GANGNAM]))
    print(summary("  역 5분 이내", [p for p in single if p[0]["band"] == 0]))
    print(summary("  역 5~10분", [p for p in single if p[0]["band"] == 1]))
    three = matched(rows, lambda r: r["nl"] >= 3, lambda r: r["nl"] == 2)
    print(summary("서울 2개 노선역 vs 3개+", three))
    gy = matched(rows, lambda r: r["nl"] > 1, lambda r: r["nl"] == 1 and not r["light"], "경기")
    print(summary("경기 단일 노선역(중전철)", gy))

    print("\n## matched: near a light-rail-only station vs near a heavy-rail station")
    lt = matched(rows, lambda r: not r["light"], lambda r: r["light"])
    print(summary("서울 경전철역", lt))
    for l in sorted({r["line"] for r, _, _ in lt}):
        g = [x for r, _, x in lt if r["line"] == l]
        print("  ", l, len(g), pct(st.median(g)) if len(g) >= 5 else "-")
    for r, ns, x in sorted(lt, key=lambda t: t[2]):
        n0 = max(ns, key=lambda n: n["units"])
        print("   ", pct(x), r["nm"], r["sgg"], r["umd"], r["station"], r["line"], r["dist"], r["units"], r["year"],
              man(r["ppy"]), "| vs", n0["nm"], n0["station"], "/".join(sorted(n0["lines"])), n0["dist"], man(n0["ppy"]))
    lg = matched(rows, lambda r: not r["light"], lambda r: r["light"], "경기")
    print(summary("경기 경전철역", lg))

    print("\n## regression (log price ~ dong + 5y cohort + tier + band + line), base line shown")
    n, base, cnt, eff, ident = regression(rows)
    print("n", n, "base", base, "base n", cnt[base], "identified base", ident[base])
    print("| 노선 | 단지 | 같은 동에 다른 노선이 있는 단지 | 7호선 대비 |")
    print("|---|---:|---:|---:|")
    for f, e in sorted(eff.items(), key=lambda kv: -kv[1]):
        nn = sum(r["nl"] > 1 for r in seoul) if f == "transfer" else cnt[f]
        print(f"| {'환승역' if f == 'transfer' else f} | {nn} | {ident['T' if f == 'transfer' else f]} | {pct(e)} |")

    print("\n## dongs with both a transfer-station and single-line-station complex (Seoul, most pairs)")
    print("| 구·동 | 환승역 쪽 대표 단지 (역·노선, 거리) | 환승역 쪽 평당 | 단일 노선 쪽 | 단일 노선 쪽 평당 | 차이 |")
    print("|---|---|---:|---|---:|---:|")
    by_dong = defaultdict(list)
    for p in single:
        by_dong[(p[0]["sgg"], p[0]["umd"])].append(p)
    for (sgg, umd), ps in sorted(by_dong.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:8]:
        refs = {n["key"]: n for _, ns, _ in ps for n in ns}
        rep = max(refs.values(), key=lambda n: n["units"])
        ref = st.median(r["ppy"] for r in refs.values())
        far = st.median(r["ppy"] for r, _, _ in ps)
        sts = Counter(f"{r['station']}({r['line']})" for r, _, _ in ps)
        print(f"| {sgg} {umd} | {link(rep)} ({rep['station']} {'·'.join(sorted(rep['lines']))}, {rep['dist']}m) "
              f"| {man(ref)} | {len(ps)}곳 ({', '.join(s for s, _ in sts.most_common(2))}) | {man(far)} "
              f"| {pct(st.median(x for _, _, x in ps))} |")

    print("\n## biggest Seoul transfer stations by complexes nearby")
    st_cnt = defaultdict(list)
    for r in seoul:
        if r["nl"] > 1:
            st_cnt[r["station"]].append(r)
    for s, rs in sorted(st_cnt.items(), key=lambda kv: -len(kv[1]))[:15]:
        print(s, "/".join(sorted(rs[0]["lines"])), len(rs), man(st.median(r["ppy"] for r in rs)))


if __name__ == "__main__":
    main()
