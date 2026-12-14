"""Numbers for the "서울 지하철 노선별 역세권 아파트" post.

Follow-up to blog_station.py (same price measure, same distance buckets,
same duplicate cleaning). Seoul only.

- Station side: a complex is "on" a line when its nearest station (Kakao,
  straight line) is within 10 minutes (700 m at 70 m/min) and that station
  serves the line. The earlier post showed that in Seoul 5-10 minutes sells
  for almost the same as within 5 minutes (-3%), so 10 minutes is the line.
  Kakao records one line per nearest station, so transfer stations get every
  line seen for that station name among Seoul complexes.
- Level: median price of the complexes on each line (no matching). This is
  where the line runs, not what the line adds.
- Premium: what being on the line adds over complexes 10+ minutes from any
  station in the same legal dong. Main estimate is a regression of log
  price on dong, 5-year completion cohort, household tier and one dummy per
  line (on a transfer station a complex counts for every line). A matched
  pair check uses the same rule as blog_station.py (same dong, completion
  +-5 years, same tier). Uncertainty: bootstrap over dongs (B draws).
Prints the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict

import numpy as np

import blog_station as bs

bs.W12 = ("20251210", "20261210")  # contracts 2025-12-10 ~ 2026-12-09
bs.Y2019 = ("20190101", "20200101")
NEAR = 1  # bucket index: 0 = within 5 min, 1 = 5-10 min
MIN_LEVEL = 15
MIN_REG = 40
MIN_PAIRS = 15
B = 500
# Line 9 express stops in service (itwiki 서울 지하철 9호선 page, checked 2026-12-14)
EXPRESS9 = {"개화역", "김포공항역", "마곡나루역", "가양역", "염창역", "당산역", "여의도역", "샛강역", "노량진역", "동작역",
            "고속터미널역", "신논현역", "선정릉역", "봉은사역", "종합운동장역", "석촌역", "올림픽공원역", "중앙보훈병원역"}
LINES = ("1호선", "2호선", "3호선", "4호선", "5호선", "6호선", "7호선", "8호선", "9호선",
         "신분당선", "수인분당선", "경의중앙선", "경춘선", "우이신설선", "신림선", "공항철도", "서해선", "GTX-A")


def prepare():
    rows = bs.load()
    near = json.loads((bs.ROOT / "data/facts/subway.json").read_text())
    seoul = [r for r in rows if r["sido"] == "서울" and bs.usable(r)]
    keys = {r["key"] for r in rows if r["sido"] == "서울"}
    st_lines = defaultdict(set)
    for k, (label, _, _) in near.items():
        if k in keys and label and " " in label:
            name, line = label.split(" ", 1)
            st_lines[name].add(line)
    for r in seoul:
        name = (near[r["key"]][0] or "").split(" ")[0]
        r["stname"] = name
        r["lines"] = sorted(st_lines.get(name, set())) if r["b"] <= NEAR else []
    return seoul


def design(rs, lines):
    dongs = sorted({(r["sgg"], r["umd"]) for r in rs})
    decs = sorted({min(r["year"] // 5 * 5, 2025) for r in rs})
    di = {d: i for i, d in enumerate(dongs)}
    ci = {d: i for i, d in enumerate(decs)}
    base = len(dongs) + len(decs) - 1 + 2
    x = np.zeros((len(rs), base + len(lines)))
    for i, r in enumerate(rs):
        x[i, di[(r["sgg"], r["umd"])]] = 1
        c = ci[min(r["year"] // 5 * 5, 2025)]
        if c:
            x[i, len(dongs) + c - 1] = 1
        t = bs.tier(r["units"])
        if t:
            x[i, len(dongs) + len(decs) - 1 + t - 1] = 1
        for j, line in enumerate(lines):
            if line in r["lines"]:
                x[i, base + j] = 1
    return x, base


def fit(rs, lines):
    x, base = design(rs, lines)
    y = np.log([r["ppy"] for r in rs])
    beta = np.linalg.lstsq(x, y, rcond=None)[0]
    return [float(np.exp(b) - 1) for b in beta[base:]]


def fit_any(rs):
    """One dummy for 'within 10 min of any station'."""
    for r in rs:
        r["_l"], r["lines"] = r["lines"], (["any"] if r["b"] <= NEAR else [])
    out = fit(rs, ["any"])[0]
    for r in rs:
        r["lines"] = r.pop("_l")
    return out


def pairs(rs):
    dong = defaultdict(list)
    for r in rs:
        dong[(r["sgg"], r["umd"])].append(r)
    out = []
    for g in dong.values():
        far = [r for r in g if r["b"] >= 2]
        for n in g:
            if n["b"] > NEAR:
                continue
            fs = [f for f in far if abs(f["year"] - n["year"]) <= bs.AGE_TOL
                  and bs.tier(f["units"]) == bs.tier(n["units"])]
            if fs:
                out.append((n, fs, n["ppy"] / st.median(f["ppy"] for f in fs) - 1))
    return out


def main():
    rs = prepare()
    on = [r for r in rs if r["b"] <= NEAR]
    print(f"window {bs.W12[0]}~{bs.W12[1]}, 50-100 m2, min {bs.MIN_N} trades; Seoul priced complexes {len(rs)}, "
          f"within 10 min {len(on)} ({len(on) / len(rs) * 100:.0f}%), with a line label "
          f"{sum(bool(r['lines']) for r in on)}")
    print("transfer (2+ lines):", sum(len(r["lines"]) >= 2 for r in on))

    print("\n## level: complexes within 10 min of each line")
    print("| 노선 | 10분 이내 단지 | 전용 3.3㎡당 중앙값 | 84㎡ 환산 | 중간 50% 범위 (3.3㎡당) |")
    print("|---|---:|---:|---:|---:|")
    level = []
    for line in LINES:
        v = [r["ppy"] for r in on if line in r["lines"]]
        if len(v) >= MIN_LEVEL:
            q = st.quantiles(v, n=4)
            level.append((st.median(v), line, len(v), q))
    for m, line, n, q in sorted(level, reverse=True):
        print(f"| {line} | {n} | {bs.man(m)} | {m * 84 / bs.PY / 10000:.1f}억 | {bs.man(q[0])} ~ {bs.man(q[2])} |")
    allm = st.median(r["ppy"] for r in rs)
    print("all Seoul priced complexes median", bs.man(allm), f"{allm * 84 / bs.PY / 10000:.1f}억")
    fm = st.median(r["ppy"] for r in rs if r["b"] >= 2)
    print("10 min+ complexes median", bs.man(fm), sum(r["b"] >= 2 for r in rs))

    print("\n## level by gu for each line (count of on-line complexes)")
    for m, line, n, q in sorted(level, reverse=True):
        gu = defaultdict(int)
        for r in on:
            if line in r["lines"]:
                gu[r["sgg"]] += 1
        print(line, dict(sorted(gu.items(), key=lambda kv: -kv[1])[:5]))

    lines = [l for l in LINES if sum(l in r["lines"] for r in rs) >= MIN_REG]
    est = fit(rs, lines)
    any_est = fit_any(rs)

    # bootstrap over dongs; resampled dongs are relabelled so each copy has its own effect
    rng = np.random.default_rng(20261214)
    by_dong = defaultdict(list)
    for r in rs:
        by_dong[(r["sgg"], r["umd"])].append(r)
    groups = list(by_dong.values())
    draws, any_draws = [], []
    for _ in range(B):
        sample = []
        for n, i in enumerate(rng.integers(0, len(groups), len(groups))):
            for r in groups[i]:
                c = dict(r)
                c["umd"] = f"{r['umd']}#{n}"
                sample.append(c)
        draws.append(fit(sample, lines))
        any_draws.append(fit_any(sample))
    draws = np.array(draws)
    lo_any, hi_any = np.percentile(any_draws, [10, 90])
    print(f"\nany station within 10 min vs 10 min+ in same dong: {bs.pct(any_est)} "
          f"(80% band {bs.pct(lo_any)} ~ {bs.pct(hi_any)})")

    pr = pairs(rs)
    print(f"pairs: {len(pr)} on-line complexes matched, median {bs.pct(st.median(p for _, _, p in pr))}")

    print("\n## premium by line (same dong, cohort, tier; vs 10 min+ from any station)")
    print("| 노선 | 10분 이내 단지 | 동 | 회귀 추정 | 80% 범위 | 짝 비교 (쌍) |")
    print("|---|---:|---:|---:|---:|---:|")
    out = []
    for j, line in enumerate(lines):
        lo, hi = np.percentile(draws[:, j], [10, 90])
        n = sum(line in r["lines"] for r in rs)
        nd = len({(r["sgg"], r["umd"]) for r in rs if line in r["lines"]})
        g = [p for r, _, p in pr if line in r["lines"]]
        pc = f"{bs.pct(st.median(g))} ({len(g)})" if len(g) >= MIN_PAIRS else f"- ({len(g)})"
        out.append((est[j], f"| {line} | {n} | {nd} | **{bs.pct(est[j])}** | {bs.pct(lo)} ~ {bs.pct(hi)} | {pc} |"))
    for _, s in sorted(out, reverse=True):
        print(s)

    print("\n## 2019 for the same regression (complexes with 2019 prices)")
    r19 = [dict(r, ppy=r["ppy19"]) for r in rs if r["ppy19"]]
    e19 = fit(r19, lines)
    now19 = fit([r for r in rs if r["ppy19"]], lines)
    print("n", len(r19), "any", bs.pct(fit_any(r19)), "vs now same set", bs.pct(fit_any([r for r in rs if r["ppy19"]])))
    for j, line in enumerate(lines):
        print(f"| {line} | {bs.pct(e19[j])} | {bs.pct(now19[j])} |")

    print("\n## jeonse (complexes with a jeonse price)")
    rj = [dict(r, ppy=r["jeonse"]) for r in rs if r["jeonse"]]
    ej = fit(rj, lines)
    es = fit([r for r in rs if r["jeonse"]], lines)
    print("n", len(rj), "any sale", bs.pct(fit_any([r for r in rs if r["jeonse"]])), "any jeonse", bs.pct(fit_any(rj)))
    for j, line in enumerate(lines):
        print(f"| {line} | {bs.pct(es[j])} | {bs.pct(ej[j])} |")

    print("\n## line 9: express stops vs local stops")
    for r in rs:
        r["_l"] = r["lines"]
        others = [l for l in r["lines"] if l != "9호선"]
        if "9호선" in r["lines"]:
            others.append("9x" if r["stname"] in EXPRESS9 else "9l")
        r["lines"] = others
    lines9 = [l for l in lines if l != "9호선"] + ["9x", "9l"]
    e9 = fit(rs, lines9)
    for tag, e in zip(("express", "local"), e9[-2:]):
        print(tag, sum(("9x" if tag == "express" else "9l") in r["lines"] for r in rs), bs.pct(e))
    for r in rs:
        r["lines"] = r.pop("_l")

    print("\n## examples: biggest matched pairs per line")
    for line in lines:
        ps = sorted([t for t in pr if line in t[0]["lines"]], key=lambda t: -t[0]["units"])[:3]
        print(f"-- {line}")
        for n, fs, p in ps:
            f0 = max(fs, key=lambda f: f["units"])
            print(f"   {bs.pct(p)} {n['nm']} [{n['key']}] {n['sgg']} {n['umd']} {n['units']} {n['year']} "
                  f"{n['stname']} {n['dist']}m n={n['n']} {bs.man(n['ppy'])} | {f0['nm']} [{f0['key']}] "
                  f"{f0['units']} {f0['year']} {f0['dist']}m n={f0['n']} {bs.man(f0['ppy'])}")


if __name__ == "__main__":
    main()
