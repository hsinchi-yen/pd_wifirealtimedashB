import sys
import os
import time
import shutil
from collections import defaultdict
from datetime import datetime
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
                             QHeaderView, QFrame, QFileDialog, QPushButton, QSplitter,
                             QLineEdit, QStackedWidget, QMessageBox, QComboBox, QShortcut)
from PyQt5.QtCore import Qt, QThread, QTimer, pyqtSignal, QVariantAnimation, QEasingCurve, qInstallMessageHandler
from PyQt5.QtGui import QFont, QColor, QPalette, QKeySequence
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.figure import Figure
import matplotlib
matplotlib.rcParams['font.sans-serif'] = [
    'Noto Sans CJK JP', 'Noto Sans CJK TC', 'Noto Sans CJK SC',
    'WenQuanYi Micro Hei', 'SimHei', 'Microsoft YaHei',
    'Arial Unicode MS', 'Arial', 'Liberation Sans', 'Noto Sans', 'DejaVu Sans'
]
matplotlib.rcParams['axes.unicode_minus'] = False
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


# 主題必備鍵與預設值
THEME_DEFAULTS = {
    "bg": "#222222", "card_bg": "#222222", "text": "#FFFFFF", "text_muted": "#AAAAAA",
    "border": "#444444", "chart_bg": "#222222", "split": "#444",
    "table_grid": "#444444", "table_header_bg": "#333333", "table_bg": "#222222",
    "pass": "#4CAF50", "fail": "#F44336", "term": "#9C27B0", "total": "#2196F3", "yield": "#FF9800",
    "pass_flash": "#C8E6C9", "fail_flash": "#FFCDD2", "term_flash": "#E1BEE7", "total_flash": "#BBDEFB", "yield_flash": "#FFE082",
    "table_pass_flash": "#1B5E20", "table_fail_flash": "#b71c1c", "table_term_flash": "#4A148C",
    "remaining": "#555555"
}

THEME_DARK = {
    "bg": "#121212", "card_bg": "#1E1E1E", "text": "#FFFFFF", "text_muted": "#AAAAAA",
    "border": "#333333", "chart_bg": "#1A1A1A", "split": "#333",
    "table_grid": "#2F2F2F", "table_header_bg": "#252525", "table_bg": "#1E1E1E",
    "pass": "#4CAF50", "fail": "#F44336", "term": "#9C27B0", "total": "#2196F3", "yield": "#FF9800",
    "pass_flash": "#C8E6C9", "fail_flash": "#FFCDD2", "term_flash": "#E1BEE7", "total_flash": "#BBDEFB", "yield_flash": "#FFE082",
    "table_pass_flash": "#1B5E20", "table_fail_flash": "#b71c1c", "table_term_flash": "#4A148C",
    "remaining": "#404040"
}

THEME_LIGHT = {
    "bg": "#EAEAEA", "card_bg": "#FFFFFF", "text": "#111111", "text_muted": "#555555",
    "border": "#CCCCCC", "chart_bg": "#F5F5F5", "split": "#BBB",
    "table_grid": "#D9D9D9", "table_header_bg": "#F0F0F0", "table_bg": "#FFFFFF",
    "pass": "#2E7D32", "fail": "#C62828", "term": "#6A1B9A", "total": "#1565C0", "yield": "#E65100",
    "pass_flash": "#4CAF50", "fail_flash": "#E53935", "term_flash": "#8E24AA", "total_flash": "#1E88E5", "yield_flash": "#FF9800",
    "table_pass_flash": "#A5D6A7", "table_fail_flash": "#EF9A9A", "table_term_flash": "#CE93D8",
    "remaining": "#E0E0E0"
}

# 主題完整性檢查與自動補齊
def ensure_theme_keys(theme: dict, theme_name: str = "theme"):
    missing = []
    for k, v in THEME_DEFAULTS.items():
        if k not in theme:
            theme[k] = v
            missing.append(k)
    return theme

ensure_theme_keys(THEME_DARK, "THEME_DARK")
ensure_theme_keys(THEME_LIGHT, "THEME_LIGHT")

def parse_log_filename(filepath):
    filename = os.path.basename(filepath)
    try:
        parts = filename.replace(".txt", "").split("_")
        if len(parts) >= 4:
            log_dt = datetime.now()
            if len(parts) >= 2:
                try:
                    log_dt = datetime.strptime(f"{parts[0]}_{parts[1]}", "%Y%m%d_%H%M%S")
                except ValueError:
                    pass
            
            internal_dt = None
            try:
                if os.path.exists(filepath):
                    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                        for _ in range(10):
                            line = f.readline()
                            if not line: break
                            if line.startswith("Date:"):
                                date_str = line.split("Date:", 1)[1].strip()
                                internal_dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")
                                break
            except Exception:
                pass
            
            test_time_str = ""
            if internal_dt:
                diff = log_dt - internal_dt
                secs = int(diff.total_seconds())
                if secs < 0: secs = 0
                mins, s = divmod(secs, 60)
                test_time_str = f"{mins}m {s}s"

            return {
                "sn": parts[2], "result": parts[-1].upper(), "time": log_dt.strftime("%H:%M:%S"), 
                "dt": log_dt, "test_duration": test_time_str
            }
    except Exception:
        pass
    return None

def get_documents_path():
    path_nvme = "/mnt/nvme/WiFiTestLogs"
    if os.path.exists(path_nvme):
        return path_nvme
    user = os.environ.get("USER", "")
    if user:
        path = f"/home/{user}/Documents"
    else:
        path = os.path.join(os.path.expanduser("~"), "Documents")
    if not os.path.exists(path):
        try:
            os.makedirs(path, exist_ok=True)
        except Exception:
            pass
    return path

