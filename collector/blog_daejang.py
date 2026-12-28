"""Numbers for the "서울 25개 구 대장 아파트, 84㎡ 실거래로 줄 세웠다" post.

For each Seoul gu, take complexes with at least MIN_UNITS households and at
least MIN_N arm's-length (direct and cancelled excluded) trades of an
84 m2-class unit (exclusive area AREA_LO <= a < AREA_HI) contracted in the
last 12 months (window W12). The gu's "대장" here is simply the complex with
the highest 12-month median for that unit, a price ranking and nothing more.

Reported per gu:
  - the gu median of all 84 m2-class trades in the window (every complex,
    any size, so the "typical 84 m2" of the gu) and the trade count,
  - the top complex (median, trades, completion year, households) and the
    runner-up, with the top's premium over the gu median,
  - the top's 2021 median (MIN_N_2021+ trades) for the change since 2021,
plus Seoul-wide summaries: how many tops were completed in 2015 or later,
how often the top and runner-up are within GAP_CLOSE of each other.

Duplicate complexes (same gu, dong, households and FAR under two names)
are merged as in blog_rebuild30.py before ranking.
Prints JSON plus the markdown tables the post uses.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W12 = ("20251225", "20261225")  # contracts 2025-12-25 .. 2026-12-24
Y2021 = ("20210101", "20220101")
AREA_LO, AREA_HI = 83.0, 86.0  # "84 m2" class, exclusive area
MIN_UNITS = 300
MIN_N = 5
MIN_N_2021 = 3
NEW_FROM = 2015
GAP_CLOSE = 0.05


def clean(r):
    return not r[4] and not r[5]


def completion_year(c, m):
    occ = m.get("occ") or ""
    if len(occ) >= 4 and occ[:4].isdigit():
        return int(occ[:4])
    return c.get("by")


def eok(v):
    return f"{v / 10000:.2f}억"


def link(r):
    return f"[{r['name']}]({SITE}#k={quote(r['key'], safe='')})"


def dedupe(rows):
    groups = defaultdict(list)
    for r in rows:
        if r["units"] and r["far"]:
            groups[(r["gu"], r["umd"], r["units"], round(r["far"], 1))].append(r)
        else:
            groups[(r["key"],)].append(r)
    out = []
    for g in groups.values():
        if len(g) == 1:
            out.append(g[0])
            continue
        # merge the trades of the duplicates, named after the busiest record
        keep = dict(max(g, key=lambda r: (len(r["p12"]), -len(r["name"]))))
        keep["p12"] = [p for r in g for p in r["p12"]]
        keep["p21"] = [p for r in g for p in r["p21"]]
        keep["dups"] = [r["name"] for r in g if r["key"] != keep["key"]]
        out.append(keep)
    return out


def main():
    cxs = [c for c in json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]
           if c["sido"] == "서울특별시"]
    met = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    by_code = {}
    gu_all = defaultdict(list)
    rows = []
    for c in cxs:
        if c["code"] not in by_code:
            by_code[c["code"]] = json.loads(
                (ROOT / f"web/data/trades/{c['code']}.json").read_text())["complexes"]
        m = met.get(c["key"], {})
        p12, p21 = [], []
        for r in by_code[c["code"]].get(str(c["id"]), []):
            if not clean(r) or not (AREA_LO <= r[1] < AREA_HI):
                continue
            if W12[0] <= r[0] < W12[1]:
                p12.append(r[3])
            elif Y2021[0] <= r[0] < Y2021[1]:
                p21.append(r[3])
        gu_all[c["sgg"]].extend(p12)
        rows.append({"key": c["key"], "name": c["nm"], "gu": c["sgg"], "umd": c["umd"],
                     "units": m.get("units") or 0, "far": m.get("far"),
                     "year": completion_year(c, m), "p12": p12, "p21": p21})
    rows = [r for r in dedupe(rows) if r["units"] >= MIN_UNITS and len(r["p12"]) >= MIN_N]
    for r in rows:
        r["med"] = st.median(r["p12"])
        r["n"] = len(r["p12"])
        r["med21"] = st.median(r["p21"]) if len(r["p21"]) >= MIN_N_2021 else None

    out = []
    for gu in sorted(gu_all):
        cand = sorted((r for r in rows if r["gu"] == gu), key=lambda r: -r["med"])
        if not cand:
            continue
        gmed = st.median(gu_all[gu])
        top, second = cand[0], (cand[1] if len(cand) > 1 else None)
        out.append({
            "gu": gu, "gu_med": gmed, "gu_n": len(gu_all[gu]), "n_cand": len(cand),
            "top": {k: top[k] for k in ("key", "name", "umd", "units", "year", "med", "n", "med21")}
            | {"dups": top.get("dups", [])},
            "second": None if not second else
            {k: second[k] for k in ("key", "name", "umd", "units", "year", "med", "n")},
            "premium": top["med"] / gmed - 1,
            "gap2": (top["med"] / second["med"] - 1) if second else None,
            "chg21": (top["med"] / top["med21"] - 1) if top["med21"] else None,
        })
    out.sort(key=lambda o: -o["top"]["med"])

    seoul_med = st.median([p for v in gu_all.values() for p in v])
    seoul_n = sum(len(v) for v in gu_all.values())
    newtops = [o for o in out if o["top"]["year"] and o["top"]["year"] >= NEW_FROM]
    close = [o for o in out if o["gap2"] is not None and o["gap2"] < GAP_CLOSE]
    summary = {
        "window": W12, "seoul_med": seoul_med, "seoul_n": seoul_n, "n_gu": len(out),
        "n_candidates": sum(o["n_cand"] for o in out),
        "tops_new": len(newtops), "tops_close": len(close),
        "premium_median": st.median(o["premium"] for o in out),
        "top_year_median": st.median(o["top"]["year"] for o in out if o["top"]["year"]),
        "chg21_median": st.median(o["chg21"] for o in out if o["chg21"] is not None),
        "n_chg21": sum(1 for o in out if o["chg21"] is not None),
        "seoul_med21": st.median([p for r in rows for p in r["p21"]]) if rows else None,
    }
    print(json.dumps({"summary": summary, "gu": out}, ensure_ascii=False, indent=1))

    print("\n## main table")
    print("| 구 | 대장 단지 (동) | 84㎡ 중앙값 | 거래 | 준공 | 세대수 | 구 84㎡ 중앙값 | 차이 |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for o in out:
        t = o["top"]
        print(f"| {o['gu']} | {link(t)} ({t['umd']}) | {eok(t['med'])} | {t['n']} | {t['year']} "
              f"| {t['units']:,} | {eok(o['gu_med'])} | {o['premium'] * 100:+.0f}% |")

    print("\n## runner-up table")
    print("| 구 | 대장 | 2위 단지 | 2위 중앙값 | 1·2위 차이 |")
    print("|---|---|---|---:|---:|")
    for o in out:
        s = o["second"]
        if not s:
            continue
        print(f"| {o['gu']} | {o['top']['name']} | {link(s)} | {eok(s['med'])} | {o['gap2'] * 100:.1f}% |")

    print("\n## since 2021")
    print("| 구 | 대장 | 2021 중앙값 | 최근 1년 | 변화 |")
    print("|---|---|---:|---:|---:|")
    for o in sorted(out, key=lambda o: -(o["chg21"] or -9)):
        t = o["top"]
        if o["chg21"] is None:
            print(f"| {o['gu']} | {t['name']} | - | {eok(t['med'])} | - |")
        else:
            print(f"| {o['gu']} | {t['name']} | {eok(t['med21'])} | {eok(t['med'])} | {o['chg21'] * 100:+.0f}% |")


if __name__ == "__main__":
    main()
