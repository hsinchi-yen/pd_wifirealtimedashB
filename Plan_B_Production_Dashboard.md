# 🚀 Plan B：輕量即時產測儀表板（Python + Web UI）

## 🎯 目標
建立一套即時產線監控 Dashboard，透過解析 Log 檔案來顯示：
- 測試數量
- 通過率（Yield）
- Fail 統計
- 工單狀態

不使用資料庫，可快速部署，並相容既有 rsync / scp 流程。

---

## 🧱 系統架構

[Tester PC #1] ─┐
                ├── rsync/scp → [Dashboard PC]
[Tester PC #2] ─┘

Dashboard PC 負責：
- Log Folder
- Python Parser
- In-Memory Cache
- Web Dashboard (Flask)

---

## 💻 硬體建議

最低配置：
- CPU: i5 / Ryzen 5 / N100
- RAM: 8GB
- SSD: 256GB

建議（多產線）：
- RAM: 16GB
- NVMe SSD

---

## 📂 Log 格式

YYYYMMDD_HHMMSS_SN_WIFI_MAC_BT_MAC_RESULT.txt

---

## 🧠 核心設計

### 增量掃描
避免重複解析檔案

### Result 分類
PASS / FAIL / TERMINATED

### 統計資料
- total
- pass
- fail
- yield
- per_hour
- per_workorder

---

## 🌐 Dashboard UI

技術：
- Flask
- Chart.js

顯示：
- KPI（Total / Pass / Fail / Yield）
- 時間軸
- 工單統計
- 最近 Fail

---

## 🔄 更新機制

每 2 秒掃描一次資料夾

---

## 📡 傳輸

rsync（建議）或 scp

---

## 🧪 優化

- 避免讀取未完成檔案
- 錯誤容忍
- 重測處理（SN key）

---

## 📦 專案結構

dashboard/
├── app.py
├── parser.py
├── scanner.py
├── stats.py
├── templates/
├── static/
└── logs/

---

## ⚠️ 限制

- 不適合大量歷史資料
- 無長期分析能力

---

## ✅ 導入步驟

1. 建立主機
2. 設定 rsync
3. 開發 parser
4. 建立 API
5. UI 顯示
6. 上線

---

## 🎯 結論

快速、簡單、可立即落地的產測 Dashboard 解決方案
