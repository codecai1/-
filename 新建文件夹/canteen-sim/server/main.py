# server/main.py  —  服务端入口
import sys
import os
import socket
import threading
import time
import json

# 让 server/ 目录下的模块可以直接 import
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))

from engine import SimEngine
from exporter import CSVExporter
from protocol import (
    encode, decode,
    CMD_START, CMD_PAUSE, CMD_STEP, CMD_RESET, CMD_CONFIG,
    MSG_SNAPSHOT, MSG_ACK, MSG_ERROR,
    DEFAULT_CONFIG,
)

HOST = "localhost"
PORT = 9000


class SimServer:
    def __init__(self):
        self.cfg = dict(DEFAULT_CONFIG)
        self.engine = SimEngine(self.cfg)
        self.exporter: CSVExporter = None
        self._running = False   # 连续运行标志
        self._lock = threading.Lock()

    # ── 处理单个客户端连接 ────────────────────────────────────
    def handle_client(self, conn: socket.socket, addr):
        print(f"[Server] Client connected: {addr}")
        f = conn.makefile("r", encoding="utf-8")
        try:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = decode(line)
                except json.JSONDecodeError:
                    conn.sendall(encode({"type": MSG_ERROR, "msg": "invalid json"}))
                    continue

                cmd = msg.get("type", "")

                if cmd == CMD_CONFIG:
                    with self._lock:
                        self._running = False
                        new_cfg = {**self.cfg, **msg.get("data", {})}
                        self.cfg = new_cfg
                        self.engine.reset(new_cfg)
                        if self.exporter:
                            self.exporter.close()
                        self.exporter = CSVExporter()
                    conn.sendall(encode({"type": MSG_ACK, "msg": "config applied"}))

                elif cmd == CMD_RESET:
                    with self._lock:
                        self._running = False
                        self.engine.reset()
                        if self.exporter:
                            self.exporter.close()
                        self.exporter = CSVExporter()
                    snap = self.engine._snapshot()
                    self._send_snapshot(conn, snap)

                elif cmd == CMD_STEP:
                    with self._lock:
                        self._running = False
                        if self.engine.tick < self.cfg["total_ticks"]:
                            snap = self.engine.step()
                            if self.exporter:
                                self.exporter.write(snap)
                            self._send_snapshot(conn, snap)
                        else:
                            conn.sendall(encode({"type": MSG_ACK, "msg": "sim finished"}))

                elif cmd == CMD_START:
                    with self._lock:
                        self._running = True
                    # 在独立线程中连续运行
                    t = threading.Thread(
                        target=self._run_loop,
                        args=(conn,),
                        daemon=True
                    )
                    t.start()

                elif cmd == CMD_PAUSE:
                    with self._lock:
                        self._running = False
                    conn.sendall(encode({"type": MSG_ACK, "msg": "paused"}))

        except (ConnectionResetError, BrokenPipeError, OSError):
            pass
        finally:
            with self._lock:
                self._running = False
            f.close()
            conn.close()
            print(f"[Server] Client disconnected: {addr}")

    def _run_loop(self, conn: socket.socket):
        """连续运行仿真，每步推送快照"""
        while True:
            with self._lock:
                if not self._running:
                    break
                if self.engine.tick >= self.cfg["total_ticks"]:
                    self._running = False
                    break
                snap = self.engine.step()
                if self.exporter:
                    self.exporter.write(snap)

            try:
                self._send_snapshot(conn, snap)
            except (BrokenPipeError, OSError):
                with self._lock:
                    self._running = False
                break

            time.sleep(self.cfg.get("speed", 0.3))

        try:
            conn.sendall(encode({"type": MSG_ACK, "msg": "paused"}))
        except OSError:
            pass

    def _send_snapshot(self, conn: socket.socket, snap):
        d = snap.to_dict()
        d["seats"] = self.engine.get_seats_matrix()
        conn.sendall(encode(d))

    # ── 启动服务端 ────────────────────────────────────────────
    def start(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((HOST, PORT))
        srv.listen(5)
        print(f"[Server] Listening on {HOST}:{PORT}")
        while True:
            conn, addr = srv.accept()
            t = threading.Thread(
                target=self.handle_client,
                args=(conn, addr),
                daemon=True
            )
            t.start()


if __name__ == "__main__":
    SimServer().start()
