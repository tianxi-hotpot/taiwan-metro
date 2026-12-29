"""把公開資料整理成網站用的 data/*.json。

用法： python3 -I scripts/build_data.py <來源資料夾> data
來源資料夾需先 clone 下列 GitHub 專案（各專案的原始資料出處見 README）：
  ridemountainpig/tw-metro-typing、ctyangthu/metro-live、BillSavart/Taipei_MRT_Escalator_Map、
  ianlkl11234s/mini-taiwan-learning-project、siriushsu/taiwan-rail-live（只用其中的官方行駛時間資料）、
  Tony-Tseng-941109/taipei-metro-flow、a91453/railway-game-ios
需要套件：pandas、pyarrow
"""
import collections, json, re, statistics, sys
from pathlib import Path
import pandas as pd

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
J = lambda p: json.loads((SRC / p).read_text(encoding="utf-8"))
norm = lambda n: n.replace("臺", "台").strip()

# id, 營運者, 名稱, 色, metro-live 的 (op, line), 車站數由資料決定
LINES = [
    ("R", "台北捷運", "淡水信義線", "#E3002C", ("TRTC", "R")), ("G", "台北捷運", "松山新店線", "#008659", ("TRTC", "G")),
    ("O", "台北捷運", "中和新蘆線", "#F8B61C", ("TRTC", "O")), ("BL", "台北捷運", "板南線", "#0070BD", ("TRTC", "BL")),
    ("BR", "台北捷運", "文湖線", "#C48C31", ("TRTC", "BR")), ("Y", "新北捷運", "環狀線", "#FFDB00", ("NTMC", "Y")),
    ("LB", "新北捷運", "三鶯線", "#6FBBE3", ("NTMC", "LB")), ("V", "新北捷運", "淡海輕軌", "#E4572E", ("NTDLRT", "V")),
    ("K", "新北捷運", "安坑輕軌", "#B79A6E", ("NTALRT", "K")), ("A", "桃園捷運", "機場捷運", "#8246AF", ("TYMC", "A")),
    ("TG", "台中捷運", "綠線", "#79BB29", ("TMRT", "G")), ("KR", "高雄捷運", "紅線", "#E4002B", ("KRTC", "R")),
    ("KO", "高雄捷運", "橘線", "#F8981D", ("KRTC", "O")), ("C", "高雄輕軌", "環狀輕軌", "#6CB33F", ("KLRT", "C")),
]
REGION = {"TG": "tc", "KR": "kh", "KO": "kh", "C": "kh"}
TC_CODES = "103a 103 104 105 106 107 108 109 110 111 112 113 114 115 116 117 118 119".split()

# ---- 車站、站序（metro-live：2026-11 的站表與時刻） ----
M = J("metro-live/data/metro.json")
ml = {(l["op"], l["id"]): i for i, l in enumerate(M["lines"])}
uid = lambda lid, code: {"TG": "TG", "KR": "K", "KO": "K"}.get(lid, "") + code
codes, paths, idx2uid = {}, {}, {}
for lid, *_ , key in LINES:
    li = ml[key]
    paths[lid] = []
    for p in M["lines"][li]["paths"]:
        row = []
        for i in p:
            _, code, zh, en, lat, lon = M["stations"][i]
            u = uid(lid, code)
            idx2uid[i] = u
            codes[u] = dict(uid=u, code=code, line=lid, name=zh, en=en, lat=lat, lon=lon)
            row.append(u)
        paths[lid].append(row)
for u, c in zip(paths["TG"][0] if codes[paths["TG"][0][0]]["name"].startswith("北屯") else paths["TG"][0][::-1], TC_CODES):
    codes[u]["code"] = c

