"""下載最新的公開資料、重建 data/*.json，檢查沒問題才換上。GitHub 排程與本機都用這支。

用法： python scripts/update.py
沒成功時以非零結束，原因寫進 update-error.txt，由 scripts/watch.py 提醒。
需要套件：pandas、pyarrow
不會動到手動整理的 data/plan.json、data/trains.json、scripts/manual/exits.json。
"""
import concurrent.futures, datetime, json, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = "https://raw.githubusercontent.com/"
RIDE = "RailwayGameApp/Resources/RealRailways/"
METRO = "data/metro/"
SOURCES = {
    "ctyangthu/metro-live": ["data/metro.json"],
    "Tony-Tseng-941109/taipei-metro-flow": ["app/data/station_hour_daily.parquet", "app/data/station_hour_avg.parquet", "app/data/system_daily.parquet"],
    "a91453/railway-game-ios": [RIDE + f + "_ridership.json" for f in ("krtc", "tymc", "tmrt", "ntmc_circular", "ntdlrt", "ntalrt", "sanying")],
    "BillSavart/Taipei_MRT_Escalator_Map": ["src/data/network.json", "src/data/schematic.ts"],
    "ianlkl11234s/mini-taiwan-learning-project": ["data/tdx_tymc/s2straveltime.json"],
    "siriushsu/taiwan-rail-live": ["data/official/trtc_segment_times.csv", "data/krtc.json", "data/tmrt.json", "data/sanying.json", "data/ntalrt.json"],
    "ridemountainpig/tw-metro-typing": [METRO + f + s for f in ("krtc", "klrt", "ntalrt", "ntdlrt", "ntmc", "tmrt", "trtc", "tymc") for s in ("-station.json", "-station-of-line.json")],
}
# 官方檔，連不到也不影響其他資料
OPTIONAL = {"kcg/in.csv": "https://data.kcg.gov.tw/File/DirectDownload/1e595d78-2f73-4edd-9c17-7cce8c2d7ce9",
            "kcg/out.csv": "https://data.kcg.gov.tw/File/DirectDownload/70cde7b5-5b1d-48da-a27a-b85a6295b710"}
BUILT = ["lines.json", "stations.json", "links.json", "flow.json", "map.json"]


def fetch(job):
    repo, path, dest = job
    for i in range(4):
        try:
            with urllib.request.urlopen(f"{RAW}{repo}/HEAD/{path}", timeout=120) as r:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(r.read())
                return
        except Exception as e:
            if i == 3:
                raise SystemExit(f"下載失敗：{repo}/{path}：{e}")
            time.sleep(2 ** i * 2)


def fetch_optional(src):
    for name, url in OPTIONAL.items():
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r: body = r.read()
            (src / name).parent.mkdir(parents=True, exist_ok=True); (src / name).write_bytes(body)
        except Exception as e: print("略過", name, type(e).__name__, e); return


def check(new):
    """新資料明顯少掉東西時不採用，網站保留舊資料。"""
    load = lambda d, n: json.loads((d / n).read_text(encoding="utf-8"))
    old_st, new_st = load(DATA, "stations.json"), load(new, "stations.json")
    bad = []
    lost = {s["id"] for s in old_st} - {s["id"] for s in new_st}
    if lost: bad.append(f"少了車站 {sorted(lost)}")
    count = lambda st, k: sum(1 for s in st if s.get(k))
    for k, name in (("exits", "出口"), ("svc", "班次"), ("ride", "運量")):
        if count(new_st, k) < count(old_st, k): bad.append(f"有{name}資料的車站變少：{count(old_st, k)} → {count(new_st, k)}")
    if len(load(new, "links.json")) < len(load(DATA, "links.json")): bad.append("站間資料變少")
    if any(x[3] is None for x in load(new, "links.json")): bad.append("有區間缺里程")
    of, nf = load(DATA, "flow.json"), load(new, "flow.json")
    if nf["to"] < of["to"]: bad.append(f"運量月份倒退：{of['to']} → {nf['to']}")
    if len(nf["st"]) < len(of["st"]): bad.append("有運量的北捷車站變少")
    drawn = {p[0] for r in load(new, "map.json").values() for p in r["m"]}
    hidden = [s["name"] for s in new_st if not any(c[0] in drawn for c in s["codes"])]
    if hidden: bad.append(f"新車站還沒畫進路線圖：{hidden}")
    if bad: raise SystemExit("檢查沒過，保留原本的資料：\n- " + "\n- ".join(bad))


def main():
    with tempfile.TemporaryDirectory() as t:
        src, new = Path(t) / "src", Path(t) / "data"
        jobs = [(repo, p, src / repo.split("/")[1] / p) for repo, ps in SOURCES.items() for p in ps]
        with concurrent.futures.ThreadPoolExecutor(6) as ex:
            list(ex.map(fetch, jobs))
        print("下載完成，共", len(jobs), "個檔案")
        fetch_optional(src)
        shutil.copytree(DATA, new)
        run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True)
        try:
            run(ROOT / "scripts/build_data.py", src, new)
            run(ROOT / "scripts/build_map.py", src / "Taipei_MRT_Escalator_Map/src/data/schematic.ts", new)
        except subprocess.CalledProcessError as e:
            raise SystemExit(f"上游資料的格式變了，{Path(e.cmd[1]).name} 沒辦法處理，保留原本的資料")
        check(new)
        changed = [n for n in BUILT if (new / n).read_bytes() != (DATA / n).read_bytes()]
        meta = json.loads((new / "meta.json").read_text(encoding="utf-8"))
        if not changed and meta == json.loads((DATA / "meta.json").read_text(encoding="utf-8")):
            print("資料沒有變動")
            return
        meta["updated"] = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y/%m/%d")
        (new / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        for n in [*changed, "meta.json"]:
            shutil.copyfile(new / n, DATA / n)
        print("已更新：", "、".join(changed))


if __name__ == "__main__":
    err = ROOT / "update-error.txt"
    err.unlink(missing_ok=True)
    try:
        main()
    except SystemExit as e:
        err.write_text(str(e.code), encoding="utf-8")
        raise
    except Exception as e:
        err.write_text(f"更新程式出錯：{type(e).__name__}: {e}", encoding="utf-8")
        raise
