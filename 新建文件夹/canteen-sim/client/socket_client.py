# client/socket_client.py  —  客户端通信模块
import socket
import threading
import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
from protocol import encode, decode

from PyQt5.QtCore import QObject, pyqtSignal


class SocketClient(QObject):
    # 信号：收到快照 / 收到 ACK / 连接断开 / 连接成功
    snapshot_received = pyqtSignal(dict)
    ack_received      = pyqtSignal(str)
    disconnected      = pyqtSignal()
    connected         = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._sock: socket.socket = None
        self._thread: threading.Thread = None
        self._alive = False

    def connect_to(self, host: str, port: int) -> bool:
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._sock.settimeout(5)
            self._sock.connect((host, port))
            self._sock.settimeout(None)
            self._alive = True
            self._thread = threading.Thread(target=self._recv_loop, daemon=True)
            self._thread.start()
            self.connected.emit()
            return True
        except OSError as e:
            print(f"[Client] Connect failed: {e}")
            return False

    def disconnect(self):
        self._alive = False
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
        self.disconnected.emit()

    def send(self, msg: dict):
        if self._sock and self._alive:
            try:
                self._sock.sendall(encode(msg))
            except OSError as e:
                print(f"[Client] Send error: {e}")
                self.disconnect()

    def _recv_loop(self):
        f = self._sock.makefile("r", encoding="utf-8")
        try:
            for line in f:
                if not self._alive:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = decode(line)
                except json.JSONDecodeError:
                    continue
                if msg.get("type") == "SNAPSHOT":
                    self.snapshot_received.emit(msg)
                else:
                    self.ack_received.emit(msg.get("msg", ""))
        except OSError:
            pass
        finally:
            f.close()
            if self._alive:
                self._alive = False
                self.disconnected.emit()
