# 台灣捷運圖鑑

點路線圖上的車站，查看運量、出口、站距、行駛時間、首末班車與班次。另有排行榜、兩站距離、路線、列車與興建中路線頁。涵蓋台北、新北、桃園、台中、高雄的捷運與輕軌，共 14 條路線、263 站。

純靜態網站，不需要後端、金鑰或建置步驟。

## 部署到 GitHub Pages（含每週自動更新）

1. 在 GitHub 建立新的 repository，主要分支用 `main`。要用免費的 Pages，選 Public。
2. 到 Settings → Pages，Source 選 **GitHub Actions**。
3. 把這個資料夾裡的所有檔案上傳到最上層，`index.html` 和 `data/` 要在同一層。
4. 確認 `.github/workflows/update.yml` 也在。`.github` 是隱藏資料夾，用網頁拖曳上傳可能會漏掉。漏掉時按 Add file → Create new file，檔名輸入 `.github/workflows/update.yml`，貼上檔案內容。
5. 到 Actions 頁選「更新資料並部署」，按一次 **Run workflow**。跑完後 Issues 頁會出現「提醒功能已經啟用」，裡面列出哪些來源讀得到。
6. 網站跑完就會上線，網址會是 `https://你的帳號.github.io/repository名稱/`。

之後每週二凌晨 3 點多（台灣時間）會自動抓新資料、重建並部署。想立刻更新，到 Actions 頁選「更新資料並部署」，按 Run workflow。

- 抓不到資料，或新資料少了車站、出口、班次時，網站保留原本的資料。連續兩次失敗會提醒你。
- 要改時間，修改 `update.yml` 裡的 `cron`，時間是 UTC。
- Public repository 連續 60 天沒有任何活動，GitHub 會停用排程，到 Actions 頁重新啟用即可。
- 不想要自動更新，刪掉 `update.yml`，把 Pages 的 Source 改成 **Deploy from a branch**，選 `main` 和 `/ (root)`。

## 在自己電腦預覽

直接點兩下 `index.html` 會讀不到資料，因為瀏覽器不允許本機檔案互相讀取。請在這個資料夾執行：

```
python -m http.server
```

再打開 <http://localhost:8000>。

## 檔案

| 檔案 | 內容 |
|---|---|
| `index.html` | 整個網站的畫面與程式 |
| `data/lines.json` | 路線：顏色、站序、里程、班次 |
| `data/stations.json` | 車站：代碼、地址、啟用日、出口、首末班車 |
| `data/links.json` | 相鄰兩站的里程與行駛時間 |
| `data/flow.json` | 各站歷年與分時運量 |
| `data/map.json` | 路線圖的座標 |
| `data/trains.json` | 列車型號與規格 |
| `data/plan.json` | 興建中路線：車站、進度、時程、來源、地圖座標 |
| `data/meta.json` | 頁尾顯示的整理日期、時刻表版本 |
| `scripts/update.py` | 下載、重建並檢查資料 |
| `scripts/watch.py` | 檢查要人工改的資料，開提醒 |
| `scripts/state/` | 上次檢查看到的內容，執行後自動產生 |
| `scripts/manual/exits.json` | 高雄捷運、台中捷運的出口 |
| `.github/workflows/update.yml` | 每週更新與部署的排程 |

## 哪些資料會自動更新

| 資料 | 更新方式 |
|---|---|
| 運量、班次、首末班車、站距、行駛時間、北捷與桃捷出口 | 每週自動檢查，上游有新資料才會變 |
| 興建中路線、列車規格、高雄與台中捷運出口 | 不會自動改，需要改的時候會提醒你 |

## 什麼時候要自己改

不用記。每週的排程會檢查，需要你動手時在這個 repository 的 **Issues** 開一則提醒並指派給你，GitHub 會照你的通知設定通知你。沒收到就不用管。

| 會提醒的情況 | 要改的檔案 |
|---|---|
| 興建中路線的預計日期過了 | `data/plan.json` |
| 維基百科上興建中路線的時程、站數或長度變了 | `data/plan.json` |
| 興建中路線超過半年沒確認進度 | `data/plan.json` |
| 維基百科上列車的數量、載客量、速度等變了 | `data/trains.json` |
| 高雄捷運、台中捷運官網的出口增減或名稱變了（連續兩週都一樣才算） | `scripts/manual/exits.json` |
| 自動更新連續兩次失敗、上游半年沒更新、有新路線的時刻表 | 要改程式，貼給 Claude |

提醒會寫出什麼變了、要改哪個檔案的哪一項，附上編輯連結。看不懂就把整段貼給 Claude。處理完關掉即可，同一件事只提醒一次。

檢查不到的部分：

- 工程進度百分比，以及岡山路竹延伸線、汐東線、小港林園線，沒有可以比對的頁面，只靠到期與半年提醒。
- 看不出出口的電梯、電扶梯有沒有改，每半年提醒抽查一次。
- 官網或維基百科連續三次讀不到時，也會提醒你。

## 資料從哪裡來

自動更新讀的是下列公開專案整理好的資料，不是直接連各捷運公司，所以更新速度看這些專案：

- [Tony-Tseng-941109/taipei-metro-flow](https://github.com/Tony-Tseng-941109/taipei-metro-flow)：北捷運量
- [a91453/railway-game-ios](https://github.com/a91453/railway-game-ios)：其他系統運量
- [ctyangthu/metro-live](https://github.com/ctyangthu/metro-live)：班次
- [ridemountainpig/tw-metro-typing](https://github.com/ridemountainpig/tw-metro-typing)：里程、地址
- [BillSavart/Taipei_MRT_Escalator_Map](https://github.com/BillSavart/Taipei_MRT_Escalator_Map)：北捷與桃捷出口、北北桃路線圖版面
- [ianlkl11234s/mini-taiwan-learning-project](https://github.com/ianlkl11234s/mini-taiwan-learning-project)：機場捷運行駛時間
- [siriushsu/taiwan-rail-live](https://github.com/siriushsu/taiwan-rail-live)：只使用其中的官方行駛時間資料

在自己電腦更新：

```
pip install pandas pyarrow
python scripts/update.py
```

新路線通車時，要在 `scripts/build_data.py` 加上路線、在 `scripts/build_map.py` 加上位置，再從 `data/plan.json` 移除。

## 已知限制

- 輕軌官網的車站頁沒有列出口，所以沒有出口數。高雄輕軌沒有各站運量。
- 高雄捷運與台中捷運的出口取自官網車站頁，2026 年 12 月整理。高雄官網只標電梯與電扶梯。
- 進站與出站分開的數字，台北捷運有，台中捷運只有出站，桃園與新北捷運的來源只有合計。高雄捷運的官方檔有分開，排程會自動去抓，和合計逐站對得上才採用。
- 台中捷運運量是 2025 年 7 個月的出站量乘二，屬於估算。
- 文湖線、三鶯線與台中綠線的班次依公告班距推估。
- 高雄捷運與輕軌的行駛時間以分鐘為單位，可能含停靠時間。
- 象山到廣慈/奉天宮、輕軌機廠到籬仔內的里程是直線距離估算。
- 興建中路線取自新聞、維基百科與房產網站，站名多為暫定，地圖位置是示意。

完整來源列在網站的「資料來源」頁。非官方整理，搭車請以各捷運公司公告為準。

## 授權

政府開放資料依[政府資料開放授權條款第 1 版](https://data.gov.tw/license)使用，著作權屬各提供機關。北北桃路線圖的版面與出口整理取自 Taipei MRT Escalator Map，授權全文在 `THIRD_PARTY.md`。