class AnimatedNumberLabel(QLabel):
    def __init__(self, is_percent=False, base_color="#FFFFFF", flash_color="#FFFFFF", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.is_percent = is_percent
        self.current_val = 0.0
        self.target_val = 0.0
        self._base_color = QColor(base_color)
        self._flash_color = QColor(flash_color)
        
        self._val_anim = QVariantAnimation(self)
        self._val_anim.setDuration(1200)
        self._val_anim.setEasingCurve(QEasingCurve.OutExpo)
        self._val_anim.valueChanged.connect(self._on_val_changed)
        
        self._color_anim = QVariantAnimation(self)
        self._color_anim.setDuration(1000)
        self._color_anim.setEasingCurve(QEasingCurve.OutQuad)
        self._color_anim.valueChanged.connect(self._on_color_changed)
        self.setInitialValue(0)

    def update_colors(self, base_color, flash_color):
        self._base_color = QColor(base_color)
        self._flash_color = QColor(flash_color)
        self._on_color_changed(self._base_color)

    def _on_color_changed(self, color):
        palette = self.palette()
        palette.setColor(QPalette.WindowText, color)
        self.setPalette(palette)

    def _on_val_changed(self, val):
        self.current_val = float(val)
        if self.is_percent:
            self.setText(f"{self.current_val:.1f}%")
        else:
            self.setText(str(int(self.current_val)))

    def setValue(self, new_val):
        if abs(self.target_val - new_val) < 0.01:
            return
        self._val_anim.stop()
        self._color_anim.stop()
        self._val_anim.setStartValue(self.current_val)
        self._val_anim.setEndValue(float(new_val))
        self._val_anim.start()
        self._color_anim.setStartValue(self._flash_color)
        self._color_anim.setEndValue(self._base_color)
        self._color_anim.start()
        self.target_val = float(new_val)
        
    def setInitialValue(self, val):
        self.current_val = float(val)
        self.target_val = float(val)
        self._on_color_changed(self._base_color)
        self._on_val_changed(val)

class DailyChart(FigureCanvasQTAgg):
    def __init__(self):
        self.fig = Figure()
        super().__init__(self.fig)
        self.ax = self.fig.add_subplot(111)
        self.theme = THEME_DARK
        self._style_axes()

    def set_theme(self, theme):
        self.theme = theme
        self._last_hourly = None  # 清除快取，強制重繪
        self.fig.patch.set_facecolor(self.theme["chart_bg"])
        self.ax.set_facecolor(self.theme["chart_bg"])
        self.draw()

    def _style_axes(self):
        self.fig.patch.set_facecolor(self.theme["chart_bg"])
        self.ax.set_facecolor(self.theme["chart_bg"])
        self.ax.tick_params(colors=self.theme["text_muted"], labelsize=15)
        for spine in self.ax.spines.values():
            spine.set_edgecolor(self.theme["border"])
        self.fig.tight_layout(pad=2.0)

    def update_chart(self, hourly_counts, title_date_str=""):
        if (getattr(self, '_last_hourly', None) == hourly_counts and
                getattr(self, '_last_date_str', None) == title_date_str):
            return
        self._last_hourly = dict(hourly_counts)
        self._last_date_str = title_date_str
        self.ax.clear()
        self._style_axes()
        title = f"每天測試數量 (單位: 小時) - {title_date_str}" if title_date_str else "每天測試數量"
        self.ax.set_title(title, color=self.theme["text"], pad=15, fontsize=18)
        if not hourly_counts:
            self.draw()
            return

        hours = sorted(list(hourly_counts.keys()))
        counts = [hourly_counts[h] for h in hours]
        labels = [f"{h:02d}:00" for h in hours]

        bars = self.ax.bar(labels, counts, color=self.theme["total"], width=0.6, zorder=2)
        self.ax.set_ylabel("測試筆數", color=self.theme["text_muted"], fontsize=15)
        self.ax.grid(axis="y", color=self.theme["border"], linestyle="--", alpha=0.7, zorder=1)
        self.ax.tick_params(axis="x", rotation=45, colors=self.theme["text_muted"])
        for bar, count in zip(bars, counts):
            if count > 0:
                self.ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + (max(counts)*0.02 if max(counts) > 0 else 0.1),
                    str(count), ha="center", va="bottom", color=self.theme["text"], fontsize=15, fontweight='bold')
        self.fig.tight_layout(pad=2.0)
        self.draw()

class MinuteChart(FigureCanvasQTAgg):
    def __init__(self):
        self.fig = Figure()
        super().__init__(self.fig)
        self.ax = self.fig.add_subplot(111)
        self.theme = THEME_DARK
        self._style_axes()

    def set_theme(self, theme):
        self.theme = theme
        self._last_minute = None  # 清除快取，強制重繪
        self.fig.patch.set_facecolor(self.theme["chart_bg"])
        self.ax.set_facecolor(self.theme["chart_bg"])
        self.draw()

    def _style_axes(self):
        self.fig.patch.set_facecolor(self.theme["chart_bg"])
        self.ax.set_facecolor(self.theme["chart_bg"])
        self.ax.tick_params(colors=self.theme["text_muted"], labelsize=15)
        for spine in self.ax.spines.values():
            spine.set_edgecolor(self.theme["border"])
        self.fig.tight_layout(pad=2.0)

    def update_chart(self, minute_counts, title_hour_str=""):
        if (getattr(self, '_last_minute', None) == minute_counts and
                getattr(self, '_last_hour_str', None) == title_hour_str):
            return
        self._last_minute = dict(minute_counts)
        self._last_hour_str = title_hour_str
        self.ax.clear()
        self._style_axes()
        title = f"每小時測試數量(5分區間) - {title_hour_str}" if title_hour_str else "每小時測試數量(5分區間)"
        self.ax.set_title(title, color=self.theme["text"], pad=15, fontsize=18)
        
        bins = [i*5 for i in range(1, 13)]
        counts = [minute_counts.get(b, 0) for b in bins]
        labels = [f"{b:02d}" for b in bins]
        
        bars = self.ax.bar(labels, counts, color=self.theme["yield"], width=0.6, zorder=2)
        self.ax.set_ylabel("測試筆數", color=self.theme["text_muted"], fontsize=15)
        self.ax.grid(axis="y", color=self.theme["border"], linestyle="--", alpha=0.7, zorder=1)
        self.ax.tick_params(axis="x", colors=self.theme["text_muted"])
        
        max_c = max(counts) if counts else 0
        for bar, count in zip(bars, counts):
            if count > 0:
                self.ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + (max_c*0.02 if max_c > 0 else 0.1),
                    str(count), ha="center", va="bottom", color=self.theme["text"], fontsize=15, fontweight='bold')
        self.fig.tight_layout(pad=2.0)
        self.draw()

