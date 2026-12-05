# 智能任務排程器 v2 (Smart Task Scheduler)

根據**難易度**、**預估時間**、**個人/小組**、**截止日期**，再加上你是**早上型還是晚上型**，自動幫你排出比較合理的時間表。

支援三種使用方式：

| 方式 | 檔案 | 說明 |
|------|------|------|
| 命令列（美化版） | `scheduler.py` | 用 Rich 做的漂亮終端介面，功能最完整 |
| 網頁版 | `app.py` | Streamlit 網頁，點擊就能用 |
| 桌面置頂看板 | `desktop_board.py` | 永遠浮在最上層的小視窗，方便邊做事邊盯著 |

---

## 主要功能

- 第一次使用會問你是**早上型 / 晚上型 / 彈性**，高難度任務會依此安排
- 任務持久化（存在 `tasks_data.json`）
- **進度追蹤**：可隨時更新已完成小時數
- **匯出**：
  - Markdown (`.md`)
  - CSV (`.csv`)
  - iCalendar (`.ics`) → 可直接匯入 **Google Calendar / Outlook / Apple Calendar**
- 小組任務會提高優先級並建議預留緩衝
- 緊急與高難度任務額外提示

---

## 安裝

```bash
pip install -r requirements.txt
```

需要：
- `rich`（命令列美化）
- `streamlit`（網頁版）

`desktop_board.py` 只用 Python 內建的 `tkinter`，不需額外安裝。

---

## 使用方式

### 1. 命令列版（推薦日常使用）

```bash
python scheduler.py
```

會出現選單，可新增任務、產生時間表、更新進度、匯出等。

### 2. 網頁版

```bash
streamlit run app.py
```

瀏覽器會自動打開，操作更直觀。

### 3. 桌面置頂小看板

```bash
python desktop_board.py
```

會跳出一個**永遠在最上層**的小視窗，顯示目前未完成任務與總進度。  
適合一邊做事一邊盯著。雙擊任務可快速標記完成。

> 注意：看板讀取的是同一個 `tasks_data.json`，請先用命令列或網頁版新增任務。

---

## 排程邏輯簡述

| 因素 | 影響 |
|------|------|
| 截止日期 | 越近分數越高（已過期最高） |
| 難易度 | 早上型 → 高難度排前面；晚上型 → 高難度排後面 |
| 預估時間 | 長時間任務優先，避免被切太碎 |
| 小組任務 | 需要協調，稍微提高優先級 |
| 進行中 | 已經開始的任務會提高優先 |

---

## 檔案說明

```
smart-task-scheduler/
├── scheduler.py        # 命令列主程式（Rich）
├── app.py              # Streamlit 網頁版
├── desktop_board.py    # 桌面置頂看板
├── tasks_data.json     # 執行後自動產生的資料檔（不要刪）
├── requirements.txt
├── LICENSE
└── README.md
```

---

## 授權

MIT License — 歡迎隨便改、隨便用。

Made with ❤️ for students & busy people.
