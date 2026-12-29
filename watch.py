"""檢查排程沒辦法自動改的資料，有變動或到期時，在自己的 repository 開一則提醒（issue）。

用法： python scripts/watch.py            正式執行，需要 GITHUB_TOKEN、GITHUB_REPOSITORY（GitHub 排程會自動給）
      python scripts/watch.py --dry-run  只印出提醒，不開 issue、不存檔
檢查內容：
  1. 興建中路線：預計日期過了沒、維基百科的時程與站數有沒有變、多久沒確認進度
  2. 列車：維基百科的規格有沒有變
  3. 高雄捷運、台中捷運出口：官網車站頁的出口說明還在不在
  4. 自動更新本身：有沒有失敗、上游多久沒更新、有沒有還沒收錄的新路線
上次看到的內容存在 scripts/state/watch.json，同一個變動只提醒一次。只用 Python 內建套件。
"""
import datetime, hashlib, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "scripts/state/watch.json"
UA = "Mozilla/5.0 (compatible; metro-site-check/1.0)"
MARK = "<!-- metro-watch -->"
MISS_LIMIT = 3                 # 連續幾次讀不到才提醒
STALE = 180                    # 幾天沒確認就提醒
REPO, BRANCH = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_REF_NAME") or "main"
TRAIN_ROWS = ("in service", "manufacturer", "constructed", "entered service", "refurbished", "number built", "number in service",
              "formation", "capacity", "car length", "width", "maximum speed", "rolling stock")
LINE_ROWS = ("status", "stations", "planned opening", "opened", "opening", "line length", "termini", "rolling stock", "commenced")


def today():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()


DOWN = {}                      # 主機 → 連續失敗次數，連不上就別一頁一頁等


def get(url, tries=2):
    host = urllib.parse.urlsplit(url).netloc
    if DOWN.get(host, 0) >= 3: raise ConnectionError("這個網站連不上，略過其餘頁面")
    try: text = fetch(url, tries)
    except Exception:
        DOWN[host] = DOWN.get(host, 0) + 1; raise
    DOWN[host] = 0
    return text


def fetch(url, tries):
    p = urllib.parse.urlsplit(url)
    url = urllib.parse.urlunsplit(p._replace(path=urllib.parse.quote(p.path, safe="/%()"), query=urllib.parse.quote(p.query, safe="=&%")))
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "zh-TW"}), timeout=20) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == tries - 1: raise
            time.sleep(3 * (i + 1))


class Tables(HTMLParser):
    """取出每一列表格：(是否在資訊框, [儲存格文字])。略過註腳與樣式。"""
    VOID = {"br", "img", "hr", "input", "meta", "link", "wbr", "area", "col", "source", "track"}

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.rows, self.stack, self.skip, self.info, self.row, self.cell, self.saved = [], [], 0, 0, None, None, []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            if self.cell is not None and not self.skip: self.cell.append(" ")
            return
        cls = dict(attrs).get("class") or ""
        skip, info = tag in ("style", "script", "sup"), tag == "table" and "infobox" in cls
        self.stack.append((tag, skip, info)); self.skip += skip; self.info += info
        if tag == "table": self.saved.append((self.row, self.cell)); self.row = self.cell = None
        elif tag == "tr": self.row = []
        elif tag in ("td", "th") and self.row is not None: self.cell = []
        elif self.cell is not None: self.cell.append(" ")

    def handle_endtag(self, tag):
        if not any(t == tag for t, *_ in self.stack): return
        while self.stack:
            t, skip, info = self.stack.pop(); self.skip -= skip
            if t in ("td", "th") and self.cell is not None and self.row is not None:
                self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip()); self.cell = None
            if t == "tr" and self.row:
                self.rows.append((bool(self.info), self.row)); self.row = None
            if t == "table": self.row, self.cell = self.saved.pop()
            self.info -= info
            if t == tag: break

    def handle_data(self, d):
        if self.cell is not None and not self.skip: self.cell.append(d)


