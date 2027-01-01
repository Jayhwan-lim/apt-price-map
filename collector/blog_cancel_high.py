"""Numbers for the "신고가 거래는 더 자주 취소될까" post.

The MOLIT apartment trade data marks contracts that were later cancelled
(해제여부, cancelled=1). This asks whether trades that set a new high for
their complex and unit type get cancelled more often than ordinary trades,
and whether a cancelled high was later reached by a trade that stuck.

Method (Seoul and Gyeonggi, direct deals excluded everywhere):
  - Trades are grouped by complex and unit type (map area band, within
    BAND_M2 of the nearest listed area). Within each district file the same
    dong / date / area / floor / price / cancel flag counts once, because a
    few complexes appear twice under two names with the same trades.
  - A trade is judged against the trades that stuck (not cancelled)
    contracted on an earlier day in the same band. It needs MIN_PRIOR such
    trades. It is a "new high" if its price is above the highest of them.
  - Window: contracts in WIN. Cancellations are filed after the fact, so the
    most recent months are left out (and the rate is shown by half-year to
    make the lag visible).
  - A cancelled trade with a trade that stuck on the same contract date,
    same band and same floor is counted as a likely re-report (cancel and
    file again, usually to correct a detail), shown separately.
  - Follow-up: for new highs contracted up to FOLLOW_END, did a trade that
    stuck reach at least the same price within FOLLOW_DAYS after it (the
    trade itself and same-day re-reports excluded)?
  - Also: the same by contract year and by how far above the previous
    high, and the high/other ratio for a settled stretch vs the 2021 boom.
"""

import json
import statistics as st
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIN = ("20210101", "20260701")
FOLLOW_END = "20251201"
FOLLOW_DAYS = 365
BAND_M2 = 2.0
MIN_PRIOR = 3


def ordinal(d):
    return date(int(d[:4]), int(d[4:6]), int(d[6:8])).toordinal()


def half(d):
    return f"{d[:4]}-{'상' if d[4:6] <= '06' else '하'}"


def rate(a, b):
    return f"{a / b * 100:.2f}%" if b else "-"


def collect():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    by_code = defaultdict(list)
    for c in cxs:
        if c["sido"][:2] in ("서울", "경기"):
            by_code[c["code"]].append(c)
    out = []  # one dict per judged trade
    for code, clist in by_code.items():
        tr = json.loads((ROOT / f"web/data/trades/{code}.json").read_text())["complexes"]
        seen = set()
        for c in clist:
            areas = (met.get(c["key"]) or {}).get("areas") or {}
            if not areas:
                continue
            bands = defaultdict(list)
            for r in tr.get(str(c["id"]), []):
                if r[4] or not r[3] or not r[1]:
                    continue
                sig = (c["umd"], r[0], r[1], r[2], r[3], r[5])
                if sig in seen:
                    continue
                seen.add(sig)
                b = min(areas, key=lambda k: abs(areas[k] - r[1]))
                if abs(areas[b] - r[1]) <= BAND_M2:
                    bands[b].append((r[0], r[3], r[5], r[2]))
            for b, lst in bands.items():
                lst.sort()
                kept = [(d, p, f) for d, p, x, f in lst if not x]
                kd = [d for d, _, _ in kept]
                kord = [ordinal(d) for d in kd]
                # running max of kept prices, by position
                runmax, m = [], 0
                for _, p, _ in kept:
                    m = max(m, p)
                    runmax.append(m)
                for d, p, x, f in lst:
                    if not (WIN[0] <= d < WIN[1]):
                        continue
                    n_prior = bisect_left(kd, d)
                    if n_prior < MIN_PRIOR:
                        continue
                    prior_high = runmax[n_prior - 1]
                    same_day = [k for k in kept[n_prior:bisect_right(kd, d)]]
                    rereport = bool(x) and any(k[2] == f for k in same_day)
                    rec = {
                        "cx": c, "band": b, "date": d, "price": p, "cx_key": c["key"],
                        "sido": c["sido"][:2], "gu": c.get("gu") or c["sgg"],
                        "cancel": bool(x), "rereport": rereport,
                        "high": p > prior_high, "margin": p / prior_high - 1,
                    }
                    if d < FOLLOW_END and p > prior_high:
                        o = ordinal(d)
                        lo = bisect_right(kd, d)  # strictly later days
                        hi = bisect_right(kord, o + FOLLOW_DAYS)
                        rec["reached"] = any(kept[j][1] >= p for j in range(lo, hi))
                        rec["later_n"] = hi - lo
                    out.append(rec)
    return out


