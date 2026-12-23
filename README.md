# card-localization：桌遊卡牌及規則書中文化 SKILL（Claude Code × GIMP）

讓 [Claude Code](https://code.claude.com/docs) 透過 [GIMP-MCP](https://github.com/gimp-mcp/gimp-mcp) 操作 GIMP，把**掃描的英文桌遊卡牌 PDF** 做成**中文版卡牌**：

1. 逐張找出卡片、轉正（量到 0.05° 以內）
2. 清除英文，而且依背景選方法，讓人看不出曾經有字（紋理、漸層、色條都會補回來）
3. 去除掃描時卡片下緣的黑影
4. 翻譯（或排上你提供的譯文），同一款桌遊的專有名詞全部統一
5. 用**可編輯的 GIMP 文字圖層**排上大而清楚的中文（自動挑放得下的最大字級、檢查文字對比）
6. 另存 XCF／PNG，並可「緊密排列」方便裁切、合成列印用的 PDF

規則書、說明書這類**有文字層的 PDF** 也能處理：直接讀出 PDF 裡的文字位置，清除英文、排上中文，保留插圖和版面。

> 這個 SKILL 用繁體中文和你溝通，譯文是台灣慣用的繁體中文。

---

## 目錄
- [需要準備的東西](#需要準備的東西)
- [安裝步驟](#安裝步驟)
- [確認安裝成功](#確認安裝成功)
- [開始使用](#開始使用)
- [工作流程與會問你的問題](#工作流程與會問你的問題)
- [資料夾與檔案](#資料夾與檔案)
- [常見問題](#常見問題)
- [注意事項](#注意事項)
- [SKILL 內容](#skill-內容)

---

## 需要準備的東西

| 項目 | 用途 | 測試過的版本 |
|---|---|---|
| Claude Code | 執行這個 SKILL 的 AI 助理 | — |
| GIMP 3.2 以上 | 實際修圖、排字 | 3.2.8（Windows 11） |
| uv | 下載、執行 GIMP-MCP；也可以代替 Python（見第 5 步） | 0.13 |
| GIMP-MCP（外掛＋server） | 讓 Claude 操作 GIMP | 0.10.0 |
| Python 3.10 以上＋套件 | 本機計算（找卡、去英文、排字計畫、Excel 表）。**用 uv 時不用另外安裝**，會自動下載 | 3.12、3.13（uv） |
| 思源黑體 Noto Sans TC | 中文字型 | 可變字型 NotoSansTC-VF.ttf |

主要在 **Windows 11** 上開發與實際使用；macOS、Linux 理論上可用（程式已處理路徑與字型位置），但沒有實際測試過。

---

## 安裝步驟

### 1. 安裝 Claude Code
照官方文件安裝並登入：<https://code.claude.com/docs>

### 2. 安裝 GIMP 3.2 以上
- 下載：<https://www.gimp.org/downloads/>
  - Windows：安裝程式（.exe）或 Microsoft Store 版都可以。
  - macOS：依晶片選 Apple Silicon（arm64）或 Intel（x86_64）的 .dmg。
- 安裝後**先開啟 GIMP 一次再關閉**（讓它建立設定資料夾，下一步安裝外掛會用到）。

### 3. 安裝 uv
uv 會幫你下載 GIMP-MCP 和它需要的 Python，不用另外設定。官方說明：<https://docs.astral.sh/uv/getting-started/installation/>

- Windows（PowerShell）：
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```
- macOS／Linux：
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
裝完**重新開啟終端機**，輸入 `uvx --version` 看得到版本號就成功了。

### 4. 安裝 GIMP-MCP
官方說明：<https://github.com/gimp-mcp/gimp-mcp>

1. 安裝 GIMP 外掛（GIMP 要先關閉）：
   ```
   uvx gimp-mcp-plugin@0.10.0 install-plugin
   ```
2. 把 MCP server 登記到 Claude Code（所有專案都能用就加 `-s user`）：
   ```
   claude mcp add gimp-mcp -s user -- uvx gimp-mcp-plugin@0.10.0
   ```
3. 開啟 GIMP，隨便開一張圖，選單 **工具（Tools）> MCP > Start MCP Server**。
   - 想每次開 GIMP 自動啟動：**Tools > MCP > MCP Server Settings…**，勾選「Start MCP server when GIMP launches」，重開 GIMP。
   - 預設連接埠 9877。

> **外掛和 server 的版本必須完全相同**（上面兩個指令都寫 `@0.10.0`）。這個 SKILL 用 0.10.0 測試過；GIMP-MCP 之後若有更新的版本，想改用新版時，兩個指令都換成同一個新版本號，**重開 Claude Code 和 GIMP**，並先跑一份小檔案確認。
>
> 若 GIMP 處理大檔時常常逾時，可以加大等待時間：GIMP-MCP 的 `GIMP_MCP_TIMEOUT`（秒，預設 300）、Claude Code 的 `MCP_TOOL_TIMEOUT`（毫秒）。

### 5. 本機的 Python 環境（二選一）
GIMP 端的程式用 GIMP 內建的 Python；本機另外需要一個 Python 環境做計算（找卡、去英文、排字計畫、Excel 表）。

**選項 A（建議）：用 uv，不用另外安裝 Python**
第 3 步已經裝好 uv，這一步什麼都不用做。Claude 開工時發現電腦上沒有 Python，會自動改用：
```
uv run --no-project --with-requirements requirements.txt python
```
- 第一次執行時 uv 會自動下載 Python 和所需套件（約 10 秒，需要連網），之後用快取。
- 在獨立的環境執行，不會影響你電腦上的其他 Python 程式。
- 每次執行比直接用 Python 多約 0.3 秒，整份檔案做下來差不到一分鐘。

**選項 B：已經有 Python，或想自己安裝**
- **Windows**：到 <https://www.python.org/downloads/> 下載安裝程式。
  - 安裝畫面若有「Add python.exe to PATH」選項，請勾選。
  - 裝完打開「命令提示字元」或 PowerShell，輸入 `py --version`，看到版本號就成功。
  - 之後的指令都用 `py`。（Windows 內建的 `python` 指令可能只是 Microsoft Store 的捷徑，會跳出商店，不要用它。）
- **macOS**：到 <https://www.python.org/downloads/> 下載安裝，或用 Homebrew：`brew install python`。指令用 `python3`。
- **Linux**：用系統的套件管理員安裝 `python3` 與 `python3-pip`。指令用 `python3`。

安裝套件（在這個 SKILL 的資料夾裡執行；macOS／Linux 把 `py` 換成 `python3`）：
```
py -m pip install -r requirements.txt
```
Python 和套件都裝好時，Claude 會直接用 `py`（或 `python3`），速度最快。

### 6. 安裝中文字型 Noto Sans TC
1. 下載可變字型 `NotoSansTC-VF.ttf`：
   <https://github.com/notofonts/noto-cjk/raw/main/Sans/Variable/TTF/Subset/NotoSansTC-VF.ttf>
   （字型專案頁面：<https://github.com/notofonts/noto-cjk>；也可以從 Google Fonts 下載 Noto Sans TC：<https://fonts.google.com/noto/specimen/Noto+Sans+TC>）
2. 安裝：
   - Windows：在檔案上按右鍵 →「為所有使用者安裝」。
   - macOS：按兩下 → 安裝字體。
   - Linux：放到 `~/.local/share/fonts/` 後執行 `fc-cache -f`。
3. **重開 GIMP**，字型才會出現在 GIMP 裡。

> 字型家族名稱必須是「Noto Sans TC」。另一個版本「Noto Sans CJK TC」名稱不同，GIMP 會找不到。
> 字型裝在其他位置時，可以設定環境變數 `CARD_LOC_FONT` 指向字型檔的完整路徑。

### 7. 安裝這個 SKILL
把這個儲存庫放到 Claude Code 的 skills 資料夾，資料夾名稱用 `card-localization`：

- **個人使用（所有專案都能用）**：`~/.claude/skills/card-localization/`
  - Windows 的 `~` 是使用者資料夾，例：`C:\Users\<你的名稱>\.claude\skills\card-localization\`
- **只在某個專案使用**：`<專案資料夾>/.claude/skills/card-localization/`

用 git 下載：
```
git clone https://github.com/AlvinChungTW/card-localization.git ~/.claude/skills/card-localization
```
沒有 git 的話，在 GitHub 頁面按「Code > Download ZIP」，解壓縮後把資料夾改名成 `card-localization` 放到上面的位置。

官方的 skills 說明：<https://code.claude.com/docs/en/skills>

---

## 確認安裝成功

1. **本機環境自我檢查**（不需要 GIMP）：在 SKILL 資料夾執行
   - 用 uv（選項 A）：
     ```
     uv run --no-project --with-requirements requirements.txt python tests/smoke_test.py
     ```
   - 用自己安裝的 Python（選項 B）：
     ```
     py tests/smoke_test.py
     ```
     （macOS／Linux 用 `python3`）
   它會產生假的卡牌掃描頁和假的規則書 PDF，把找卡、去英文、排字、對比檢查、Excel 表、合成 PDF、規則書流程全部跑一遍。最後印出 **ALL OK** 就代表 Python、套件、字型都裝好了；有失敗的項目會列出原因。
2. **GIMP 連線**：開啟 GIMP 並啟動 MCP Server，在 Claude Code 輸入 `/mcp`，確認 `gimp-mcp` 是 connected；或直接請 Claude「列出 GIMP 目前開啟的圖」。

---

## 開始使用

1. 建一個專案資料夾（例：`D:\桌遊中文化\`），把掃描好的英文 PDF 放進去。
2. 開啟 GIMP，確認 MCP Server 已啟動（Tools > MCP > Start MCP Server，或設定成開 GIMP 時自動啟動）。**不用自己在 GIMP 開啟 PDF**：Claude 會自己用 300 dpi 載入；你已經在 GIMP 開好也可以，Claude 會沿用。
3. 在專案資料夾開啟 Claude Code，直接說要做什麼，例如：
   - 「幫我把 角色卡.pdf 中文化」
   - 「這是 角色卡 的譯文 txt，幫我排上去」
   - 「把 規則書.pdf 中文化，只給我自己看，翻譯全權交給你」
4. Claude 會先問幾個開工問題（見下一節），之後每個大步驟都會**先做 1～2 張給你看**，你同意後才做其餘的卡。

> 掃描建議：300 dpi、彩色，卡片之間留一點空隙、盡量放正。歪一點沒關係，會自動轉正。

---

## 工作流程與會問你的問題

**開工前**（同一款桌遊問過一次就記住，下次不再問）
- 這是哪一款桌遊？（新的桌遊才問；會建立這款桌遊專屬的資料夾）
- 這次有幾個檔案、有哪些？同一款桌遊的專有名詞要全批統一。
- 專有名詞（人名、地名、遊戲術語…）要不要先讓你確認譯法？
- 完成的卡牌要不要「緊密排列」（卡與卡相接，一刀切開兩張）？
- 版面允許時要不要把中文字放大？
- 要不要合成 PDF？分開或合成一份、接續或換頁、要不要橫放？
- 括號用全形還是半形？是正式製作還是測試？

**過程中會停下來等你**
- 第一張去英文的試做結果
- 「特殊用語翻譯確認表」（Excel）：你可以改譯法、選「已確認」「沿用原文」，也可以自己新增用語
- 「翻譯對照表」（Excel）：每張卡逐句的英文原文與中文譯文，你可以直接改中文
- 排字的試排 1～2 張

**結束時**
- 你看成品；要修改就另存新版本（`_v2`），不會覆蓋舊檔
- 你說「可以移到完成了」之後歸檔：檔案資料夾搬進 `完成/`，並問你要不要刪舊版和中間檔（你同意才刪）；設定「合成一份 PDF」時，會問這是不是這款桌遊的最後一份檔案
- 整款桌遊都做完、沒有待處理的事時**結案**：桌遊資料夾改名為 `完成_<桌遊名稱>`，一眼就看得出哪些桌遊已經完成。之後要再加新檔案，可以取消結案（改回原名）

完整步驟：轉正 → 定區域 → 去英文 → 去黑影 → 存底圖 → 量版位 → 翻譯 → 兩張表 → 排字 → 存檔與驗證 → 緊密排列 → 歸檔 → 結案。每一步寫入 GIMP 後都會和本機計算結果**逐像素比對**，確認沒有錯才存檔。

---

## 資料夾與檔案

```
<專案資料夾>/
├─ <桌遊名稱>/            整款做完、結案後改名為 完成_<桌遊名稱>/
│   ├─ 完成/              完成的檔案
│   ├─ 用語表/            專有名詞用語表、特殊用語翻譯確認表、批次清單（進度與開工設定）
│   ├─ 製作筆記/          這款桌遊專屬的做法、版型程式、規則書設定
│   └─ <檔名>/            製作中的檔案（完成後搬進 完成/）
└─ 測試/                 測試用的檔案
```

每份檔案的成品：
- `<檔名>_去英文.xcf`／`_pN.png`：清除英文後的底圖
- `<檔名>_中文_v1.xcf`／`_pN.png`：中文版（文字都是可編輯的文字圖層）
- `<檔名>_中文_v1_緊密排列.xcf`／`_pN.png`：方便裁切的排列
- `<檔名>_翻譯對照表.xlsx`：逐句對照（中文只寫中文，不附英文原文；你選了「沿用原文」的名稱才保留英文）
- 合成的 PDF（依你的設定）

---

## 常見問題

**Q：smoke_test 說找不到字型？**
確認裝的是「Noto Sans TC」可變字型（`NotoSansTC-VF.ttf`），並且是「為所有使用者安裝」；或設定環境變數 `CARD_LOC_FONT` 指向字型檔。

**Q：Claude 說連不到 GIMP？**
GIMP 要開著，並且 **Tools > MCP > Start MCP Server**（或設定自動啟動）。外掛和 server 版本要相同；GIMP 升級到新的小版本（例：3.2 → 3.4）後，要重新執行 `install-plugin`。

**Q：處理到一半 GIMP 自己關掉了？**
同時開太多大型圖檔時會發生。重開 GIMP、啟動 MCP Server 後跟 Claude 說「GIMP 重開了，繼續」，它會重新載入需要的函式庫，從存好的檔案接著做。

**Q：指令逾時？**
大檔（例：幾十頁的規則書）一次處理太多頁會超過預設 300 秒。SKILL 會自動分批；仍常逾時就加大 `GIMP_MCP_TIMEOUT`。

**Q：歸檔（搬資料夾）或結案（改名）時出現「存取被拒」？**
Windows 上只要資料夾裡有檔案正被開著（PDF 閱讀器、Excel、GIMP），或有終端機停在那個資料夾裡，就不能搬移或改名。關掉這些檔案再跟 Claude 說「再試一次」；失敗時程式不會改任何東西。

**Q：Windows 上輸入 `python` 跳出 Microsoft Store？**
用 `py` 指令（Python 官方安裝程式附的啟動器）；或不裝 Python，改用 uv（安裝步驟第 5 步選項 A）。

**Q：用 uv 時第一次執行很慢、或顯示下載失敗？**
第一次要下載 Python 和套件（約 100 MB），需要連網；下載一次之後就會用快取。公司網路擋住下載時，改用選項 B 自己安裝 Python。

---

## 注意事項

- **版權**：桌遊的卡牌、規則書、圖片都受著作權保護。這個工具是讓你把**自己擁有的**遊戲做成中文版、供自己遊玩，請不要散布中文化後的官方內容。這個儲存庫只包含程式與說明，不含任何遊戲的掃描圖或翻譯。
- **用量**：卡牌及規則書中文化是很長的工作（一份檔案可能有數十張卡或數十頁、上百段文字），會使用較多的 Claude 用量。
- **原始檔案不會被改動**：每次修改都另存新版本。
- **你的檔案不會被上傳**：這個 SKILL 只在你的電腦上處理檔案。

---

## SKILL 內容

| 位置 | 內容 |
|---|---|
| `SKILL.md` | 給 Claude 的工作說明（流程、品質原則、互動方式） |
| `references/` | 各步驟細節、去英文方法、排字、翻譯、合成 PDF、規則書流程、已知陷阱 |
| `scripts/` | 通用工具：GIMP 端函式庫、找卡與轉正（外框、內部直線、文字行測角）、去英文（色條、紙面、紋理背景）、排字引擎、斷詞、對比檢查、Excel 表、用語表、批次清單（歸檔、結案）、緊密排列驗證、合成 PDF |
| `templates/` | 新版型的起點：量版位、翻譯稿、排字計畫，以及特殊去英文方法的參考程式 |
| `rulebook/` | 規則書流程 01～13（每本書一份 `book.json` 設定；03c 分段修正、11b 檢查文字壓圖、13 選用：保留的英文換回向量文字；`examples/` 選用的修補範例） |
| `tests/smoke_test.py` | 安裝後自我檢查 |

## 授權

[MIT License](LICENSE)。GIMP-MCP、GIMP、Python 套件與字型各有自己的授權，請到各自的網站查看。
