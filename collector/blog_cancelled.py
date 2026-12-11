"""Numbers for the "신고가 거래는 더 자주 취소될까" post.

MOLIT trade data flags cancelled contracts (cancelled=1, 해제) for contracts
from 2020. A cancelled row often has a twin: the same complex, contract date,
floor and area reported again and not cancelled (a corrected or re-filed
report, e.g. building number added or amount fixed). Those are counted as
re-filings, not as deals that fell through. A cancelled row without such a
twin is a "real" cancellation.

For every brokered trade (direct deals left out) contracted from 2020 this
asks whether it was a new high at the time: its price is above every earlier
brokered, not-cancelled trade in the same complex and unit type (area within
BAND_M2), with at least MIN_PRIOR such earlier trades. Then it compares the
real-cancellation rate of new highs and of other trades by year, by region,
by price level and by how far the trade jumped over the previous high.

For new highs contracted up to FOLLOW_END it also checks what happened next:
did a later not-cancelled brokered trade in the same unit type reach the
price within FOLLOW_DAYS days? This is done for cancelled and for kept new
highs alike.

Prints text, markdown tables and a JSON line.
"""

import glob
import json
import statistics as st
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
START = "20200101"  # cancellation flag exists from 2020 contracts
END = "20261201"  # contracts before this date
BAND_M2 = 2.0
MIN_PRIOR = 3  # earlier clean trades needed to call a new high
FOLLOW_DAYS = 365
REPEAT_DAYS = 90
FOLLOW_END = "20251101"  # new highs with a full year of follow-up
FLAG_YEAR = "2025"  # complex table: cancelled marks on contracts of this year


def ordinal(d):
    return date(int(d[:4]), int(d[4:6]), int(d[6:8])).toordinal()


def pct(x):
    return f"{x * 100:.1f}%"


def eok(v):
    return f"{v / 10000:.2f}억"


def collect():
    cxs = json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
    byid = {(c["code"], str(c["id"])): c for c in cxs}
    out = []
    flags = Counter()  # (year, kind) for every brokered cancelled row
    per_cx = defaultdict(Counter)  # complex -> kind counts in FLAG_YEAR, plus trades
    total = Counter()  # brokered rows by year
    for path in sorted(glob.glob(str(ROOT / "web/data/trades/*.json"))):
        code = Path(path).stem
        data = json.loads(Path(path).read_text())["complexes"]
        for cid, rows in data.items():
            c = byid.get((code, cid))
            if not c:
                continue
            sido = c["sido"][:2]
            # not-cancelled rows by (date, floor, rounded area) to spot re-filings
            kept_keys = {(r[0], r[2], round(r[1])) for r in rows if not r[5]}
            kept_fl = defaultdict(list)  # (floor, rounded area, price) -> ordinals
            for r in rows:
                if not r[5]:
                    kept_fl[(r[2], round(r[1]), r[3])].append(ordinal(r[0]))
            # clean brokered history per rounded area: sorted (ordinal, price, area)
            hist = defaultdict(list)
            for r in rows:
                if not r[4] and not r[5] and r[3]:
                    hist[round(r[1])].append((ordinal(r[0]), r[3], r[1]))
            for v in hist.values():
                v.sort()
            for r in rows:
                if r[4] or not r[3] or not (START <= r[0] < END):
                    continue
                total[r[0][:4]] += 1
                o = ordinal(r[0])
                kind = None
                if r[5]:
                    if (r[0], r[2], round(r[1])) in kept_keys:
                        kind = "twin"
                    elif any(abs(t - o) <= REPEAT_DAYS for t in kept_fl[(r[2], round(r[1]), r[3])]):
                        kind = "repeat"
                    else:
                        kind = "fell"
                    flags[(r[0][:4], kind)] += 1
                if r[0][:4] == FLAG_YEAR:
                    pc = per_cx[(c["key"], c["nm"], sido, c["sgg"])]
                    pc["n"] += 1
                    if kind:
                        pc[kind] += 1
                if kind in ("twin", "repeat"):
                    continue  # the same deal reported again, not a deal that fell through
                prior, later = [], []
                for k in range(round(r[1] - BAND_M2), round(r[1] + BAND_M2) + 1):
                    v = hist.get(k, [])
                    i = bisect_left(v, (o,))
                    prior += [p for _, p, a in v[:i] if abs(a - r[1]) <= BAND_M2]
                    j = bisect_left(v, (o + 1,))
                    later += [(t, p) for t, p, a in v[j:] if abs(a - r[1]) <= BAND_M2
                              and t <= o + FOLLOW_DAYS]
                if len(prior) < MIN_PRIOR:
                    continue
                pmax = max(prior)
                high = r[3] > pmax
                reached = None
                if high and r[0] < FOLLOW_END:
                    reached = any(p >= r[3] for _, p in later)
                out.append({"key": c["key"], "name": c["nm"], "sido": sido, "sgg": c["sgg"],
                            "date": r[0], "price": r[3], "cancel": kind == "fell", "high": high,
                            "jump": r[3] / pmax - 1, "reached": reached})
    return out, flags, total, per_cx