class PassFailPieChart(FigureCanvasQTAgg):
    def __init__(self):
        self.fig = Figure()
        super().__init__(self.fig)
        self.ax = self.fig.add_subplot(111)
        self.theme = THEME_DARK
        self._style_axes()

    def set_theme(self, theme):
        self.theme = theme
        self._last_pie_args = None  # 清除快取，強制重繪
        self.fig.patch.set_facecolor(self.theme["chart_bg"])
        self.ax.set_facecolor(self.theme["chart_bg"])
        self.draw()

    def _style_axes(self):
        self.fig.patch.set_facecolor(self.theme["chart_bg"])
        self.ax.set_facecolor(self.theme["chart_bg"])
        self.fig.tight_layout(pad=2.0)

    def update_chart(self, pass_count, fail_count, terminated_count, target_qty):
        if getattr(self, '_last_pie_args', None) == (pass_count, fail_count, terminated_count, target_qty):
            return
        self._last_pie_args = (pass_count, fail_count, terminated_count, target_qty)
        self.ax.clear()
        self._style_axes()
        self.ax.set_title("測試結果分布 (完成率)", color=self.theme["text"], pad=15, fontsize=18)
        
        total_tested = pass_count + fail_count + terminated_count
        remaining = max(0, target_qty - total_tested)
        
        if target_qty <= 0: target_qty = 100
        
        if total_tested == 0 and remaining == 0:
            self.ax.text(0.5, 0.5, "目前無資料", color=self.theme["text_muted"], ha="center", va="center", fontsize=18)
            self.draw()
            return

        values, labels, colors = [], [], []
        if pass_count > 0:
            values.append(pass_count); labels.append("PASS"); colors.append(self.theme["pass"])
        if fail_count > 0:
            values.append(fail_count); labels.append("FAIL"); colors.append(self.theme["fail"])
        if terminated_count > 0:
            values.append(terminated_count); labels.append("TERM"); colors.append(self.theme["term"])
        if remaining > 0:
            values.append(remaining); labels.append("剩餘"); colors.append(self.theme.get("remaining", "#333333"))

        def make_autopct(pct):
            return f'{pct:.1f}%' if pct >= 1.0 else ''

        self.ax.pie(values, labels=labels, autopct=make_autopct, startangle=90, colors=colors,
                    textprops={"color": ("#FFFFFF" if self.theme==THEME_DARK else "#000000"), "fontsize": 16, "fontweight": "bold"}, 
                    explode=[0.05]*len(values), pctdistance=0.75)
        self.ax.axis("equal")
        self.fig.tight_layout(pad=2.0)
        self.draw()

class LogWatcher(QThread):
    new_log_signal = pyqtSignal(dict)
    def __init__(self, watch_path):
        super().__init__()
        self.watch_path = watch_path
        self._running = True
        self._observer = None
    def run(self):
        event_handler = self.Handler(self.new_log_signal)
        self._observer = Observer()
        self._observer.schedule(event_handler, self.watch_path, recursive=False)
        self._observer.start()
        try:
            while self._running: time.sleep(0.2)
        finally:
            if self._observer and self._observer.is_alive():
                self._observer.stop(); self._observer.join()
    def stop(self):
        self._running = False
        if self._observer and self._observer.is_alive(): self._observer.stop()
    class Handler(FileSystemEventHandler):
        def __init__(self, signal): self.signal = signal
        def on_created(self, event):
            if not event.is_directory and event.src_path.endswith(".txt"):
                data = parse_log_filename(event.src_path)
                if data: self.signal.emit(data)
        def on_modified(self, event):
            if not event.is_directory and event.src_path.endswith(".txt"):
                data = parse_log_filename(event.src_path)
                if data: self.signal.emit(data)
        def on_moved(self, event):
            if not event.is_directory:
                if event.dest_path.endswith(".txt"):
                    data = parse_log_filename(event.dest_path)
                    if data: self.signal.emit(data)
                elif event.src_path.endswith(".txt"):
                    data = parse_log_filename(event.src_path)
                    if data:
                        data["is_deleted"] = True
                        self.signal.emit(data)
        def on_deleted(self, event):
            if not event.is_directory and event.src_path.endswith(".txt"):
                data = parse_log_filename(event.src_path)
                if data:
                    data["is_deleted"] = True
                    self.signal.emit(data)

class LogLoaderThread(QThread):
    record_ready = pyqtSignal(dict)
    finished = pyqtSignal()

    def __init__(self, watch_path, filenames):
        super().__init__()
        self.watch_path = watch_path
        self.filenames = filenames

    def run(self):
        for filename in sorted(self.filenames):
            data = parse_log_filename(os.path.join(self.watch_path, filename))
            if data:
                self.record_ready.emit(data)
        self.finished.emit()