def split_table(rows, key, labels, title):
    print(f"\n### {title}")
    print("| 구분 | 신고가 거래 | 그중 해제 | 해제율 | 나머지 거래 | 해제율 |")
    print("|---|---:|---:|---:|---:|---:|")
    for lab in labels:
        sub = [r for r in rows if key(r) == lab]
        h = [r for r in sub if r["high"]]
        o = [r for r in sub if not r["high"]]
        hc = sum(r["cancel"] and not r["rereport"] for r in h)
        oc = sum(r["cancel"] and not r["rereport"] for o_ in [o] for r in o_)
        print(f"| {lab} | {len(h):,} | {hc:,} | {rate(hc, len(h))} | {len(o):,} | {rate(oc, len(o))} |")


def main():
    rows = collect()
    print(f"judged trades {len(rows):,} (window {WIN[0]}~{WIN[1]}, prior >= {MIN_PRIOR})")
    for s in ("서울", "경기", "전체"):
        sub = rows if s == "전체" else [r for r in rows if r["sido"] == s]
        h = [r for r in sub if r["high"]]
        o = [r for r in sub if not r["high"]]
        hc_all = sum(r["cancel"] for r in h)
        hc = sum(r["cancel"] and not r["rereport"] for r in h)
        oc_all = sum(r["cancel"] for r in o)
        oc = sum(r["cancel"] and not r["rereport"] for r in o)
        rr = sum(r["rereport"] for r in sub)
        print(f"{s}: trades {len(sub):,}, highs {len(h):,} ({len(h) / len(sub) * 100:.1f}%); "
              f"cancel incl re-report high {rate(hc_all, len(h))} other {rate(oc_all, len(o))}; "
              f"excl re-report high {hc:,} {rate(hc, len(h))} other {oc:,} {rate(oc, len(o))}; "
              f"ratio {(hc / len(h)) / (oc / len(o)):.2f}x; re-reports {rr:,} "
              f"of cancels {sum(r['cancel'] for r in sub):,}")
        # share of all (non re-report) cancels that were new highs
        canc = [r for r in sub if r["cancel"] and not r["rereport"]]
        print(f"   share of cancels that were new highs {rate(sum(r['high'] for r in canc), len(canc))}")

    print("\n### likely re-report share of cancels by half-year (서울 / 경기)")
    for hh in sorted({half(r["date"]) for r in rows}):
        parts = []
        for s in ("서울", "경기"):
            cc = [r for r in rows if r["cancel"] and r["sido"] == s and half(r["date"]) == hh]
            parts.append(f"{s} {sum(r['rereport'] for r in cc)}/{len(cc)} "
                         f"{rate(sum(r['rereport'] for r in cc), len(cc))}")
        print(hh, " | ".join(parts))

    split_table(rows, lambda r: half(r["date"]),
                sorted({half(r["date"]) for r in rows}), "반기별 (서울+경기)")
    split_table([r for r in rows if r["sido"] == "서울"], lambda r: half(r["date"]),
                sorted({half(r["date"]) for r in rows}), "반기별 서울")

    def mb(r):
        if not r["high"]:
            return "신고가 아님"
        m = r["margin"]
        return "0~3%" if m < 0.03 else "3~10%" if m < 0.10 else "10~20%" if m < 0.20 else "20%+"
    print("\n### 직전 최고가 대비 얼마나 높았나 (서울+경기)")
    print("| 직전 최고가 대비 | 거래 | 해제 | 해제율 | 서울 거래 | 서울 해제율 |")
    print("|---|---:|---:|---:|---:|---:|")
    for lab in ("신고가 아님", "0~3%", "3~10%", "10~20%", "20%+"):
        sub = [r for r in rows if mb(r) == lab]
        c = sum(r["cancel"] and not r["rereport"] for r in sub)
        ss = [r for r in sub if r["sido"] == "서울"]
        sc = sum(r["cancel"] and not r["rereport"] for r in ss)
        print(f"| {lab} | {len(sub):,} | {c:,} | {rate(c, len(sub))} | {len(ss):,} | {rate(sc, len(ss))} |")

    def pb(r):
        p = r["price"]
        return "5억 미만" if p < 50000 else "5~10억" if p < 100000 else "10~20억" if p < 200000 else "20억+"
    split_table(rows, pb, ("5억 미만", "5~10억", "10~20억", "20억+"), "가격대별 (거래 당시 금액)")

    # follow-up
    print(f"\n### 1년 안에 그 값에 실제 거래가 닿았나 (계약 ~{FOLLOW_END}, 이후 거래 1건+)")
    for s in ("서울", "경기", "전체"):
        sub = [r for r in rows if "reached" in r and r["later_n"] >= 1
               and (s == "전체" or r["sido"] == s)]
        kc = [r for r in sub if not r["cancel"]]
        cc = [r for r in sub if r["cancel"] and not r["rereport"]]
        print(f"{s}: kept highs {len(kc):,} reached {rate(sum(r['reached'] for r in kc), len(kc))} | "
              f"cancelled highs {len(cc):,} reached {rate(sum(r['reached'] for r in cc), len(cc))} | "
              f"cancelled median margin {st.median(r['margin'] for r in cc) * 100:.1f}% vs kept "
              f"{st.median(r['margin'] for r in kc) * 100:.1f}%")

    # follow-up by contract year and by margin
    print("\n### 해제된 신고가, 1년 안에 그 값 도달 (연도별 / 폭별)")
    print("| 구분 | 해제된 신고가 | 도달 | 유지된 신고가 | 도달 |\n|---|---:|---:|---:|---:|")
    fol = [r for r in rows if "reached" in r and r["later_n"] >= 1]
    groups = [(y, lambda r, y=y: r["date"][:4] == y) for y in ("2021", "2022", "2023", "2024", "2025")]
    groups += [(lab, lambda r, lab=lab: mb(r) == lab) for lab in ("0~3%", "3~10%", "10~20%", "20%+")]
    for lab, f in groups:
        sub = [r for r in fol if f(r)]
        cc = [r for r in sub if r["cancel"] and not r["rereport"]]
        kc = [r for r in sub if not r["cancel"]]
        print(f"| {lab} | {len(cc):,} | {rate(sum(r['reached'] for r in cc), len(cc))} | "
              f"{len(kc):,} | {rate(sum(r['reached'] for r in kc), len(kc))} |")

    # settled period (cancellations have had time to be filed)
    for lab, lo, hi in (("2022-07~2024-12", "20220701", "20250101"),
                        ("2021 (boom)", "20210101", "20220101")):
        for s in ("서울", "경기"):
            sub = [r for r in rows if lo <= r["date"] < hi and r["sido"] == s]
            h = [r for r in sub if r["high"]]
            o = [r for r in sub if not r["high"]]
            hc = sum(r["cancel"] and not r["rereport"] for r in h)
            oc = sum(r["cancel"] and not r["rereport"] for r in o)
            print(f"{lab} {s}: highs {len(h):,} share {len(h) / len(sub) * 100:.1f}% "
                  f"cancel {rate(hc, len(h))} vs other {rate(oc, len(o))} "
                  f"({(hc / len(h)) / (oc / len(o)):.2f}x)")

if __name__ == "__main__":
    main()