def wiki_facts(url, kind):
    """維基百科頁面裡值得盯的事實。kind：line 或 train。"""
    page = urllib.parse.unquote(url.split("/wiki/")[1])
    q = urllib.parse.urlencode({"action": "parse", "page": page, "prop": "text", "redirects": 1, "format": "json", "formatversion": 2})
    d = json.loads(get("https://en.wikipedia.org/w/api.php?" + q))
    if "parse" not in d: raise ValueError(d.get("error", {}).get("info", "沒有內容"))
    out, want = {}, TRAIN_ROWS if kind == "train" else LINE_ROWS
    for info, cells in Tables(d["parse"]["text"]).rows:
        if info and len(cells) == 2 and any(cells[0].lower().startswith(w) for w in want):
            out[cells[0]] = cells[1]
        elif kind == "line" and not info and len(cells) > 2:       # 車站表：有未來年份的列
            years = sorted({y for y in re.findall(r"\b20\d\d\b", " ".join(cells)) if y >= "2026"})      # 固定從 2026 起，跨年才不會誤報
            code = re.search(r"\b[A-Z]{1,3}\d{1,2}[A-Za-z]?\b", " ".join(cells[:2]))
            if years and code: out["車站 " + code[0]] = "、".join(years)
    if not out: raise ValueError("頁面格式變了，找不到資料")
    return out


def page_text(url):
    t = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", get(url))
    return re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", " ", t)))


def words(group):
    return sorted({re.sub(r"\s+", "", w) for r in group["rows"] for w in re.split("[、，]", r[1]) if len(re.sub(r"\s+", "", w)) >= 2})