class DashboardApp(QMainWindow):
    def __init__(self, watch_path):
        super().__init__()
        self.watch_path = os.path.abspath(watch_path)
        self.hourly_counts = defaultdict(int)
        self.records_by_sn = {}
        self.target_qty = 100
        self.watcher = None
        self.is_fullscreen = False
        self.theme = THEME_DARK
        
        self.needs_refresh = False
        self._last_sync = time.time()
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self._check_refresh)
        self.refresh_timer.start(500)
        
        self._last_rendered_sns = set()
        self._first_render_done = False
        self._row_anims = []
        self.current_page = 1
        self.items_per_page = 12

        self.init_ui()
        self.start_watcher()
        self.load_existing_logs()

    def init_ui(self):
        self.setWindowTitle("Produxion - PIXI WiFi Module Test Dashboard")
        self.resize(1600, 900)
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        main_layout = QVBoxLayout(self.central_widget)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(15, 15, 15, 15)

        # === Top bar ===
        top_bar = QHBoxLayout()
        top_bar.setSpacing(15)
        
        self.header_boxes = []
        def create_header_input(label_text, placeholder, default_val=""):
            container = QFrame()
            lay = QHBoxLayout(container)
            lay.setContentsMargins(10, 5, 10, 5)
            lbl = QLabel(label_text)
            lbl.setFont(QFont("DejaVu Sans", 18, QFont.Bold))
            inp = QLineEdit(default_val)
            inp.setPlaceholderText(placeholder)
            inp.setFont(QFont("DejaVu Sans", 24, QFont.Bold))
            lay.addWidget(lbl)
            lay.addWidget(inp)
            self.header_boxes.append((container, lbl, inp))
            return container, inp
        #PRODUCT:
        prod_box, self.input_product = create_header_input("", "請輸入產品名稱")
        #WORK ORDER:
        wo_box, self.input_work_order = create_header_input("", "請輸入工單號碼")
        tgt_box, self.input_target_qty = create_header_input("TARGET QTY:", "100", "100")
        self.input_target_qty.textChanged.connect(self.apply_target_qty)

        top_bar.addWidget(prod_box)
        top_bar.addWidget(wo_box)
        top_bar.addWidget(tgt_box)
        top_bar.addStretch()

        self.lbl_clock = QLabel()
        self.lbl_clock.setFont(QFont("DejaVu Sans Mono", 30, QFont.Bold))
        self.lbl_clock.setAlignment(Qt.AlignCenter)
        top_bar.addWidget(self.lbl_clock)
        main_layout.addLayout(top_bar)

        self._tick_clock()
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self._tick_clock)
        self.clock_timer.start(1000)
        QShortcut(QKeySequence("F11"), self).activated.connect(self.toggle_fullscreen)

        # === KPI Row ===
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(15)
        self.kpi_cards = []
        
        self.lbl_total = self.create_large_kpi_card(kpi_row, "TOTAL (總計)", "total", "total_flash")
        self.lbl_pass = self.create_large_kpi_card(kpi_row, "PASS (通過)", "pass", "pass_flash")
        self.lbl_fail = self.create_large_kpi_card(kpi_row, "FAIL (失敗)", "fail", "fail_flash")
        self.lbl_terminated = self.create_large_kpi_card(kpi_row, "TERM (終止)", "term", "term_flash")
        self.lbl_yield = self.create_large_kpi_card(kpi_row, "YIELD (達成率)", "yield", "yield_flash", font_size=78, is_percent=True)
        main_layout.addLayout(kpi_row)

        # === Splitter ===
        self.splitter = QSplitter(Qt.Horizontal)
        
        self.charts_frame = QFrame()
        self.charts_frame.setMinimumWidth(480)
        charts_layout = QVBoxLayout(self.charts_frame)
        charts_layout.setContentsMargins(8, 8, 8, 8)
        charts_layout.setSpacing(0)
        self.daily_chart = DailyChart()
        self.minute_chart = MinuteChart()
        self.pie_chart = PassFailPieChart()
        
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 4, 0)
        left_layout.setSpacing(6)
        
        history_layout = QHBoxLayout()
        history_layout.setSpacing(8)
        self.btn_history = QPushButton("歷史查詢: 關")
        self.btn_history.setCheckable(True)
        self.btn_history.setMinimumHeight(44)
        self.btn_history.clicked.connect(self.toggle_history)
        self.cb_history_date = QComboBox()
        self.cb_history_date.setMinimumHeight(44)
        self.cb_history_hour = QComboBox()
        self.cb_history_hour.setMinimumHeight(44)
        self.cb_history_date.setVisible(False)
        self.cb_history_hour.setVisible(False)
        self.cb_history_date.currentTextChanged.connect(self.on_history_date_changed)
        self.cb_history_hour.currentTextChanged.connect(self.trigger_refresh)
        
        history_layout.addWidget(self.btn_history)
        history_layout.addWidget(self.cb_history_date)
        history_layout.addWidget(self.cb_history_hour)
        history_layout.addStretch()
        left_layout.addLayout(history_layout)
        
        self.btn_toggle_chart = QPushButton("目前顯示: 每天測試數量 (點擊切換 5分區間)")
        self.btn_toggle_chart.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_chart.setMinimumHeight(44)
        self.btn_toggle_chart.clicked.connect(self.toggle_chart_view)
        
        self.chart_stack = QStackedWidget()
        self.chart_stack.setMinimumHeight(200)
        self.chart_stack.addWidget(self.daily_chart)
        self.chart_stack.addWidget(self.minute_chart)
        
        left_layout.addWidget(self.btn_toggle_chart)
        left_layout.addWidget(self.chart_stack, stretch=1)

        charts_h_layout = QHBoxLayout()
        charts_h_layout.setSpacing(8)
        charts_h_layout.setContentsMargins(0, 0, 0, 0)
        charts_h_layout.addWidget(left_widget, 3)
        charts_h_layout.addWidget(self.pie_chart, 2)
        charts_layout.addLayout(charts_h_layout)
        self.splitter.addWidget(self.charts_frame)

        self.table_frame = QFrame()
        self.table_frame.setMinimumWidth(300)
        table_layout = QVBoxLayout(self.table_frame)
        table_layout.setContentsMargins(10, 10, 10, 10)
        table_layout.setSpacing(8)
        self.tbl_title = QLabel("最新測試紀錄 (Latest Records)")
        self.tbl_title.setFont(QFont("DejaVu Sans", 16, QFont.Bold))
        self.tbl_title.setMinimumHeight(36)
        self.tbl_title.setContentsMargins(4, 0, 0, 0)
        
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["DateTime", "SN", "Result", "Duration"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(60)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.verticalHeader().setDefaultSectionSize(52)
        self.table.setWordWrap(False)
        
        table_layout.addWidget(self.tbl_title)
        table_layout.addWidget(self.table, stretch=1)
        
        # Pagination Layout
        self.pagination_layout = QHBoxLayout()
        self.btn_first_page = QPushButton("<< 第一頁")
        self.btn_prev_page = QPushButton("< 上一頁")
        self.lbl_page_info = QLabel("第 1/1 頁 (共 0 筆)")
        self.lbl_page_info.setAlignment(Qt.AlignCenter)
        self.lbl_page_info.setFont(QFont("DejaVu Sans", 14, QFont.Bold))
        self.lbl_page_info.setMinimumHeight(44)
        self.btn_next_page = QPushButton("下一頁 >")
        self.btn_last_page = QPushButton("最後一頁 >>")
        
        self.pagination_btns = [self.btn_first_page, self.btn_prev_page, self.btn_next_page, self.btn_last_page]
        for btn in self.pagination_btns:
            btn.setCursor(Qt.PointingHandCursor)
            btn.setMinimumHeight(44)
        
        self.btn_first_page.clicked.connect(self.go_first_page)
        self.btn_prev_page.clicked.connect(self.go_prev_page)
        self.btn_next_page.clicked.connect(self.go_next_page)
        self.btn_last_page.clicked.connect(self.go_last_page)

        self.pagination_layout.addWidget(self.btn_first_page)
        self.pagination_layout.addWidget(self.btn_prev_page)
        self.pagination_layout.insertWidget(2, self.lbl_page_info, stretch=1)
        self.pagination_layout.addWidget(self.btn_next_page)
        self.pagination_layout.addWidget(self.btn_last_page)
        
        table_layout.addLayout(self.pagination_layout)
        
        self.splitter.addWidget(self.table_frame)
        self.splitter.setSizes([900, 700])
        self.splitter.setChildrenCollapsible(False)
        main_layout.addWidget(self.splitter, stretch=1)

        # === Bottom bar ===
        bottom_bar = QHBoxLayout()
        self.path_label = QLabel(f"監控目錄: {self.watch_path}")
        self.path_label.setFont(QFont("Arial", 14))
        
        self.btn_theme = QPushButton("切換主題 (Theme)")
        self.btn_theme.setCursor(Qt.PointingHandCursor)
        self.btn_theme.clicked.connect(self.toggle_theme)

        self.btn_choose_folder = QPushButton("更改目錄")
        self.btn_choose_folder.setCursor(Qt.PointingHandCursor)
        self.btn_choose_folder.clicked.connect(self.choose_watch_folder)
        

        self.btn_refresh = QPushButton("刷新")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.force_refresh)

        self.btn_toggle_fullscreen = QPushButton("全螢幕 (F11)")
        self.btn_toggle_fullscreen.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_fullscreen.clicked.connect(self.toggle_fullscreen)
        
        self.btn_export_log = QPushButton("Log Export")
        self.btn_export_log.setCursor(Qt.PointingHandCursor)
        self.btn_export_log.clicked.connect(self.export_logs)

        self.btn_del_all_logs = QPushButton("Del All Logs 一鍵清除")
        self.btn_del_all_logs.setCursor(Qt.PointingHandCursor)
        self.btn_del_all_logs.clicked.connect(self.delete_all_logs)

        bottom_bar.addWidget(self.btn_export_log)
        bottom_bar.addWidget(self.path_label)
        bottom_bar.addWidget(self.btn_del_all_logs)
        bottom_bar.addStretch()
        bottom_bar.addWidget(self.btn_theme)
        bottom_bar.addWidget(self.btn_choose_folder)
        bottom_bar.addWidget(self.btn_refresh)
        bottom_bar.addWidget(self.btn_toggle_fullscreen)
        main_layout.addLayout(bottom_bar)

        self.apply_theme(THEME_DARK)
        self.apply_target_qty()

    def _tick_clock(self):
        self.lbl_clock.setText(datetime.now().strftime("%Y-%m-%d  %H:%M:%S"))

    def create_large_kpi_card(self, layout, title, color_key, flash_key, font_size=72, is_percent=False):
        frame = QFrame()
        vbox = QVBoxLayout(frame)
        vbox.setAlignment(Qt.AlignCenter)
        lbl_title = QLabel(title)
        lbl_title.setFont(QFont("DejaVu Sans", 18, QFont.Bold))
        lbl_title.setAlignment(Qt.AlignCenter)
        
        lbl_value = AnimatedNumberLabel(is_percent=is_percent)
        lbl_value.setFont(QFont("DejaVu Sans", font_size, QFont.Bold))
        lbl_value.setAlignment(Qt.AlignCenter)
        
        vbox.addWidget(lbl_title)
        vbox.addWidget(lbl_value)
        layout.addWidget(frame)
        self.kpi_cards.append((frame, lbl_title, lbl_value, color_key, flash_key))
        return lbl_value

    def toggle_theme(self):
        self.theme = THEME_LIGHT if self.theme == THEME_DARK else THEME_DARK
        self.apply_theme(self.theme)
        self.needs_refresh = True

    def apply_theme(self, t):
        self.central_widget.setStyleSheet(f"background-color: {t['bg']}; color: {t['text']}; font-family: 'DejaVu Sans', 'Noto Sans', 'Arial', 'Liberation Sans', 'SimHei', 'Microsoft YaHei';")
        
        for container, lbl, inp in self.header_boxes:
            container.setStyleSheet(f"background-color: {t['card_bg']}; border-radius: 8px; border: 1px solid {t['border']};")
            lbl.setStyleSheet(f"color: {t['text_muted']}; border: none;")
            inp.setStyleSheet(f"background: transparent; color: {t['text']}; border: none; min-width: 150px;")
        
        self.lbl_clock.setStyleSheet(f"color: {t['total']}; background-color: {t['card_bg']}; border-radius: 8px; padding: 5px 20px; border: 1px solid {t['border']};")
        
        for frame, lbl_title, lbl_value, c_key, f_key in self.kpi_cards:
            frame.setStyleSheet(f"QFrame {{ background-color: {t['card_bg']}; border-radius: 12px; border-top: 6px solid {t[c_key]}; border-bottom: 1px solid {t['border']}; border-left: 1px solid {t['border']}; border-right: 1px solid {t['border']}; }}")
            lbl_title.setStyleSheet(f"color: {t['text_muted']}; border: none;")
            lbl_value.update_colors(t[c_key], t[f_key])

        self.splitter.setStyleSheet(f"QSplitter::handle {{ background: {t['split']}; width: 6px; border-radius: 3px; }}")
        self.charts_frame.setStyleSheet(f"background-color: {t['chart_bg']}; border-radius: 10px; border: 1px solid {t['border']};")
        self.table_frame.setStyleSheet(f"background-color: {t['card_bg']}; border-radius: 10px; border: 1px solid {t['border']};")
        self.tbl_title.setStyleSheet(f"color: {t['text']}; padding-bottom: 5px;")
        
        self.table.setStyleSheet(f"""
            QTableWidget {{ background-color: {t['card_bg']}; color: {t['text']}; gridline-color: {t['table_grid']}; border: 1px solid {t['border']}; font-size: 13pt; font-weight: bold; }}
            QHeaderView::section {{ background-color: {t['table_header_bg']}; color: {t['text_muted']}; padding: 12px; border: 1px solid {t['border']}; font-size: 12pt; }}
        """)
        
        btn_style = f"QPushButton {{ background-color: {t['table_header_bg']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 5px; padding: 10px 18px; font-size: 16pt; font-weight: bold; }} QPushButton:hover {{ background-color: {t['border']}; }}"
        combo_style = f"QComboBox {{ background-color: {t['table_header_bg']}; color: {t['text']}; border: 1px solid {t['border']}; font-size: 16pt; padding: 5px; }}"
        all_btns = [self.btn_theme, self.btn_choose_folder, self.btn_refresh, self.btn_toggle_fullscreen,
                    self.btn_export_log, self.btn_del_all_logs, self.btn_history, self.btn_toggle_chart] + list(getattr(self, 'pagination_btns', []))
        del_btn_style = f"QPushButton {{ background-color: #7B1C1C; color: #FFFFFF; border: 1px solid {t['fail']}; border-radius: 5px; padding: 10px 18px; font-size: 16pt; font-weight: bold; }} QPushButton:hover {{ background-color: {t['fail']}; color: #FFFFFF; }}"
        for btn in all_btns:
            btn.setStyleSheet(btn_style)
        self.btn_del_all_logs.setStyleSheet(del_btn_style)
        self.cb_history_date.setStyleSheet(combo_style)
        self.cb_history_hour.setStyleSheet(combo_style)
        self.lbl_page_info.setStyleSheet(f"color: {t['text']};")
        self.path_label.setStyleSheet(f"color: {t['text_muted']};")
        self.daily_chart.set_theme(t)
        self.minute_chart.set_theme(t)
        self.pie_chart.set_theme(t)

    def force_refresh(self):
        """強制重新載入 log 並刷新 dashboard"""
        self.reset_dashboard()
        self.load_existing_logs()
        self.apply_theme(self.theme)

    def start_watcher(self):
        self.stop_watcher()
        self.watcher = LogWatcher(self.watch_path)
        self.watcher.new_log_signal.connect(self.update_dashboard)
        self.watcher.start()

    def stop_watcher(self):
        if self.watcher and self.watcher.isRunning():
            self.watcher.stop(); self.watcher.wait(2000)

    def reset_dashboard(self):
        self.records_by_sn.clear()
        self.hourly_counts.clear()
        self.lbl_total.setInitialValue(0)
        self.lbl_pass.setInitialValue(0)
        self.lbl_terminated.setInitialValue(0)
        self.lbl_fail.setInitialValue(0)
        self.lbl_yield.setInitialValue(0)
        self._last_rendered_sns.clear()
        self._first_render_done = False
        self.current_page = 1
        for anim in self._row_anims: anim.stop()
        self._row_anims.clear()
        self.table.setRowCount(0)
        self.daily_chart.update_chart({})
        self.minute_chart.update_chart({})
        self.pie_chart.update_chart(0, 0, 0, self.target_qty)
        if hasattr(self, 'lbl_page_info'):
            self.lbl_page_info.setText("第 1/1 頁 (共 0 筆)")

    def switch_watch_path(self, new_path):
        self.watch_path = os.path.abspath(new_path)
        self.path_label.setText(f"監控目錄: {self.watch_path}")
        self.reset_dashboard()
        self.start_watcher()
        self.load_existing_logs()

    def choose_watch_folder(self):
        selected_dir = QFileDialog.getExistingDirectory(self, "請選擇測試紀錄檔目錄", self.watch_path, QFileDialog.ShowDirsOnly)
        if selected_dir: self.switch_watch_path(selected_dir)

    def toggle_fullscreen(self):
        if self.is_fullscreen: self.showNormal()
        else: self.showFullScreen()
        self.is_fullscreen = not self.is_fullscreen

    def load_existing_logs(self):
        txt_files = [name for name in os.listdir(self.watch_path) if name.endswith(".txt")]
        self._loader = LogLoaderThread(self.watch_path, txt_files)
        self._loader.record_ready.connect(lambda data: self.update_dashboard(data, refresh=False))
        self._loader.finished.connect(self._on_logs_loaded)
        self._loader.start()

    def _on_logs_loaded(self):
        self.needs_refresh = True

    def update_dashboard(self, data, refresh=True):
        sn = data["sn"]
        if data.get("is_deleted"):
            if sn in self.records_by_sn:
                del self.records_by_sn[sn]
                if refresh: self.needs_refresh = True
            return

        dt = data.get("dt", datetime.now())
        prev = self.records_by_sn.get(sn)
        if prev:
            if dt < prev.get("dt", datetime.min): return
        self.records_by_sn[sn] = data
        if refresh: self.needs_refresh = True

    def _check_refresh(self):
        # 定期雙重確認 (Fail-safe)：針對使用者經由終端機直接大量刪除檔案 (rm *.txt)
        # watchdog 在大量變動或網路磁碟時可能會漏掉/合併被刪除事件，因此每3秒校對一次數量
        now = time.time()
        if now - self._last_sync > 3.0:
            self._last_sync = now
            try:
                if os.path.exists(self.watch_path):
                    actual_txts = [f for f in os.listdir(self.watch_path) if f.lower().endswith(".txt")]
                    # 只從檔名提取 SN，不開檔，避免大量 I/O 瓶頸
                    actual_sns = set()
                    for fname in actual_txts:
                        parts = fname.replace(".txt", "").split("_")
                        if len(parts) >= 4:
                            actual_sns.add(parts[2])
                    # 只在 SN 集合有差異時才做完整 reload
                    if actual_sns != set(self.records_by_sn.keys()):
                        new_records = {}
                        for filename in actual_txts:
                            data = parse_log_filename(os.path.join(self.watch_path, filename))
                            if data:
                                sn = data["sn"]
                                prev = new_records.get(sn)
                                if not prev or (data.get("dt") and data["dt"] > prev.get("dt", datetime.min)):
                                    new_records[sn] = data
                        self.records_by_sn = new_records
                        self.needs_refresh = True
            except Exception:
                pass

        if self.needs_refresh:
            self.refresh_dashboard()
            self.needs_refresh = False

    def delete_all_logs(self):
        txt_files = [f for f in os.listdir(self.watch_path) if f.endswith(".txt")]
        if not txt_files:
            QMessageBox.information(self, "提示", "目錄內目前沒有任何 .txt 檔案。")
            return
        reply = QMessageBox.warning(
            self, "確認刪除",
            f"即將刪除 {self.watch_path} 內的\n\n{len(txt_files)} 個 .txt 檔案，此操作無法復原！\n\n確定要繼續嗎？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        errors = []
        for f in txt_files:
            try:
                os.remove(os.path.join(self.watch_path, f))
            except Exception as e:
                errors.append(f"{f}: {e}")
        if errors:
            QMessageBox.critical(self, "部分刪除失敗", "以下檔案無法刪除：\n" + "\n".join(errors))
        else:
            QMessageBox.information(self, "完成", f"已成功清除 {len(txt_files)} 個檔案。")
        self.reset_dashboard()

    def export_logs(self):
        product = self.input_product.text().strip()
        wo = self.input_work_order.text().strip()
        if not product or not wo:
            QMessageBox.warning(self, "錯誤", "請先輸入 PRODUCT 與 WORK ORDER")
            return
        parent_dir = os.path.dirname(self.watch_path.rstrip("/\\"))
        target_dir = os.path.join(parent_dir, product, wo)
        try:
            os.makedirs(target_dir, exist_ok=True)
            txt_files = [f for f in os.listdir(self.watch_path) if f.endswith(".txt")]
            for f in txt_files:
                src = os.path.join(self.watch_path, f)
                dst = os.path.join(target_dir, f)
                shutil.copy2(src, dst)
            QMessageBox.information(self, "成功", f"成功導出 {len(txt_files)} 個檔案至:\n{target_dir}")
        except Exception as e:
            QMessageBox.critical(self, "錯誤", f"導出失敗: {str(e)}")

    def toggle_history(self, checked):
        if checked:
            self.btn_history.setText("歷史查詢: 開")
            self.cb_history_date.setVisible(True)
            self.cb_history_hour.setVisible(True)
            self.update_history_combos()
        else:
            self.btn_history.setText("歷史查詢: 關")
            self.cb_history_date.setVisible(False)
            self.cb_history_hour.setVisible(False)
        self.needs_refresh = True

    def trigger_refresh(self):
        if hasattr(self, 'btn_history') and self.btn_history.isChecked():
            self.needs_refresh = True

    def update_history_combos(self):
        if not self.records_by_sn: return
        self.cb_history_date.blockSignals(True)
        self.cb_history_hour.blockSignals(True)
        
        dates = sorted(list(set(r.get("dt").date() for r in self.records_by_sn.values() if r.get("dt"))), reverse=True)
        cur_date = self.cb_history_date.currentText()
        self.cb_history_date.clear()
        for d in dates: self.cb_history_date.addItem(d.strftime("%Y-%m-%d"))
        if cur_date:
            idx = self.cb_history_date.findText(cur_date)
            if idx >= 0: self.cb_history_date.setCurrentIndex(idx)
        
        self.cb_history_date.blockSignals(False)
        if self.cb_history_date.count() > 0:
            self.on_history_date_changed(self.cb_history_date.currentText())

    def on_history_date_changed(self, date_str):
        self.cb_history_hour.blockSignals(True)
        self.cb_history_hour.clear()
        if date_str:
            d_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
            hours = sorted(list(set(r.get("dt").hour for r in self.records_by_sn.values() if r.get("dt") and r.get("dt").date() == d_obj)))
            for h in hours: self.cb_history_hour.addItem(f"{h:02d}:00")
        self.cb_history_hour.blockSignals(False)
        if hasattr(self, 'btn_history') and self.btn_history.isChecked():
            self.needs_refresh = True

    def toggle_chart_view(self):
        if hasattr(self, 'chart_stack'):
            idx = (self.chart_stack.currentIndex() + 1) % 2
            self.chart_stack.setCurrentIndex(idx)
            if idx == 0:
                self.btn_toggle_chart.setText("目前顯示: 每天測試數量 (點擊切換 5分區間)")
            else:
                self.btn_toggle_chart.setText("目前顯示: 最新一小時數量 (點擊切換 每天)")

    def go_first_page(self):
        self.current_page = 1
        self.needs_refresh = True

    def go_prev_page(self):
        if self.current_page > 1:
            self.current_page -= 1
            self.needs_refresh = True

    def go_next_page(self):
        total_pages = max(1, (len(self.records_by_sn) + self.items_per_page - 1) // self.items_per_page)
        if self.current_page < total_pages:
            self.current_page += 1
            self.needs_refresh = True

    def go_last_page(self):
        total_pages = max(1, (len(self.records_by_sn) + self.items_per_page - 1) // self.items_per_page)
        self.current_page = total_pages
        self.needs_refresh = True

    def refresh_dashboard(self):
        for anim in self._row_anims: anim.stop()
        self._row_anims.clear()
        
        records = sorted(self.records_by_sn.values(), key=lambda item: item.get("dt", datetime.min), reverse=True)
        if not records:
            latest_record_dt = datetime.now()
            latest_date = latest_record_dt.date()
            latest_hour = latest_record_dt.hour
        else:
            if hasattr(self, 'btn_history') and self.btn_history.isChecked() and self.cb_history_date.currentText():
                latest_date = datetime.strptime(self.cb_history_date.currentText(), "%Y-%m-%d").date()
                if self.cb_history_hour.currentText():
                    latest_hour = int(self.cb_history_hour.currentText().split(":")[0])
                else:
                    latest_hour = 0
            else:
                latest_record_dt = records[0].get("dt", datetime.now())
                latest_date = latest_record_dt.date()
                latest_hour = latest_record_dt.hour

        pass_count = terminated_count = fail_count = 0
        self.hourly_counts.clear()
        minute_counts = defaultdict(int)

        for record in records:
            result = record.get("result", "").upper()
            record_dt = record.get("dt", datetime.now())
            if result == "PASS": pass_count += 1
            elif result == "TERMINATED": terminated_count += 1
            else: fail_count += 1
            
            # 每天測試數量 (依小時)
            if record_dt.date() == latest_date:
                self.hourly_counts[record_dt.hour] += 1
                
                # 每小時測試數量 (最新的一小時，依5分區間)
                if record_dt.hour == latest_hour:
                    block = (record_dt.minute // 5) * 5 + 5
                    minute_counts[block] += 1

        total_count = pass_count + terminated_count + fail_count
        yield_rate = (pass_count / self.target_qty) * 100 if self.target_qty > 0 else 0.0

        self.lbl_total.setValue(total_count)
        self.lbl_pass.setValue(pass_count)
        self.lbl_terminated.setValue(terminated_count)
        self.lbl_fail.setValue(fail_count)
        self.lbl_yield.setValue(yield_rate)

        date_str = latest_date.strftime("%Y-%m-%d")
        hour_str = f"{latest_hour:02d}:00"
        
        self.daily_chart.update_chart(dict(self.hourly_counts), date_str)
        self.minute_chart.update_chart(dict(minute_counts), f"{date_str} {hour_str}")
        self.pie_chart.update_chart(pass_count, fail_count, terminated_count, self.target_qty)

        # 分頁處理
        total_records = len(records)
        total_pages = max(1, (total_records + self.items_per_page - 1) // self.items_per_page)
        
        if self.current_page > total_pages: self.current_page = total_pages
        if self.current_page < 1: self.current_page = 1
            
        self.lbl_page_info.setText(f"第 {self.current_page}/{total_pages} 頁 (共 {total_records} 筆)")
        
        start_idx = (self.current_page - 1) * self.items_per_page
        end_idx = start_idx + self.items_per_page
        page_records = records[start_idx:end_idx]

        self.table.setRowCount(0)
        new_rendered_sns = set()
        
        base_bg = QColor(self.theme["table_bg"])
        for record in page_records:
            sn = record.get("sn", "")
            new_rendered_sns.add(sn)
            row = self.table.rowCount()
            self.table.insertRow(row)
            
            # 日期與時間顯示
            dt_display = record.get("dt", datetime.now()).strftime("%m-%d %H:%M:%S")
            time_item = QTableWidgetItem(dt_display)
            time_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 0, time_item)
            
            sn_item = QTableWidgetItem(sn)
            sn_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 1, sn_item)
            
            result = record.get("result", "")
            res_item = QTableWidgetItem(result)
            res_item.setTextAlignment(Qt.AlignCenter)
            
            if result == "PASS":
                res_item.setForeground(QColor(self.theme["pass"]))
                flash_c = QColor(self.theme["table_pass_flash"])
            elif result == "TERMINATED":
                res_item.setForeground(QColor(self.theme["term"]))
                flash_c = QColor(self.theme["table_term_flash"])
            else:
                res_item.setForeground(QColor(self.theme["fail"]))
                flash_c = QColor(self.theme["table_fail_flash"])

            self.table.setItem(row, 2, res_item)
            
            test_dur = record.get("test_duration", "")
            dur_item = QTableWidgetItem(test_dur)
            dur_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 3, dur_item)
            
            for col in range(4): self.table.item(row, col).setBackground(base_bg)
            
            if self._first_render_done and sn not in self._last_rendered_sns:
                anim = QVariantAnimation(self.table)
                anim.setDuration(1500)
                anim.setStartValue(flash_c)
                anim.setEndValue(base_bg)
                items = [self.table.item(row, 0), self.table.item(row, 1), self.table.item(row, 2), self.table.item(row, 3)]
                def make_updater(it_list):
                    def updater(color):
                        for it in it_list:
                            try: it.setBackground(color)
                            except RuntimeError: pass
                    return updater
                anim.valueChanged.connect(make_updater(items))
                anim.start()
                self._row_anims.append(anim)

        self._last_rendered_sns = new_rendered_sns
        self._first_render_done = True
        self._row_anims = [a for a in self._row_anims if a.state() == QVariantAnimation.Running]

    def apply_target_qty(self):
        text = self.input_target_qty.text().strip()
        try:
            value = int(text)
            self.target_qty = value
            self.needs_refresh = True
        except ValueError:
            pass

def qt_message_handler(mode, context, message):
    if "Wayland does not support QWindow::requestActivate" in message:
        return
    import sys
    print(message, file=sys.stderr)

if __name__ == "__main__":
    qInstallMessageHandler(qt_message_handler)
    app = QApplication(sys.argv)
    watch_path = get_documents_path()
    if len(sys.argv) > 1:
        watch_path = sys.argv[1]
    window = DashboardApp(watch_path)
    window.show()
    sys.exit(app.exec_())