#!/usr/bin/env python3
"""抓臺北市開放資料，產生 data/wenshan.json 給網站讀。

來源（政府資料開放授權條款）：
- 臺北市各里人口數按年齡分（民政局，每月更新）
- 臺北市銀髮族服務_社區照顧關懷據點（社會局，不定期更新）
- 臺北市銀髮族服務_社區整體照顧服務體系 C 級單位一覽表（社會局，每年更新）

用法：python3 scripts/update_data.py
任何一個來源抓不到就整個不寫檔，保留舊資料。
"""
import csv, io, json, re, sys, unicodedata, urllib.request, datetime

BASE = "https://data.taipei/api/dataset/"
POP = BASE + "a6394e3f-3514-4542-87bd-de4310a40db3/resource/c8f5b53d-ef3d-4321-ae8e-58cd2a5ee73c/download"
# 較早年份的檔，只拿來算趨勢；抓不到不影響主要資料
POP_OLD = [BASE + "a6394e3f-3514-4542-87bd-de4310a40db3/resource/09c661ed-368c-44cb-8d1e-cbe7ececf2ec/download",
           BASE + "a6394e3f-3514-4542-87bd-de4310a40db3/resource/a92f4f08-9c3c-4122-98ce-00a3c38ece06/download"]
PTS = BASE + "d082dc87-d3fd-479d-89c6-745ff1be955a/resource/11930dc6-4092-4bde-a42c-7722e0416462/download"
CST = BASE + "48a04f42-094e-46a0-a279-b4d8b703a7b3/resource/ffab5e5f-4a0f-4759-8531-5302379509cd/download"
DIST = "63000080"  # 文山區


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    raw = urllib.request.urlopen(req, timeout=120).read()
    for enc in ("utf-8-sig", "big5"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("big5", errors="ignore")


def clean(s):
    # 來源裡混了康熙部首等相容字（⾧、㇐），正規化成一般字
    s = unicodedata.normalize("NFKC", s).replace("㇐", "一")
    return re.sub(r"\s+", " ", s).strip()


def main():
    pop = list(csv.reader(io.StringIO(fetch(POP))))
    pts = list(csv.reader(io.StringIO(fetch(PTS))))
    cst = list(csv.reader(io.StringIO(fetch(CST))))

    head = pop[0]
    age0 = head.index("0歲數量")
    rows = [r for r in pop[1:] if len(r) > age0 and r[0].isdigit() and r[4] == "計"
            and r[2].startswith(DIST) and len(r[2]) > len(DIST)]
    y, m = max((int(r[0]), int(r[1])) for r in rows)
    old = []
    for u in POP_OLD:
        try:
            o = list(csv.reader(io.StringIO(fetch(u))))
            old += [r for r in o[1:] if len(r) > age0 and r[0].isdigit() and r[4] == "計"
                    and r[2].startswith(DIST) and len(r[2]) > len(DIST)]
        except Exception as e:  # noqa
            print("舊年份抓不到，略過：", e, file=sys.stderr)
    # 趨勢：每年 12 月，加上最新一個月
    marks = sorted({(int(r[0]), 12) for r in rows + old if int(r[1]) == 12} | {(y, m)})
    hist = {}
    for r in rows + old:
        k = (int(r[0]), int(r[1]))
        if k in marks:
            ages = [int(x or 0) for x in r[age0:age0 + 101]]
            hist.setdefault(r[3], {})[k] = sum(ages[60:])
    vill = {}
    for r in rows:
        if (int(r[0]), int(r[1])) != (y, m):
            continue
        ages = [int(x or 0) for x in r[age0:age0 + 101]]
        vill[r[3]] = {"n": r[3], "all": int(r[5]), "a60": sum(ages[60:]), "a65": sum(ages[65:]),
                      "g": [sum(ages[60:65]), sum(ages[65:75]), sum(ages[75:85]), sum(ages[85:])],
                      "h": [hist.get(r[3], {}).get(k, 0) for k in marks], "pts": []}
    if len(vill) < 30:
        raise SystemExit("里的數量不對：%d" % len(vill))

    cnames = {re.sub(r"[（(].*?[）)]|\s", "", clean(r[1])) for r in cst[1:] if len(r) > 3 and r[3] == DIST}
    orphan = []
    for r in pts[1:]:
        if len(r) < 5 or r[3] != DIST:
            continue
        name, kind, addr = clean(r[0]), clean(r[1]), clean(r[2])
        kind = kind.replace("社區照顧關懷據點", "").strip() or "據點"
        mm = re.search(r"文山區(\S{1,3}里)", addr)
        p = {"name": name, "kind": kind, "addr": addr.replace("臺北市文山區", ""),
             "c": re.sub(r"[（(].*?[）)]|\s", "", name) in cnames}
        if mm and mm.group(1) in vill:
            vill[mm.group(1)]["pts"].append(p)
        else:
            orphan.append(p)

    out = {
        "updated": datetime.date.today().isoformat(),
        "pop_month": "%d 年 %d 月" % (y, m),
        "hist_labels": ["%d/%d" % k for k in marks],
        "district": "文山區",
        "villages": sorted(vill.values(), key=lambda v: -v["a65"]),
        "no_village": orphan,
        "c_total": sum(1 for r in cst[1:] if len(r) > 3 and r[3] == DIST),
        "sources": [
            {"t": "臺北市各里人口數按年齡分", "u": "https://data.gov.tw/dataset/136896", "f": "每月更新"},
            {"t": "臺北市銀髮族服務：社區照顧關懷據點", "u": "https://data.gov.tw/dataset/121285", "f": "不定期更新"},
            {"t": "臺北市 C 級單位一覽表", "u": "https://data.gov.tw/dataset/135497", "f": "每年更新"},
        ],
    }
    with open("data/wenshan.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("ok", out["pop_month"], len(out["villages"]), "里", sum(len(v["pts"]) for v in out["villages"]), "據點", len(orphan), "未歸里")


if __name__ == "__main__":
    main()