class Watch:
    def __init__(self, state, load):
        self.s, self.items, self.load = state, [], load
        for k in ("wiki", "exits", "miss", "told"): state.setdefault(k, {})
        self.status = {}

    def tell(self, key, title, body, path=None):
        """key 相同的只提醒一次。"""
        h = hashlib.sha1(key.encode()).hexdigest()[:12]
        if h in self.s["told"]: return
        self.items.append((h, title, body, path))

    def reach(self, key, name, ok, why="", path=None, url=""):
        if ok:
            self.s["miss"].pop(key, None); return True
        n = self.s["miss"][key] = self.s["miss"].get(key, 0) + 1
        if n == MISS_LIMIT:
            self.tell(f"miss:{key}:{today()}", f"讀不到{name}", f"已經連續 {n} 次讀不到，這部分暫時不會自動提醒，請偶爾自己看一下：{url}\n\n原因：{why}", path)
        return False

    def dates(self):
        t = today()
        plan = self.load("data/plan.json"); old = []
        for l in plan["lines"]:
            for d, what in l.get("check", []):
                if datetime.date.fromisoformat(d) < t:
                    self.tell(f"due:{l['id']}:{d}", f"{l['name']}：{what}的時間過了",
                              f"預計日期是 {d}。請確認是通車了還是延期。\n\n- 延期：找到 `\"id\":\"{l['id']}\"` 那一行，改 `due`（顯示的文字，目前是「{l['due']}」）、`asof` 和 `check` 裡的日期。\n- 通車了：要把路線移到營運中的地圖，這會動到程式，請把這則提醒貼給 Claude 處理。\n\n目前的來源：{l['src'][0][1]}", "data/plan.json")
            y, m = map(int, l["asof"].split("/"))
            days = (t - datetime.date(y, m, 1)).days
            if days > STALE: old.append((l, days))
        if old:
            self.tell("stale:" + ",".join(f"{l['id']}{l['asof']}" for l, _ in old) + f":{max(d for _, d in old) // STALE}", "這些興建中路線超過半年沒確認進度",
                      "請看來源有沒有新的進度，改 `prog`（進度百分比，不知道就填 null）、`due` 和 `asof`。沒有變也請把 `asof` 改成現在的年月，之後半年就不會再提醒。\n\n" +
                      "\n".join(f"- `\"id\":\"{l['id']}\"` {l['name']}：進度 {str(l['prog']) + '%' if l['prog'] is not None else '查無'}，{l['due']}（{l['asof']}）　[來源]({l['src'][0][1]})" for l, _ in old), "data/plan.json")
        checked = datetime.date.fromisoformat(self.s.setdefault("exits_checked", t.isoformat()))
        n = (t - checked).days // STALE
        if n: self.tell(f"exits-stale:{checked}:{n}", "出口的電梯與電扶梯超過半年沒確認", "自動檢查只看得出出口增減和名稱變動，看不出電梯、電扶梯有沒有改。有空時請抽查幾站官網的車站頁，網址在檔案裡的 `src`。", "scripts/manual/exits.json")

    def wiki(self):
        jobs = {}
        for l in self.load("data/plan.json")["lines"]:
            if l.get("watch"): jobs.setdefault((l["watch"], "line"), []).append((l["id"], l["name"]))
        for x in self.load("data/trains.json"): jobs.setdefault((x["src"], "train"), []).append((x["id"], x["name"]))
        ok = 0
        for (url, kind), who in jobs.items():
            names, path = "、".join(n for _, n in who), "data/plan.json" if kind == "line" else "data/trains.json"
            key = kind + " " + url
            try: new = wiki_facts(url, kind)
            except Exception as e:
                self.reach(key, f"「{names}」的維基百科頁", False, f"{type(e).__name__} {e}", path, url); continue
            self.reach(key, "", True); ok += 1
            old = self.s["wiki"].get(key); self.s["wiki"][key] = new
            if old is None or old == new: continue
            diff = [f"- {k}：{old.get(k, '（沒有）')} → {new.get(k, '（拿掉了）')}" for k in dict.fromkeys([*old, *new]) if old.get(k) != new.get(k)]
            more = f"\n- 還有 {len(diff) - 15} 項" if len(diff) > 15 else ""
            how = "要改的話，找到下列項目：" + "、".join(f"`\"id\":\"{i}\"`" if kind == "line" else f"`\"id\": \"{i}\"`" for i, _ in who)
            how += "，時程是 `due` 和 `check`，站數是 `n`，長度是 `km`。" if kind == "line" else "，數量是 `sets` 和 `cars`，載客量是 `cap`，最高速度是 `vmax`。"
            self.tell(f"wiki:{key}:{json.dumps(new, sort_keys=True, ensure_ascii=False)}", f"{names}：維基百科的資料變了",
                      "\n".join(diff[:15]) + more + f"\n\n維基百科任何人都能改，請先對照新聞或官網再決定要不要改。{how}\n\n頁面：{url}", path)
            time.sleep(1)
        self.status["維基百科（興建中路線、列車）"] = (ok, len(jobs))

    def exits(self):
        count = {}
        for g in self.load("scripts/manual/exits.json"):
            name = g.get("name") or g["uid"][1:] + " 站"; op = g["op"]
            c = count.setdefault(op, [0, 0, g["src"]]); c[1] += 1
            known = words(g)
            try: text = page_text(g["src"])
            except Exception as e:
                c.append(f"{type(e).__name__} {e}"); continue
            hit = [w for w in known if w in text]
            nums = sorted(set(re.findall(r"出(?:入)?口(\d+)", text)), key=int)
            base = self.s["exits"].get(g["src"])
            if not hit and base is None: c.append("網頁裡找不到出口說明"); continue
            c[0] += 1
            # 比對基準：上次看得到的說明。exits.json 改過就重新記
            sig = hashlib.sha1(json.dumps(g["rows"], ensure_ascii=False).encode()).hexdigest()[:10]
            if base and base["sig"] == sig:
                gone, more = [w for w in base["hit"] if w not in hit], [n for n in nums if n not in base["nums"]]
                less = [n for n in base["nums"] if n not in nums]
                if gone or more or less:
                    now = {"sig": sig, "hit": hit, "nums": nums}
                    if base.get("seen") == now:      # 連續兩次都這樣才算，避免官網一時出錯
                        self.tell(f"exit:{g['src']}:{json.dumps(now, ensure_ascii=False)}", f"{op} {name}：官網的出口資料變了",
                                  "".join([f"- 官網上找不到這些說明了：{'、'.join(gone)}\n" if gone else "", f"- 多了出口：{'、'.join(more)}\n" if more else "", f"- 少了出口：{'、'.join(less)}\n" if less else ""]) +
                                  f"\n請對照[官網車站頁]({g['src']})，用這個網址在檔案裡找到這一站，改 `rows`。每個出口依序是：編號、說明、有沒有樓梯（1 或 0）、電扶梯（up、down、both、yes 或空白）、有沒有電梯（1 或 0）。", "scripts/manual/exits.json")
                        self.s["exits"][g["src"]] = now
                    else: base["seen"] = now
                else: base.pop("seen", None)
            else: self.s["exits"][g["src"]] = {"sig": sig, "hit": hit, "nums": nums}
            time.sleep(.5)
        for op, (ok, n, url, *why) in count.items():
            self.status[op + "官網車站頁"] = (ok, n)
            self.reach("exits " + op, op + "官網的車站頁", ok > n * .8, why[0] if why else "", "scripts/manual/exits.json", url)

    def upstream(self):
        meta, flow, err = self.load("data/meta.json"), self.load("data/flow.json"), ROOT / "update-error.txt"
        if err.exists():
            msg = err.read_text(encoding="utf-8")
            n = self.s["miss"]["update"] = self.s["miss"].get("update", 0) + 1
            if n >= 2: self.tell("update:" + msg, "每週自動更新停住了", f"最近 {n} 次都沒有更新成功，網站還是用舊資料，不會壞掉。這通常要改程式，請把這則提醒貼給 Claude。\n\n```\n{msg[:1500]}\n```")
        else: self.s["miss"].pop("update", None)
        for x in meta.get("unlisted", []):
            self.tell("line:" + x, f"有新路線的時刻表了：{x}", "上游已經有這條路線的時刻表，代表它可能通車了。加到地圖要改程式，請把這則提醒貼給 Claude。")
        t = today()
        y, m = map(int, flow["to"].split("-"))
        for name, d, src in (("北捷運量", datetime.date(y, m, 28), "https://github.com/Tony-Tseng-941109/taipei-metro-flow"), ("時刻表", datetime.date.fromisoformat(meta["timetable"]), "https://github.com/ctyangthu/metro-live")):
            if (t - d).days > STALE: self.tell(f"old:{name}:{d}:{(t - d).days // STALE}", f"{name}的上游超過半年沒更新", f"網站上的{name}停在 {d:%Y/%m}。整理這份資料的專案可能不再維護，要換來源請找 Claude。\n\n{src}")

    def run(self):
        first = not self.s.get("checked")
        for f in (self.dates, self.wiki, self.exits, self.upstream): f()
        if first:
            rows = "\n".join(f"- {k}：讀得到 {a}／{b} 頁{'' if a > b * .8 else '，**這部分目前沒辦法自動比對**'}" for k, (a, b) in self.status.items())
            alone = "、".join(l["name"] for l in self.load("data/plan.json")["lines"] if not l.get("watch"))
            self.items.insert(0, ("", "提醒功能已經啟用", f"以後需要你改資料時，會在這裡通知，平常不用理它。這是第一次檢查的結果：\n\n{rows}\n\n{alone}沒有可以比對的頁面，只會依日期提醒。", None))
        return self.items


