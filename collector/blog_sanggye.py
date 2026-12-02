"""Numbers for the "상계주공 1~16단지" post.

Sanggye Jugong complexes 1-16 in Sanggye-dong, Nowon-gu (built 1987-89).
The register splits several complexes into a "(고층)" row with almost all
trades and a small "(저층)" row whose unit types do not exist in the
complex (register mismatch), so the post uses the "(고층)" rows plus
complex 5 (a genuinely low-rise complex under reconstruction). Complex 8
was rebuilt as Forena Nowon (2020) and complex 15 does not exist.

Arm's-length trades only (direct deals and cancelled trades excluded).

1. Pooled index: every trade's price per m2 divided by its own complex's
   2019 median price per m2; quarterly median across the complexes. The
   same index is computed for every Seoul complex with MIN_BASE+ trades in
   2019, for Nowon-gu without Sanggye Jugong, and for Gangnam 3 gu.
2. Per complex, the representative unit type (most trades in the last
   12 months): median price in the peak window (2021-07..2022-06), the
   trough window (2023-01..2024-12), the last 12 months and the last six
   months, with trade counts. A median needs MIN_N trades.
Prints the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
NOWON = "11350"
GANGNAM3 = {"11680", "11650", "11710"}
PEAK = ("20210701", "20220701")
TROUGH = ("20230101", "20250101")
LAST12 = ("20251125", "20261125")  # data runs to 2026-11-24
LAST6 = ("20260525", "20261125")
MIN_N = 3
MIN_BASE = 5  # 2019 trades needed for a complex's index base
PRE = "상계주공"


def clean(r):
    return not r[4] and not r[5]


def in_w(d, w):
    return w[0] <= d < w[1]


def quarter(d):
    return f"{d[:4]}Q{(int(d[4:6]) - 1) // 3 + 1}"


def eok(v):
    return f"{v / 10000:.2f}억"


def number(name):
    return int("".join(ch for ch in name if ch.isdigit()))


def is_target(c):
    nm = c["nm"]
    return (c["code"] == NOWON and nm.startswith(PRE)
            and ("고층" in nm or nm == "상계주공5(저층)"))


def main():
    cxs = [c for c in json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
           if c["sido"] == "서울특별시"]
    metrics = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    codes = sorted({c["code"] for c in cxs})
    trades = {code: json.loads((ROOT / f"web/data/trades/{code}.json").read_text())["complexes"]
              for code in codes}

    # 1. Pooled index by group.
    groups = {"상계주공": defaultdict(list), "노원(상계주공 제외)": defaultdict(list),
              "강남3구": defaultdict(list), "서울": defaultdict(list)}
    used = defaultdict(int)
    for c in cxs:
        rows = [r for r in trades[c["code"]].get(str(c["id"]), []) if clean(r)]
        base = [r[3] / r[1] for r in rows if r[0][:4] == "2019"]
        if len(base) < MIN_BASE:
            continue
        b = st.median(base)
        names = ["서울"]
        if is_target(c):
            names.append("상계주공")
        elif c["code"] == NOWON and not c["nm"].startswith(PRE):
            names.append("노원(상계주공 제외)")
        if c["code"] in GANGNAM3:
            names.append("강남3구")
        for g in names:
            used[g] += 1
        for r in rows:
            if r[0] >= "2019" and r[0] < LAST12[1]:
                for g in names:
                    groups[g][quarter(r[0])].append(r[3] / r[1] / b)

    idx = {g: {q: st.median(v) for q, v in qs.items()} for g, qs in groups.items()}
    print("complexes in index:", dict(used))
    qs = sorted(idx["서울"])
    print("\nquarter | " + " | ".join(groups))
    for q in qs:
        print(q, " | ".join(f"{idx[g].get(q, 0) * 100:.0f}" for g in groups),
              len(groups["상계주공"].get(q, [])))
    print()
    for g in groups:
        peak_q = max((q for q in idx[g] if q < "2023"), key=idx[g].get)
        low_q = min((q for q in idx[g] if "2022Q3" <= q < "2025"), key=idx[g].get)
        now = idx[g]["2026Q4"]
        print(f"{g}: peak {peak_q} {idx[g][peak_q] * 100:.0f}, low {low_q} {idx[g][low_q] * 100:.0f} "
              f"({idx[g][low_q] / idx[g][peak_q] - 1:+.1%}), 2026Q3 {idx[g]['2026Q3'] * 100:.0f}, "
              f"2026Q4(10/1~11/24) {now * 100:.0f} -> {now / idx[g][peak_q]:.1%} of peak; "
              f"2025Q4->2026Q4 {now / idx[g]['2025Q4'] - 1:+.1%}")

    # 2. Per complex.
    out = []
    for c in sorted((c for c in cxs if is_target(c)), key=lambda c: number(c["nm"])):
        m = metrics.get(c["key"], {})
        areas = m.get("areas", {})
        rows = [r for r in trades[NOWON].get(str(c["id"]), []) if clean(r)]

        def band_of(area):
            if not areas:
                return None
            k = min(areas, key=lambda b: abs(areas[b] - area))
            return k if abs(areas[k] - area) <= 2 else None

        by = defaultdict(lambda: defaultdict(list))
        for r in rows:
            b = band_of(r[1])
            if not b:
                continue
            for name, w in (("peak", PEAK), ("trough", TROUGH), ("last12", LAST12), ("last6", LAST6)):
                if in_w(r[0], w):
                    by[b][name].append(r[3])
        if not by:
            continue
        # Band-matched ratio: for each unit type with MIN_N+ trades in both
        # the peak window and the last six months, last6 median / peak median;
        # combined as a median weighted by the number of recent trades.
        pairs = []
        for b, d in by.items():
            if len(d["peak"]) >= MIN_N and len(d["last6"]) >= MIN_N:
                pairs += [st.median(d["last6"]) / st.median(d["peak"])] * len(d["last6"])
        matched = (st.median(pairs), sum(len(by[b]["peak"]) for b in by), len(pairs)) if pairs else None
        band = max(by, key=lambda b: (len(by[b]["last12"]), -abs(areas[b] - 59)))
        d = by[band]
        med = {k: (st.median(v) if len(v) >= MIN_N else None, len(v)) for k, v in d.items()}
        out.append({"name": c["nm"].replace("(고층)", "").replace("(저층)", ""), "key": c["key"],
                    "units": m.get("units"), "occ": m.get("occ"), "band": band,
                    "area": areas[band], "matched": matched, "sub": m.get("sub"), "n12_all": (m.get("trades12") or [0])[0],
                    **{k: med.get(k, (None, 0)) for k in ("peak", "trough", "last12", "last6")}})

    def link(r):
        return f"[{r['name']}]({SITE}#k={quote(r['key'], safe='')})"

    def cell(v):
        return f"{eok(v[0])} ({v[1]})" if v[0] else f"- ({v[1]})"

    print("\n| 단지 | 세대 | 대표 평형 | 바닥기 23~24 | 최근 1년 | 최근 6개월 | 고점 대비 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    ratios = []
    for r in out:
        mt = r["matched"]
        if mt and mt[2] >= 5:
            ratios.append((mt[0], r["name"]))
        rs = f"{mt[0]:.0%}" if mt and mt[2] >= 5 else "-"
        print(f"| {link(r)} | {r['units']:,} | {r['area']:.0f}㎡ | {cell(r['trough'])} | "
              f"{cell(r['last12'])} | {cell(r['last6'])} | {rs} |")
        print("   matched:", mt, "rep-band peak:", r["peak"])
    ratios.sort()
    print("\nband-matched last6/peak (5+ recent trades):", [(n, f"{x:.1%}") for x, n in ratios])
    print("median", f"{st.median(x for x, _ in ratios):.1%}",
          "at or above 100%:", sum(x >= 1 for x, _ in ratios), "/", len(ratios))
    tot = sum(r["n12_all"] for r in out)
    print("households", sum(r["units"] or 0 for r in out), "trades12 (map metric)", tot)
    print("\nstation:", [(r["name"], r["sub"]) for r in out])

    # Complex 8 rebuilt as Forena Nowon (2020): same windows for 59/84 m2.
    fo = next(c for c in cxs if c["code"] == NOWON and c["nm"] == "포레나노원")
    rows = [r for r in trades[NOWON].get(str(fo["id"]), []) if clean(r)]
    for a in (59, 84):
        line = []
        for name, w in (("peak", PEAK), ("trough", TROUGH), ("last12", LAST12), ("last6", LAST6)):
            v = [r[3] for r in rows if abs(r[1] - a - 0.5) < 1.5 and in_w(r[0], w)]
            line.append(f"{name} {eok(st.median(v)) if v else '-'} ({len(v)})")
        print(f"포레나노원 {a}㎡:", ", ".join(line), fo["key"])


if __name__ == "__main__":
    main()
