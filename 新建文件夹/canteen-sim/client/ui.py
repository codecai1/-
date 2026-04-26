# client/ui.py  —  PyQt5 主界面
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
from protocol import CMD_START, CMD_PAUSE, CMD_STEP, CMD_RESET, CMD_CONFIG, DEFAULT_CONFIG

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QPushButton, QLabel, QLineEdit,
    QGroupBox, QSpinBox, QDoubleSpinBox, QTabWidget,
    QTableWidget, QTableWidgetItem, QStatusBar,
    QDialog, QDialogButtonBox, QFormLayout, QScrollArea,
    QSizePolicy,
)
from PyQt5.QtCore import Qt, pyqtSlot
from PyQt5.QtGui import QColor, QPalette, QFont

import matplotlib
matplotlib.use("Qt5Agg")
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.pyplot as plt

matplotlib.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
matplotlib.rcParams['axes.unicode_minus'] = False


# ── 配置对话框 ────────────────────────────────────────────────
class ConfigDialog(QDialog):
    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("仿真参数配置")
        self.setMinimumWidth(360)
        self._cfg = dict(cfg)

        form = QFormLayout()

        self._fields = {}
        specs = [
            ("windows",     "窗口数量",         1, 20,   1,   int),
            ("rows",        "座位行数",          2, 50,   1,   int),
            ("cols",        "座位列数",          2, 30,   1,   int),
            ("lam",         "到达率 λ（人/步）", 0.1, 20, 0.1, float),
            ("service_min", "最短服务时间（步）",1, 20,   1,   int),
            ("service_max", "最长服务时间（步）",1, 30,   1,   int),
            ("eat_min",     "最短就餐时间（步）",1, 50,   1,   int),
            ("eat_max",     "最长就餐时间（步）",1, 100,  1,   int),
            ("total_ticks", "仿真总步数",        10, 2000,10,  int),
            ("seed",        "随机种子",          0, 99999,1,   int),
            ("speed",       "步间隔（秒）",      0.05,5, 0.05, float),
        ]
        for key, label, mn, mx, step, typ in specs:
            if typ == int:
                w = QSpinBox()
                w.setRange(mn, mx)
                w.setSingleStep(step)
                w.setValue(int(cfg.get(key, 0)))
            else:
                w = QDoubleSpinBox()
                w.setRange(mn, mx)
                w.setSingleStep(step)
                w.setDecimals(2)
                w.setValue(float(cfg.get(key, 0)))
            self._fields[key] = w
            form.addRow(label + "：", w)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self._on_ok)
        btns.rejected.connect(self.reject)

        layout = QVBoxLayout()
        layout.addLayout(form)
        layout.addWidget(btns)
        self.setLayout(layout)

    def _on_ok(self):
        for key, w in self._fields.items():
            self._cfg[key] = w.value()
        self.accept()

    def get_config(self) -> dict:
        return self._cfg


# ── Matplotlib 图表组件 ───────────────────────────────────────
class ChartWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.fig = Figure(figsize=(6, 3), tight_layout=True)
        self.ax  = self.fig.add_subplot(111)
        self.canvas = FigureCanvas(self.fig)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas)
        self.setLayout(layout)

        self._history = {}   # {window_id: [queue_len, ...]}
        self._ticks   = []
        self._colors  = plt.rcParams['axes.prop_cycle'].by_key()['color']

    def update_chart(self, snap: dict):
        queues = snap["queues"]
        tick   = snap["tick"]
        self._ticks.append(tick)

        for i, q in enumerate(queues):
            self._history.setdefault(i, []).append(q)

        self.ax.cla()
        self.ax.set_title("各窗口排队长度历史趋势", fontsize=10)
        self.ax.set_xlabel("时间步")
        self.ax.set_ylabel("排队人数")

        for i, vals in self._history.items():
            color = self._colors[i % len(self._colors)]
            self.ax.plot(self._ticks[-len(vals):], vals,
                         label=f"窗口{i}", color=color, linewidth=1.5)

        if self._history:
            self.ax.legend(fontsize=8, loc="upper right")
        self.ax.grid(True, alpha=0.3)
        self.canvas.draw_idle()

    def clear(self):
        self._history.clear()
        self._ticks.clear()
        self.ax.cla()
        self.canvas.draw_idle()


# ── 座位网格组件 ──────────────────────────────────────────────
class SeatGrid(QWidget):
    EMPTY_COLOR = "#4CAF50"    # 绿色
    TAKEN_COLOR = "#F44336"    # 红色

    def __init__(self, rows=10, cols=8, parent=None):
        super().__init__(parent)
        self._rows = rows
        self._cols = cols
        self._cells = []
        self._layout = QGridLayout()
        self._layout.setSpacing(2)
        self.setLayout(self._layout)
        self._build(rows, cols)

    def _build(self, rows, cols):
        # 清空旧格子
        for cell in self._cells:
            self._layout.removeWidget(cell)
            cell.deleteLater()
        self._cells.clear()

        self._rows = rows
        self._cols = cols
        for r in range(rows):
            for c in range(cols):
                lbl = QLabel()
                lbl.setFixedSize(16, 16)
                lbl.setStyleSheet(f"background:{self.EMPTY_COLOR}; border-radius:2px;")
                self._layout.addWidget(lbl, r, c)
                self._cells.append(lbl)

    def update_seats(self, matrix: list):
        rows = len(matrix)
        cols = len(matrix[0]) if rows else 0
        if rows != self._rows or cols != self._cols:
            self._build(rows, cols)
        for r in range(rows):
            for c in range(cols):
                idx = r * cols + c
                color = self.TAKEN_COLOR if matrix[r][c] else self.EMPTY_COLOR
                self._cells[idx].setStyleSheet(
                    f"background:{color}; border-radius:2px;"
                )


# ── 看板（历史数据表格）────────────────────────────────────────
class DashboardWidget(QWidget):
    HEADERS = ["步数", "在堂人数", "空座数", "累计接待"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._table = QTableWidget(0, len(self.HEADERS))
        self._table.setHorizontalHeaderLabels(self.HEADERS)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setAlternatingRowColors(True)

        layout = QVBoxLayout()
        layout.addWidget(self._table)
        self.setLayout(layout)

    def append(self, snap: dict):
        row = self._table.rowCount()
        self._table.insertRow(row)
        vals = [snap["tick"], snap["in_hall"],
                snap["empty_seats"], snap["total_served"]]
        for col, v in enumerate(vals):
            item = QTableWidgetItem(str(v))
            item.setTextAlignment(Qt.AlignCenter)
            self._table.setItem(row, col, item)
        self._table.scrollToBottom()

    def clear(self):
        self._table.setRowCount(0)