def compose(items):
    out = [MARK, "這是每週檢查自動開的。處理完可以關掉，同一件事不會重複提醒。看不懂怎麼改的話，把整段貼給 Claude。", ""]
    for _, title, body, path in items:
        out += [f"## {title}", "", body, ""]
        if path: out += [f"要改的檔案：[{path}](https://github.com/{REPO}/edit/{BRANCH}/{path})", ""]
    return "\n".join(out)[:60000]


def api(method, path, data=None):
    r = urllib.request.Request("https://api.github.com/repos/" + REPO + path, method=method, data=json.dumps(data).encode() if data else None,
                               headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json", "User-Agent": UA})
    with urllib.request.urlopen(r, timeout=30) as f: return json.load(f)


def send(items):
    """已有還開著的提醒就接著留言，否則開新的。"""
    body, n = compose(items), sum(1 for i in items if i[0])
    for i in api("GET", "/issues?state=open&per_page=100"):
        if MARK in (i.get("body") or "") and "pull_request" not in i:
            api("POST", f"/issues/{i['number']}/comments", {"body": body}); return i["html_url"]
    issue = {"title": f"捷運網站：有 {n} 項資料要確認" if n else "捷運網站：提醒功能已經啟用", "body": body}
    try: return api("POST", "/issues", {**issue, "assignees": [REPO.split("/")[0]]})["html_url"]
    except urllib.error.HTTPError as e:
        if e.code != 422: raise
        return api("POST", "/issues", issue)["html_url"]        # 組織的 repository 沒辦法指派給組織


def main():
    dry = "--dry-run" in sys.argv
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    items = Watch(state, lambda p: json.loads((ROOT / p).read_text(encoding="utf-8"))).run()
    if dry: print(compose(items) if items else "沒有要提醒的事"); return
    if items:
        print("已提醒：", send(items))        # 沒送成功就會在這裡中斷，不存檔，下次再試
        for h, *_ in items:
            if h: state["told"][h] = today().isoformat()
    else: print("沒有要提醒的事")
    state["checked"] = today().isoformat()
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
