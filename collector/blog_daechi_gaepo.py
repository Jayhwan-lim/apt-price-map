"""Numbers for the "대치 구축 vs 개포 신축" post.

Gangnam-gu Daechi-dong and Gaepo-dong (plus the two Gaepo-branded
reconstruction complexes registered in Ilwon-dong). Compares exclusive
84 m2 (83-86 m2) arm's-length trades across four groups:
  - DAECHI_OLD: Daechi reconstruction-age complexes built 1979-1985,
  - DAECHI_NEW: Daechi complexes completed 2015 or later (300+ households),
  - GAEPO_NEW:  Gaepo reconstruction new builds completed 2018-2023,
  - GAEPO_OLD:  Gaepo complexes built in the 1980s not yet rebuilt.
For each complex: last-12-month median (MIN_N+ trades). For each group:
pooled yearly medians 2016-2026 (a new build only counts from the year
after its move-in month), and the Eunma / Gaepo-new ratio by year.
Direct deals and cancelled trades are excluded. Two pairs of records
that are one complex in the register (Mido 1/2, Seongyeong 1/2, Gaepo
Jugong 6/7 rebuilt together) are merged.
"""

import json
import statistics as st
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://geuttaeneolma.com/"
W12 = ("20251129", "20261129")  # contract dates, last 12 months
YEARS = range(2016, 2027)
MIN_N = 3
LO, HI = 83.0, 86.0  # exclusive area band for "84 m2"

GROUPS = {
    "DAECHI_OLD": [
        ("은마", ["11680|대치동|316"]),
        ("한보미도맨션", ["11680|대치동|511#11680-222", "11680|대치동|511#11680-481"]),
        ("선경", ["11680|대치동|506#11680-211", "11680|대치동|506#11680-3559"]),
        ("개포우성1", ["11680|대치동|503"]),
        ("개포우성2", ["11680|대치동|500"]),
        ("대치우성", ["11680|대치동|63"]),
        ("쌍용대치1", ["11680|대치동|66"]),
        ("쌍용대치2", ["11680|대치동|65"]),
    ],
    "DAECHI_NEW": [
        ("래미안대치팰리스", ["11680|대치동|1027"]),
        ("대치푸르지오써밋", ["11680|대치동|1032"]),
        ("대치르엘", ["11680|대치동|1030"]),
    ],
    "GAEPO_NEW": [
        ("래미안블레스티지", ["11680|개포동|1280"]),
        ("디에이치아너힐즈", ["11680|개포동|1281"]),
        ("개포래미안포레스트", ["11680|개포동|1282"]),
        ("개포자이프레지던스", ["11680|개포동|1284"]),
        ("래미안 개포 루체하임", ["11680|일원동|741"]),
        ("디에이치자이개포", ["11680|일원동|743"]),
    ],
    "GAEPO_OLD": [
        ("개포주공5단지", ["11680|개포동|187"]),
        ("개포주공6·7단지", ["11680|개포동|185#11680-290", "11680|개포동|185#11680-578"]),
        ("현대2", ["11680|개포동|654"]),
    ],
}


def eok(v):
    return f"{v / 10000:.2f}억"


def link(name, key):
    return f"[{name}]({SITE}#k={quote(key, safe='')})"


def main():
    cxs = {c["key"]: c for c in json.loads((ROOT / "web/data/complexes.json").read_text())["complexes"]}
    metrics = json.loads((ROOT / "web/data/map-metrics.json").read_text())["complexes"]
    trades = json.loads((ROOT / "web/data/trades/11680.json").read_text())["complexes"]
    last_date = max(r[0] for rows in trades.values() for r in rows)

    out = {"last_trade": last_date, "window": W12, "complexes": [], "yearly": {}}
    pooled = defaultdict(lambda: defaultdict(list))  # group -> year -> prices
    eunma_year = defaultdict(list)
    blest_year = defaultdict(list)  # same-complex check: Raemian Blesstige
    for g, items in GROUPS.items():
        for name, keys in items:
            rows, units, occ = [], 0, None
            for k in keys:
                c = cxs[k]
                m = metrics.get(k, {})
                units = max(units, m.get("units") or 0)
                occ = occ or m.get("occ") or str(c.get("by") or "")
                rows += [r for r in trades.get(str(c["id"]), [])
                         if not r[4] and not r[5] and LO <= r[1] <= HI]
            move_in = int(occ[:4]) if occ else None
            p12 = [r[3] for r in rows if W12[0] <= r[0] < W12[1]]
            for r in rows:
                y = int(r[0][:4])
                if g.endswith("NEW") and move_in and y <= move_in:
                    continue
                if y in YEARS:
                    pooled[g][y].append(r[3])
                    if name == "은마":
                        eunma_year[y].append(r[3])
                    if name == "래미안블레스티지":
                        blest_year[y].append(r[3])
            out["complexes"].append({
                "group": g, "name": name, "key": keys[0], "units": units, "occ": occ,
                "n12": len(p12), "med12": st.median(p12) if len(p12) >= MIN_N else None,
            })

    for y in YEARS:
        row = {g: (st.median(v[y]), len(v[y])) for g, v in pooled.items() if len(v[y]) >= MIN_N}
        if len(eunma_year[y]) >= MIN_N:
            row["EUNMA"] = (st.median(eunma_year[y]), len(eunma_year[y]))
        if len(blest_year[y]) >= MIN_N:
            row["BLEST"] = (st.median(blest_year[y]), len(blest_year[y]))
        out["yearly"][y] = row

    print(json.dumps(out, ensure_ascii=False, indent=1))

    # markdown tables
    label = {"DAECHI_OLD": "대치 재건축 구축", "DAECHI_NEW": "대치 신축",
             "GAEPO_NEW": "개포 신축", "GAEPO_OLD": "개포 미재건축 구축"}
    print("\n| 구분 | 단지 | 입주 | 세대수 | 최근 1년 84㎡ 중앙값 | 거래 |")
    print("|---|---|---:|---:|---:|---:|")
    for c in out["complexes"]:
        if c["med12"] is None:
            continue
        print(f"| {label[c['group']]} | {link(c['name'], c['key'])} | {c['occ'][:4]} | "
              f"{c['units']:,} | {eok(c['med12'])} | {c['n12']} |")
    for g in GROUPS:
        p = [r for c in out["complexes"] if c["group"] == g for r in [c]]
        allp = []
        for name, keys in GROUPS[g]:
            for k in keys:
                allp += [r[3] for r in trades.get(str(cxs[k]["id"]), [])
                         if not r[4] and not r[5] and LO <= r[1] <= HI and W12[0] <= r[0] < W12[1]]
        print(f"{label[g]} pooled 12m: {eok(st.median(allp))} n={len(allp)}")

    print("\n| 연도 | 은마 | 대치 재건축 구축 | 개포 신축 | 은마 ÷ 개포 신축 | 래미안블레스티지 | 은마 ÷ 블레스티지 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for y, row in out["yearly"].items():
        e, o, n = row.get("EUNMA"), row.get("DAECHI_OLD"), row.get("GAEPO_NEW")
        ratio = f"{e[0] / n[0] * 100:.0f}%" if e and n else "-"
        f = lambda t: f"{eok(t[0])} ({t[1]}건)" if t else "-"
        b = row.get("BLEST")
        rb = f"{e[0] / b[0] * 100:.0f}%" if e and b else "-"
        print(f"| {y} | {f(e)} | {f(o)} | {f(n)} | {ratio} | {f(b)} | {rb} |")


if __name__ == "__main__":
    main()