# ---- 站間距離（TDX 累計里程；三鶯線與 R01 用維基百科線路表、TDX 尚無里程者標記） ----
dist = {}
D = "tw-metro-typing/data/metro/"
def put(a, b, km): dist[(a, b)] = dist[(b, a)] = round(km, 3)
for f, lid in [("krtc", None), ("klrt", "C"), ("ntalrt", "K"), ("ntdlrt", "V"), ("ntmc", "Y"), ("tmrt", "TG"), ("trtc", None), ("tymc", "A")]:
    for l in J(D + f + "-station-of-line.json"):
        L = lid or ({"R": "KR", "O": "KO"}[l["LineID"]] if f == "krtc" else l["LineID"])
        cum = {uid(L, s["StationID"]): s.get("CumulativeDistance") for s in l["Stations"]}
        for path in paths[L]:
            for a, b in zip(path, path[1:]):
                if cum.get(a) is not None and cum.get(b) is not None:
                    d = abs(cum[b] - cum[a])
                    if 0.2 < d < 9 and (a, b) not in dist: put(a, b, d)
put("R22", "R22A", 1.03); put("G03", "G03A", 1.94)
LB = [1.005, 1.417, 1.397, .926, .941, 1.192, 2.980, .783, .894, 1.293, .952]
for a, b, d in zip(paths["LB"][0], paths["LB"][0][1:], LB): put(a, b, d)
# 支線起點：里程從分岔站重新起算
put("O12", "O50", 1.88); put("V09", "V28", .53)

# 官方尚無里程的兩段：以座標直線距離代替，輸出時標記 est
import math
EST = set()
def crow(a, b):
    A, B, p = codes[a], codes[b], math.pi / 180
    put(a, b, round(6371 * math.hypot((B["lon"] - A["lon"]) * p * math.cos(A["lat"] * p), (B["lat"] - A["lat"]) * p), 2)); EST.add((a, b))
crow("R01", "R02"); crow("C37", "C1")

# ---- 行駛時間 ----
run = {}   # (a,b) -> [秒, 停靠秒, 來源]
name2 = collections.defaultdict(dict)
for u, s in codes.items(): name2[s["line"]][norm(s["name"])] = u
csv = pd.read_csv(SRC / "taiwan-rail-live/data/official/trtc_segment_times.csv")
clean = lambda n: norm(n.removeprefix("捷運").removesuffix("站")) if n not in ("捷運台北車站", "捷運臺北車站") else "台北車站"
RT = {"淡水-象山": "R", "北投-新北投": "R", "松山-新店": "G", "七張-小碧潭": "G", "南勢角-蘆洲": "O", "南勢角-迴龍": "O",
      "南港展覽館-頂埔": "BL", "動物園-南港展覽館": "BR", "新北產業園區-大坪林": "Y"}
miss = []
for r in csv.itertuples():
    if r.stationbus not in RT: continue
    t = name2[RT[r.stationbus]]
    a, b = t.get(clean(r.stationA)), t.get(clean(r.stationB))
    if not a or not b: miss.append((r.stationbus, r.stationA, r.stationB)); continue
    run[(a, b)] = run[(b, a)] = [int(r.traveltime), int(r.stoptime), "o"]
if miss: print("行駛時間對不到站名：", miss)
for t in J("mini-taiwan-learning-project/data/tdx_tymc/s2straveltime.json"):
    if t["TrainType"] == 1:
        for x in t["TravelTimes"]:
            run.setdefault((x["FromStationID"], x["ToStationID"]), [x["RunTime"], 0, "t"])
for f, L in [("krtc", "KR"), ("krtc", "KO"), ("krtc", "C"), ("tmrt", "TG"), ("sanying", "LB")]:
    l = next(l for l in J(f"taiwan-rail-live/data/{f}.json")["lines"] if l["id"] == L)
    t = {norm(k): v for k, v in name2[L].items()}
    fix = {"輕軌機廠站": "輕軌機廠"}
    s = [t.get(norm(fix.get(x["name"], x["name"]))) or t.get(norm(x["name"]).removesuffix("站")) for x in l["stations"]]
    for i, g in enumerate(l["segs"]):
        a, b = s[i], s[(i + 1) % len(s)]
        if a and b and g.get("run"): run[(a, b)] = run[(b, a)] = [g["run"], l["stations"][i].get("dwell") if L in ("TG", "LB") else 0, "t"]
        else: print("無站間時間", L, l["stations"][i]["name"])