def rate(v):
    return sum(d["cancel"] for d in v) / len(v) if v else 0


def main():
    rows, flags, total, per_cx = collect()
    print("cancelled flags on brokered trades by contract year:")
    print("| 계약 연도 | 중개 거래 | 해제 표시 | 같은 날 재신고 | 90일 안 같은 층·같은 값 | 나머지(깨진 거래) | 거래 대비 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for y in sorted(total):
        tw, rp, fl = flags[(y, "twin")], flags[(y, "repeat")], flags[(y, "fell")]
        n = tw + rp + fl
        print(f"| {y} | {total[y]:,} | {n:,} ({pct(n / total[y])}) | {tw:,} ({pct(tw / n)}) | "
              f"{rp:,} ({pct(rp / n)}) | {fl:,} ({pct(fl / n)}) | {pct(fl / total[y])} |")
    a = sum(v for (y, k), v in flags.items() if y < "2026")
    f = sum(v for (y, k), v in flags.items() if y < "2026" and k == "fell")
    print(f"2020-2025: flags {a:,}, fell {f:,} ({pct(f / a)})")
    print(f"\ntrades analysed {len(rows):,} (brokered, {START[:4]}~, >= {MIN_PRIOR} earlier trades)")

    # by year
    print("\n| 계약 연도 | 신고가 거래 | 신고가 취소율 | 그 외 거래 | 그 외 취소율 | 배수 |\n|---|---:|---:|---:|---:|---:|")
    by_year = defaultdict(list)
    for d in rows:
        by_year[d["date"][:4]].append(d)
    for y in sorted(by_year):
        hi = [d for d in by_year[y] if d["high"]]
        lo = [d for d in by_year[y] if not d["high"]]
        print(f"| {y} | {len(hi):,} | {pct(rate(hi))} | {len(lo):,} | {pct(rate(lo))} | "
              f"{rate(hi) / rate(lo):.1f}배 |")

    base = [d for d in rows if d["date"] < "20260101"]
    hi = [d for d in base if d["high"]]
    lo = [d for d in base if not d["high"]]
    print(f"\n2020-2025: new highs {len(hi):,} cancel {pct(rate(hi))} ({sum(d['cancel'] for d in hi):,}), "
          f"others {len(lo):,} cancel {pct(rate(lo))}")
    canc = [d for d in base if d["cancel"]]
    print(f"share of real cancellations that were new highs: {pct(sum(d['high'] for d in canc) / len(canc))} "
          f"(new highs are {pct(len(hi) / len(base))} of trades)")

    print("\nby region, 2020-2025:")
    print("| 지역 | 신고가 거래 | 신고가 취소율 | 그 외 취소율 | 배수 |\n|---|---:|---:|---:|---:|")
    for s in ("서울", "경기"):
        h = [d for d in hi if d["sido"] == s]
        l = [d for d in lo if d["sido"] == s]
        print(f"| {s} | {len(h):,} | {pct(rate(h))} | {pct(rate(l))} | {rate(h) / rate(l):.1f}배 |")

    print("\nby jump over the previous high, 2020-2025 new highs:")
    print("| 직전 최고가보다 | 신고가 거래 | 취소율 |\n|---|---:|---:|")
    for a, b, label in ((0, 0.03, "3% 미만"), (0.03, 0.10, "3~10%"), (0.10, 0.20, "10~20%"),
                        (0.20, 0.40, "20~40%"), (0.40, 99, "40% 넘게")):
        g = [d for d in hi if a <= d["jump"] < b]
        print(f"| {label} | {len(g):,} | {pct(rate(g))} |")
    ch = [d["jump"] for d in hi if d["cancel"]]
    kh = [d["jump"] for d in hi if not d["cancel"]]
    print(f"median jump: cancelled {pct(st.median(ch))}, kept {pct(st.median(kh))}")

    print("\nby price level, 2020-2025:")
    print("| 거래가 | 신고가 취소율 | 그 외 취소율 |\n|---|---:|---:|")
    for a, b, label in ((0, 30000, "3억 미만"), (30000, 60000, "3억~6억"), (60000, 100000, "6억~10억"),
                        (100000, 150000, "10억~15억"), (150000, 250000, "15억~25억"), (250000, 10 ** 9, "25억 이상")):
        h = [d for d in hi if a <= d["price"] < b]
        l = [d for d in lo if a <= d["price"] < b]
        print(f"| {label} | {pct(rate(h))} ({len(h):,}) | {pct(rate(l))} ({len(l):,}) |")

    print("\nSeoul gu, 2020-2025 (>= 1,000 new highs):")
    print("| 구 | 신고가 거래 | 신고가 취소율 | 그 외 취소율 |\n|---|---:|---:|---:|")
    g = defaultdict(lambda: ([], []))
    for d in base:
        if d["sido"] == "서울":
            g[d["sgg"]][0 if d["high"] else 1].append(d)
    for gu, (h, l) in sorted(g.items(), key=lambda kv: -rate(kv[1][0])):
        if len(h) >= 1000:
            print(f"| {gu} | {len(h):,} | {pct(rate(h))} | {pct(rate(l))} |")

    print("\nfollow-up within a year (new highs contracted 2020-01 ~ 2025-10):")
    for lab, cond in (("cancelled", True), ("kept", False)):
        f = [d for d in hi if d["reached"] is not None and d["cancel"] == cond]
        print(f"  {lab}: {len(f):,}, price reached again by a kept trade within a year "
              f"{pct(sum(d['reached'] for d in f) / len(f))}")
        for yr in ("2020", "2021", "2022", "2023", "2024", "2025"):
            fy = [d for d in f if d["date"][:4] == yr]
            if fy:
                print(f"    {yr}: {len(fy):,} reached {pct(sum(d['reached'] for d in fy) / len(fy))}")
    print("| 계약 연도 | 취소된 신고가 | 1년 안에 그 값 다시 | 유지된 신고가 | 1년 안에 그 값 다시 |\n|---|---:|---:|---:|---:|")
    for yr in ("2020", "2021", "2022", "2023", "2024", "2025"):
        fc = [d for d in hi if d["reached"] is not None and d["cancel"] and d["date"][:4] == yr]
        fk = [d for d in hi if d["reached"] is not None and not d["cancel"] and d["date"][:4] == yr]
        if fc:
            print(f"| {yr} | {len(fc):,} | {pct(sum(d['reached'] for d in fc) / len(fc))} | "
                  f"{len(fk):,} | {pct(sum(d['reached'] for d in fk) / len(fk))} |")

    print(f"\ncomplexes with the most cancelled marks on {FLAG_YEAR} contracts:")
    print("| 단지 | 지역 | 중개 거래 | 해제 표시 | 재신고·같은 값 다시 | 나머지 |\n|---|---|---:|---:|---:|---:|")
    top = sorted(per_cx.items(), key=lambda kv: -(kv[1]["twin"] + kv[1]["repeat"] + kv[1]["fell"]))[:10]
    for (key, nm, sido, sgg), v in top:
        n = v["twin"] + v["repeat"] + v["fell"]
        print(f"| [{nm}]({SITE}#k={quote(key, safe='')}) | {sido} {sgg} | {v['n']} | {n} | "
              f"{v['twin'] + v['repeat']} | {v['fell']} |")

    print("\nJSON " + json.dumps({"n": len(rows), "hi_rate": rate(hi), "lo_rate": rate(lo)}))


if __name__ == "__main__":
    main()
