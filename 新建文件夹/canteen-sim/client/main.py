# client/main.py  —  客户端入口
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
from protocol import (
    CMD_START, CMD_PAUSE, CMD_STEP, CMD_RESET, CMD_CONFIG, DEFAULT_CONFIG
)

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget,
    QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QLineEdit, QGroupBox,
    QTabWidget, QScrollArea, QSizePolicy, QStatusBar,
)
from PyQt5.QtCore import Qt, pyqtSlot
from PyQt5.QtGui import QFont

from socket_client import SocketClient
from ui import ConfigDialog, ChartWidget, SeatGrid, DashboardWidget


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("北京交通大学就餐仿真系统")
        self.resize(1100, 720)

        self._cfg = dict(DEFAULT_CONFIG)
        self._client = SocketClient()
        self._client.snapshot_received.connect(self._on_snapshot)
        self._client.ack_received.connect(self._on_ack)
        self._client.connected.connect(self._on_connected)
        self._client.disconnected.connect(self._on_disconnected)

        self._build_ui()
        self._set_sim_buttons_enabled(False)

    # ── 构建界面 ──────────────────────────────────────────────
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # ── 左侧控制面板 ──────────────────────────────────────
        left = QVBoxLayout()
        left.setSpacing(8)

        # 连接区
        conn_box = QGroupBox("服务端连接")
        conn_layout = QGridLayout()
        conn_layout.addWidget(QLabel("地址："), 0, 0)
        self._host_edit = QLineEdit("localhost")
        conn_layout.addWidget(self._host_edit, 0, 1)
        conn_layout.addWidget(QLabel("端口："), 1, 0)
        self._port_edit = QLineEdit("9000")
        conn_layout.addWidget(self._port_edit, 1, 1)
        self._conn_btn = QPushButton("连接")
        self._conn_btn.clicked.connect(self._toggle_connect)
        conn_layout.addWidget(self._conn_btn, 2, 0, 1, 2)
        # 状态指示灯
        self._conn_indicator = QLabel("●")
        self._conn_indicator.setStyleSheet("color: #F44336; font-size: 18px;")
        conn_layout.addWidget(self._conn_indicator, 0, 2)
        conn_box.setLayout(conn_layout)
        left.addWidget(conn_box)

        # 仿真控制区
        ctrl_box = QGroupBox("仿真控制")
        ctrl_layout = QVBoxLayout()
        self._start_btn  = QPushButton("▶  开始")
        self._pause_btn  = QPushButton("⏸  暂停")
        self._step_btn   = QPushButton("⏭  单步")
        self._reset_btn  = QPushButton("↺  重置")
        self._config_btn = QPushButton("⚙  参数配置")
        for btn in [self._start_btn, self._pause_btn,
                    self._step_btn, self._reset_btn, self._config_btn]:
            btn.setMinimumHeight(34)
            ctrl_layout.addWidget(btn)
        self._start_btn.clicked.connect(lambda: self._send_cmd(CMD_START))
        self._pause_btn.clicked.connect(lambda: self._send_cmd(CMD_PAUSE))
        self._step_btn.clicked.connect(lambda: self._send_cmd(CMD_STEP))
        self._reset_btn.clicked.connect(self._on_reset)
        self._config_btn.clicked.connect(self._open_config)
        ctrl_box.setLayout(ctrl_layout)
        left.addWidget(ctrl_box)

        # 实时数据摘要
        stat_box = QGroupBox("实时数据")
        stat_layout = QGridLayout()
        self._lbl_tick    = self._stat_label("步数：", stat_layout, 0)
        self._lbl_served  = self._stat_label("累计接待：", stat_layout, 1)
        self._lbl_inhall  = self._stat_label("在堂人数：", stat_layout, 2)
        self._lbl_empty   = self._stat_label("空座数：", stat_layout, 3)
        stat_box.setLayout(stat_layout)
        left.addWidget(stat_box)

        # 窗口队列摘要
        self._queue_box = QGroupBox("窗口队列长度")
        self._queue_layout = QVBoxLayout()
        self._queue_box.setLayout(self._queue_layout)
        self._queue_labels = []
        left.addWidget(self._queue_box)

        left.addStretch()
        left_widget = QWidget()
        left_widget.setLayout(left)
        left_widget.setFixedWidth(220)
        root.addWidget(left_widget)

        # ── 右侧主区域（选项卡）─────────────────────────────
        self._tabs = QTabWidget()

        # Tab1：图表 + 座位
        tab1 = QWidget()
        t1_layout = QVBoxLayout(tab1)

        self._chart = ChartWidget()
        self._chart.setMinimumHeight(260)
        t1_layout.addWidget(self._chart, stretch=3)

        seat_group = QGroupBox("座位占用（绿=空闲  红=占用）")
        seat_inner = QVBoxLayout()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._seat_grid = SeatGrid(
            self._cfg["rows"], self._cfg["cols"]
        )
        scroll.setWidget(self._seat_grid)
        seat_inner.addWidget(scroll)
        seat_group.setLayout(seat_inner)
        t1_layout.addWidget(seat_group, stretch=2)

        self._tabs.addTab(tab1, "仿真视图")

        # Tab2：看板
        self._dashboard = DashboardWidget()
        self._tabs.addTab(self._dashboard, "历史看板")

        root.addWidget(self._tabs, stretch=1)

        # 状态栏
        self._status = QStatusBar()
        self.setStatusBar(self._status)
        self._status.showMessage("未连接服务端")

    def _stat_label(self, text, layout, row):
        layout.addWidget(QLabel(text), row, 0)
        val = QLabel("—")
        val.setAlignment(Qt.AlignRight)
        val.setFont(QFont("", 11, QFont.Bold))
        layout.addWidget(val, row, 1)
        return val

    # ── 连接控制 ──────────────────────────────────────────────
    def _toggle_connect(self):
        if self._client._alive:
            self._client.disconnect()
        else:
            host = self._host_edit.text().strip() or "localhost"
            try:
                port = int(self._port_edit.text().strip())
            except ValueError:
                port = 9000
            if not self._client.connect_to(host, port):
                self._status.showMessage("连接失败，请确认服务端已启动")

    @pyqtSlot()
    def _on_connected(self):
        self._conn_indicator.setStyleSheet("color: #4CAF50; font-size: 18px;")
        self._conn_btn.setText("断开")
        self._set_sim_buttons_enabled(True)
        self._status.showMessage("已连接服务端，可开始仿真")
        # 发送当前配置
        self._client.send({"type": CMD_CONFIG, "data": self._cfg})

    @pyqtSlot()
    def _on_disconnected(self):
        self._conn_indicator.setStyleSheet("color: #F44336; font-size: 18px;")
        self._conn_btn.setText("连接")
        self._set_sim_buttons_enabled(False)
        self._status.showMessage("已断开连接")

    # ── 仿真控制 ──────────────────────────────────────────────
    def _send_cmd(self, cmd: str):
        self._client.send({"type": cmd})

    def _on_reset(self):
        self._chart.clear()
        self._dashboard.clear()
        self._client.send({"type": CMD_RESET})

    def _open_config(self):
        dlg = ConfigDialog(self._cfg, self)
        if dlg.exec_() == ConfigDialog.Accepted:
            self._cfg = dlg.get_config()
            # 重建座位网格
            self._seat_grid._build(self._cfg["rows"], self._cfg["cols"])
            # 发送配置至服务端
            self._client.send({"type": CMD_CONFIG, "data": self._cfg})
            self._chart.clear()
            self._dashboard.clear()
            self._status.showMessage("配置已更新并发送至服务端")

    # ── 接收快照 ──────────────────────────────────────────────
    @pyqtSlot(dict)
    def _on_snapshot(self, snap: dict):
        tick    = snap["tick"]
        queues  = snap["queues"]
        in_hall = snap["in_hall"]
        empty   = snap["empty_seats"]
        served  = snap["total_served"]
        total   = snap.get("total_seats", self._cfg["rows"] * self._cfg["cols"])

        # 更新摘要标签
        self._lbl_tick.setText(str(tick))
        self._lbl_served.setText(str(served))
        self._lbl_inhall.setText(str(in_hall))
        self._lbl_empty.setText(f"{empty} / {total}")

        # 更新窗口队列标签
        while len(self._queue_labels) < len(queues):
            lbl = QLabel()
            self._queue_layout.addWidget(lbl)
            self._queue_labels.append(lbl)
        for i, q in enumerate(queues):
            self._queue_labels[i].setText(f"  窗口 {i}：{q} 人")

        # 更新图表
        self._chart.update_chart(snap)

        # 更新座位网格
        if "seats" in snap:
            self._seat_grid.update_seats(snap["seats"])

        # 更新看板
        self._dashboard.append(snap)

        self._status.showMessage(
            f"Tick {tick}  |  在堂 {in_hall}  |  空座 {empty}  |  累计接待 {served}"
        )

    @pyqtSlot(str)
    def _on_ack(self, msg: str):
        self._status.showMessage(f"服务端：{msg}")

    def _set_sim_buttons_enabled(self, enabled: bool):
        for btn in [self._start_btn, self._pause_btn,
                    self._step_btn, self._reset_btn, self._config_btn]:
            btn.setEnabled(enabled)

    def closeEvent(self, event):
        self._client.disconnect()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