# ---- 班次統計（由時刻表逐班列車） ----
WD, WE = 1 << 0, 1 << 6     # 週一、週日
svc = collections.defaultdict(lambda: collections.defaultdict(lambda: {"wd": [], "we": [], "to": collections.Counter()}))
seg = collections.defaultdict(list)
trips = collections.defaultdict(lambda: {"wd": 0, "we": 0})
for li, kind, d, pi, p, o, t0, mask in M["trips"]:
    lid = next((L[0] for L in LINES if ml[L[4]] == li), None)
    if lid is None: continue        # 本站還沒收錄的路線
    st = [idx2uid[i] for i in M["patterns"][p]]
    off = M["offsets"][o]
    if mask & WD: trips[lid]["wd"] += 1
    if mask & WE: trips[lid]["we"] += 1
    for j, u in enumerate(st):
        if j < len(st) - 1:
            s = svc[u][d]
            if mask & WD: s["wd"].append(t0 + off[j])
            if mask & WE: s["we"].append(t0 + off[j])
            s["to"][st[-1]] += 1
            seg[(u, st[j + 1])].append(off[j + 1] - off[j])
hm = lambda m: f"{int(m) // 60 % 24:02d}:{int(m) % 60:02d}"
def service(u):
    out = []
    for d in sorted(svc[u]):
        s = svc[u][d]
        if len(s["wd"]) < 3: continue
        to = [k for k, n in s["to"].most_common(3) if n > .08 * sum(s["to"].values())]
        label = ("順時針" if d == 0 else "逆時針") if codes[u]["line"] == "C" else "往" + "、".join(dict.fromkeys(codes[t]["name"] for t in to))
        h = collections.Counter(int(t) // 60 for t in s["wd"])
        out.append({"line": codes[u]["line"], "to": label, "wd": [hm(min(s["wd"])), hm(max(s["wd"])), len(s["wd"])],
                    "we": [hm(min(s["we"])), hm(max(s["we"])), len(s["we"])] if s["we"] else None,
                    "h": [h.get(i, 0) for i in range(5, 25)]})
    return out
for lid in paths:            # 沒有公布站間行駛時間的路線：用時刻表中位數
    for path in paths[lid]:
        for a, b in zip(path, path[1:]):
            if a == b: continue
            for x, y in ((a, b), (b, a)):
                if (x, y) not in run and seg.get((x, y)): run[(x, y)] = [round(statistics.median(seg[(x, y)]) * 60), 0, "s"]

# ---- 合併轉乘站 ----
GROUP = {"tp": "tp", "tc": "tc", "kh": "kh"}
stations, of = {}, {}
for lid, *_ in LINES:
    reg = REGION.get(lid, "tp")
    for path in paths[lid]:
        for u in path:
            if u in of: continue
            key = (reg, norm(codes[u]["name"]))
            s = stations.setdefault(key, {"id": u, "name": codes[u]["name"], "en": codes[u]["en"], "r": reg, "codes": [], "lat": codes[u]["lat"], "lon": codes[u]["lon"]})
            s["codes"].append([u, codes[u]["code"], lid]); of[u] = s["id"]
S = {s["id"]: s for s in stations.values()}

# ---- 地址與行政區（TDX） ----
for f, L in [("krtc", "K"), ("klrt", ""), ("ntalrt", ""), ("ntdlrt", ""), ("ntmc", ""), ("tmrt", "TG"), ("trtc", ""), ("tymc", "")]:
    for x in J(D + f + "-station.json"):
        u = L + x["StationID"]
        if u in of:
            s = S[of[u]]
            s.setdefault("addr", (x.get("StationAddress") or "").lstrip("0123456789 "))
            if x.get("LocationTown"): s.setdefault("town", x["LocationCity"] + x["LocationTown"])

for L, town in (("V", "新北市淡水區"), ("K", "新北市新店區"), ("LB", "")):
    for u in {u for p in paths[L] for u in p}:
        if town: S[of[u]].setdefault("town", town)
S[of["R01"]].setdefault("town", "臺北市信義區")
# TDX 的台北小城座標與下一站幾乎重疊，改用另一份 TDX 路線檔的座標
for x in J("taiwan-rail-live/data/ntalrt.json")["lines"][0]["stations"]:
    if x["name"] == "台北小城": S[of["K03"]].update(lat=x["lat"], lon=x["lon"])

# ---- 通車日 ----
def span(L, table):
    for a, b, d in table:
        p = next(p for p in paths[L] if a in p and b in p); i, j = sorted((p.index(a), p.index(b)))
        for u in p[i:j + 1]: codes[u].setdefault("open", d)
span("R", [("R01", "R01", "2026-08-30"), ("R02", "R06", "2013-11-24"), ("R07", "R07", "2012-09-30"), ("R08", "R09", "1998-12-24"), ("R10", "R10", "1997-12-25"), ("R11", "R28", "1997-03-28"), ("R22A", "R22A", "1997-03-28")])
span("G", [("G01", "G08", "1999-11-11"), ("G09", "G10", "1998-12-24"), ("G11", "G11", "2000-08-31"), ("G12", "G12", "1999-12-24"), ("G13", "G19", "2014-11-15"), ("G03A", "G03A", "2004-09-29")])
span("O", [("O01", "O05", "1998-12-24"), ("O06", "O06", "2012-09-30"), ("O07", "O12", "2010-11-03"), ("O13", "O19", "2012-01-05"), ("O20", "O21", "2013-06-29"), ("O50", "O54", "2010-11-03")])
span("BL", [("BL01", "BL01", "2015-07-06"), ("BL02", "BL07", "2006-05-31"), ("BL08", "BL09", "2000-08-31"), ("BL10", "BL18", "1999-12-24"), ("BL19", "BL21", "2000-12-30"), ("BL22", "BL22", "2008-12-25"), ("BL23", "BL23", "2011-02-27")])
span("BR", [("BR01", "BR12", "1996-03-28"), ("BR13", "BR24", "2009-07-04")])
span("Y", [("Y07", "Y20", "2020-01-31")]); span("LB", [("LB01", "LB12", "2026-06-30")]); span("K", [("K01", "K09", "2023-02-10")])
span("V", [("V01", "V11", "2018-12-24"), ("V28", "V26", "2020-11-15")]); span("A", [("A1", "A21", "2017-03-02"), ("A22", "A22", "2023-07-31")])
span("TG", [(paths["TG"][0][0], paths["TG"][0][-1], "2021-04-25")])
span("KR", [("KR3", "KR23", "2008-03-09"), ("KR24", "KR24", "2012-12-23"), ("KRK1", "KRK1", "2024-06-30")]); span("KO", [("KO1", "KOT1", "2008-09-14")])
span("C", [("C1", "C4", "2015-10-16"), ("C5", "C8", "2016-06-26"), ("C9", "C12", "2017-06-30"), ("C13", "C14", "2017-09-26"), ("C15", "C17", "2021-01-12"), ("C18", "C20", "2021-12-16"), ("C21A", "C24", "2022-10-05"), ("C25", "C31", "2024-01-01"), ("C32", "C37", "2021-01-12")])

# ---- 出口 ----
E = J("Taipei_MRT_Escalator_Map/src/data/network.json")["stations"]
for x in E.values():
    if x["source"] == "none": continue
    for c in x["codes"]:
        if c in of:
            s = S[of[c]]; op = x["operator"].replace("臺", "台")
            rows = [[e["id"], e["description"], int(e["stairs"]), "/".join(e["escalators"]), int(e["elevator"])] for e in x["exits"]]
            grp = next((g for g in s.setdefault("exits", []) if g["op"] == op), None)
            if grp is None: s["exits"].append({"op": op, "rows": rows})
            elif len(rows) > len(grp["rows"]): grp["rows"] = rows
            break

# 高雄、台中：官網車站頁逐站整理
for g in json.loads((Path(__file__).parent / "manual/exits.json").read_text(encoding="utf-8")):
    s = S.get(of.get(g["uid"])) if "uid" in g else next((s for s in S.values() if s["r"] == "tc" and norm(s["name"]) == norm(g["name"])), None)
    if s is None: print("出口對不到", g); continue
    s.setdefault("exits", []).append({"op": g["op"], "src": g["src"], "rows": g["rows"]})

# ---- 運量（進站＋出站，日均） ----
RIDE = collections.defaultdict(list)     # station id -> [{op, avg, period, note}]
R = "railway-game-ios/RailwayGameApp/Resources/RealRailways/"
def by_name(lids):
    return {norm(codes[u]["name"]).removesuffix("站"): of[u] for L in lids for p in paths[L] for u in p}
def when(d):       # 統計期間的文字
    a, b = (d["period"][k].replace("-", "") for k in ("from", "to"))
    full = a[:4] == b[:4] and a[4:] == "0101" and b[4:] == "1231"
    if d.get("months"):
        y = d["months"][0][:4]; m = [int(x[5:]) for x in d["months"]]
        return f"{y}/{m[0]}–{m[-1]}" if m == list(range(m[0], m[-1] + 1)) else f"{y} 年 {len(m)} 個月"
    return f"{a[:4]} 年" if full else f"{a[:4]}/{int(a[4:6])}–{b[:4]}/{int(b[4:6])}"
def add(f, lids, op, note=lambda d: ""):
    t = by_name(lids); data = J(R + f); period = when(data); note = note(data)
    for n, v in data["riders"].items():
        k = norm(n).removesuffix("站")
        if k not in t: print("運量對不到", f, n); continue
        r = {"op": op, "avg": v * 2, "p": period, "n": note}
        if "exits over" in data["measure"]: r["out"] = v           # 來源只有出站
        RIDE[t[k]].append(r)
add("krtc_ridership.json", ["KR", "KO"], "高雄捷運")
add("tymc_ridership.json", ["A"], "桃園捷運")
add("tmrt_ridership.json", ["TG"], "台中捷運", lambda d: "官方只公布其中幾個月的出站量，這裡以出站量乘二估算" if "exits over" in d["measure"] else "")
add("ntmc_circular_ridership.json", ["Y"], "環狀線")
add("ntdlrt_ridership.json", ["V"], "淡海輕軌")
add("ntalrt_ridership.json", ["K"], "安坑輕軌")
add("sanying_ridership.json", ["LB"], "三鶯線", lambda d: "通車初期，7、8 月為免費試乘" if "2026-07" in d.get("months", []) else "")

def split_krtc():
    """高雄捷運：官方的入站、出站檔。和上面的合計逐站核對，對得上才採用。抓不到就沿用上次的。"""
    period = json.loads((SRC / R / "krtc_ridership.json").read_text(encoding="utf-8"))["period"]
    year = int(period["from"][:4]); got = {}
    for way in ("in", "out"):
        f = SRC / f"kcg/{way}.csv"
        if not f.exists(): return "沒有官方進出站檔"
        for enc in ("utf-8-sig", "cp950"):
            try: t = pd.read_csv(f, encoding=enc, dtype=str); break
            except UnicodeDecodeError: continue
        else: return "檔案編碼看不懂"
        col = next((c for c in t.columns if "年" in c), None)
        if col is None: return "找不到年份欄"
        y = t[col].str.extract(r"(\d{2,4})")[0].astype(float)
        t = t[(y == year) | (y == year - 1911)]
        if t.empty: return f"沒有 {year} 年"
        days = 366 if year % 4 == 0 else 365
        for c in t.columns:
            m = re.match(r"\s*(RK\d+|OT\d+|[RO]\d+A?)", c)
            if m and "K" + m[1] in of:
                n = pd.to_numeric(t[c].str.replace(",", ""), errors="coerce").sum() / days
                sid = of["K" + m[1]]; got.setdefault(sid, {})[way] = round(n)
    rides = {sid: r for sid, rs in RIDE.items() for r in rs if r["op"] == "高雄捷運"}
    wrong = [S[s]["name"] for s, r in rides.items() if set(got.get(s, {})) != {"in", "out"} or abs(sum(got[s].values()) - r["avg"]) > max(4, r["avg"] * .01)]
    if wrong: return f"和合計對不上，不採用：{wrong[:5]}"
    for s, r in rides.items(): r.update(got[s])
    return "採用官方進出站檔"
print("高雄捷運進出站：", split_krtc())
if (OUT / "stations.json").exists():
    for s in json.loads((OUT / "stations.json").read_text(encoding="utf-8")):
        for r in s["ride"]:
            for q in RIDE.get(s["id"], []):
                if "in" in r and "in" not in q and all(q[k] == r[k] for k in ("op", "avg", "p")): q.update({"in": r["in"], "out": r["out"]})

F = SRC / "taipei-metro-flow/app/data"
t = by_name(["R", "G", "O", "BL", "BR"])
day = pd.read_parquet(F / "station_hour_daily.parquet", columns=["date", "hour", "station", "entries", "exits"])
day["date"] = pd.to_datetime(day["date"])
dd = day.groupby(["station", "date"], observed=True)[["entries", "exits"]].sum().reset_index()
dd["t"] = dd.entries + dd.exits; dd["y"] = dd.date.dt.year; dd["m"] = dd.date.dt.strftime("%Y-%m")
avg = pd.read_parquet(F / "station_hour_avg.parquet")
months = sorted(dd.m.unique()); trtc = {}; LAST = months[-1]
FY = max(y for y, g in dd.groupby("y") if g.date.nunique() > 360)      # 最近一個完整年度
for n, g in dd.groupby("station", observed=True):
    k = norm(str(n)).removesuffix("站")
    if k not in t: continue
    g = g[g.t > 0]
    if k == "廣慈/奉天宮": g = g[g.date >= "2026-08-30"]
    if g.empty: continue
    yr = g.groupby("y").t.mean(); yi = g.groupby("y").entries.mean(); mo = g.groupby("m").t.mean(); top = g.loc[g.t.idxmax()]
    sid = t[k]
    y25 = g[g.y == FY]
    base = y25 if len(y25) > 300 else g[g.m == LAST]
    rec = {"b": int(FY if len(y25) > 300 else LAST[:4]), "y": {int(a): round(b) for a, b in yr.items()}, "yi": {int(a): round(b) for a, b in yi.items()}, "m": [round(mo[a]) if a in mo else None for a in months],
           "in": round(base.entries.mean()), "out": round(base.exits.mean()), "top": [top.date.strftime("%Y-%m-%d"), int(top.t), int(top.entries)]}
    a = avg[(avg.station == n) & (avg.year == (FY if len(y25) > 300 else int(LAST[:4])))]
    for key, typ in (("hw", "工作日"), ("hh", "放假日")):
        q = a[a.day_type == typ].set_index("hour")
        rec[key] = [[round(q.entries.get(h, 0)) for h in range(24)], [round(q.exits.get(h, 0)) for h in range(24)]]
    trtc[sid] = rec
    full = len(y25) > 300
    RIDE[sid].insert(0, {"op": "台北捷運", "avg": round(base.t.mean()), "in": rec["in"], "out": rec["out"], "p": f"{FY} 年" if full else f"{LAST[:4]}/{int(LAST[5:])}", "n": "" if full or k != "廣慈/奉天宮" else "2026/8/30 通車" + ("，當月免費搭乘" if LAST == "2026-09" else "")})
sysd = pd.read_parquet(F / "system_daily.parquet"); sysd["date"] = pd.to_datetime(sysd["date"])
sy = sysd.groupby(sysd.date.dt.year).entries.mean(); st = sysd.sort_values("entries").tail(10)[::-1]

# ---- 輸出 ----
order = {}
for s in S.values():
    s["codes"] = [[u, c, L, codes[u].get("open", "")] for u, c, L in s["codes"]]
    s["svc"] = [x for u, *_ in s["codes"] for x in service(u)]
    s["ride"] = RIDE.get(s["id"], [])
def links():
    out = []
    for L in paths:
        seen = set()
        for p in paths[L]:
            for a, b in zip(p, p[1:]):
                if a == b or (b, a) in seen or (a, b) in seen: continue
                seen.add((a, b)); f, r = run.get((a, b)), run.get((b, a))
                if (a, b) not in dist: print("缺距離", a, b)
                out.append([L, a, b, dist.get((a, b)), f and f[0], r and r[0], (f or [0, 0])[1] or 0, (f or [0, 0, ""])[2], int((a, b) in EST or (b, a) in EST)])
    return out
lk = links()
lines = []
for lid, op, name, color, key in LINES:
    li = ml[key]; seglist = [x for x in lk if x[0] == lid]
    u = {a for p in paths[lid] for a in p}
    ids = sorted({of[a] for a in u})
    tag = {"Y": "環狀線", "LB": "三鶯線", "V": "淡海輕軌", "K": "安坑輕軌", "A": "桃園捷運", "TG": "台中捷運"}.get(lid)
    ride = tag and round(sum(x["avg"] for i in ids for x in RIDE[i] if x["op"] == tag) / 2)
    # 班距：取最忙的一站一向，平日尖峰與離峰每小時班次
    best = max((x for a in sorted(u) for x in service(a)), key=lambda x: x["wd"][2])
    lines.append({"id": lid, "op": op, "name": name, "color": color, "r": REGION.get(lid, "tp"), "paths": [[a for a in p] for p in paths[lid]],
                  "n": len(u), "km": round(sum(x[3] or 0 for x in seglist), 2), "trips": trips[lid], "est": M["lines"][li]["est"] or lid == "LB",
                  "ride": ride, "peak": max(best["h"]), "off": round(statistics.median(best["h"][5:11])), "open": min(codes[a]["open"] for a in u)})
w = lambda n, o: (OUT / n).write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
def rows(n, o): (OUT / n).write_text("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in o) + "\n]\n", encoding="utf-8")
rows("lines.json", lines); rows("stations.json", list(S.values())); rows("links.json", lk)
w("flow.json", {"fy": int(FY), "to": LAST, "months": months, "sys": {int(a): round(b) for a, b in sy.items()}, "sysTop": [[r.date.strftime("%Y-%m-%d"), int(r.entries)] for r in st.itertuples()], "st": trtc})
meta = json.loads((OUT / "meta.json").read_text(encoding="utf-8")) if (OUT / "meta.json").exists() else {}
unlisted = [f'{x["op"]} {x["id"]}' for x in M["lines"] if (x["op"], x["id"]) not in {l[4] for l in LINES}]
if unlisted: print("時刻表裡有本站還沒收錄的路線：", unlisted)
w("meta.json", {**{k: v for k, v in meta.items() if k != "unlisted"}, "timetable": M["updated"], **({"unlisted": unlisted} if unlisted else {})})
print(len(S), "站", len(lk), "區間")
