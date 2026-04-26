# server/engine.py  —  仿真引擎
import random
import math
from collections import deque
from typing import List, Optional

from models import Student, WindowQueue, TickSnapshot, State


class SimEngine:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self._rng = random.Random(cfg["seed"])
        self._init_state()

    # ── 初始化 ────────────────────────────────────────────────
    def _init_state(self):
        cfg = self.cfg
        self.tick = 0
        self.sid_counter = 0
        self.total_served = 0

        # 窗口队列
        self.windows: List[WindowQueue] = [
            WindowQueue(wid=i) for i in range(cfg["windows"])
        ]

        # 座位矩阵：0=空闲，>0=剩余就餐时间
        rows, cols = cfg["rows"], cfg["cols"]
        self.seats = [[0] * cols for _ in range(rows)]
        self.total_seats = rows * cols

        # 候座队列
        self.waiting: deque = deque()

    def reset(self, cfg: Optional[dict] = None):
        if cfg:
            self.cfg = cfg
        self._rng = random.Random(self.cfg["seed"])
        self._init_state()

    # ── 单步推进 ──────────────────────────────────────────────
    def step(self) -> TickSnapshot:
        self.tick += 1
        self._arrive()
        self._serve_windows()
        self._seat_and_eat()
        return self._snapshot()

    # ── 到达模块 ──────────────────────────────────────────────
    def _arrive(self):
        """泊松到达，最短队列分配"""
        lam = self.cfg["lam"]
        # 泊松随机数：用指数分布模拟
        n = 0
        t = 0.0
        while True:
            t += self._rng.expovariate(lam)
            if t > 1.0:
                break
            n += 1

        for _ in range(n):
            self.sid_counter += 1
            s = Student(sid=self.sid_counter)
            # 最短队列策略
            win = min(self.windows, key=lambda w: w.queue_len())
            win.queue.append(s)

    # ── 窗口服务模块 ──────────────────────────────────────────
    def _serve_windows(self):
        cfg = self.cfg
        for win in self.windows:
            # 推进当前服务
            if win.current is not None:
                win.current.remain_service -= 1
                if win.current.remain_service <= 0:
                    # 打饭完成 → 候座
                    win.current.state = State.WAITING_SEAT
                    self.waiting.append(win.current)
                    win.current = None
                    win.served_count += 1
                    self.total_served += 1

            # 取下一位
            if win.current is None and win.queue:
                s = win.queue.popleft()
                s.remain_service = self._rng.randint(
                    cfg["service_min"], cfg["service_max"]
                )
                s.state = State.QUEUING
                win.current = s

    # ── 餐桌就餐与离场模块 ────────────────────────────────────
    def _seat_and_eat(self):
        cfg = self.cfg
        rows, cols = cfg["rows"], cfg["cols"]

        # 就餐计时递减 & 离场
        for r in range(rows):
            for c in range(cols):
                if self.seats[r][c] > 0:
                    self.seats[r][c] -= 1

        # 入座：优先填满已有人的桌子（每4个座位为一桌）
        # 简化：直接按行优先找空位，优先选同行已有人的位置
        while self.waiting:
            seat = self._find_seat(rows, cols)
            if seat is None:
                break
            r, c = seat
            s = self.waiting.popleft()
            s.remain_eat = self._rng.randint(cfg["eat_min"], cfg["eat_max"])
            s.state = State.EATING
            s.seat = (r, c)
            self.seats[r][c] = s.remain_eat

    def _find_seat(self, rows, cols):
        """优先填满已有人就餐的行，再开新行"""
        # 找有人但未满的行
        for r in range(rows):
            row = self.seats[r]
            occupied = sum(1 for v in row if v > 0)
            if 0 < occupied < cols:
                for c in range(cols):
                    if row[c] == 0:
                        return (r, c)
        # 找完全空的行
        for r in range(rows):
            if all(v == 0 for v in self.seats[r]):
                return (r, 0)
        return None

    # ── 快照生成 ──────────────────────────────────────────────
    def _snapshot(self) -> TickSnapshot:
        rows, cols = self.cfg["rows"], self.cfg["cols"]
        in_hall = sum(
            1 for r in range(rows) for c in range(cols)
            if self.seats[r][c] > 0
        )
        empty = self.total_seats - in_hall
        return TickSnapshot(
            tick=self.tick,
            queues=[w.queue_len() for w in self.windows],
            in_hall=in_hall,
            empty_seats=empty,
            total_served=self.total_served,
            total_seats=self.total_seats,
        )

    def get_seats_matrix(self) -> list:
        """返回座位矩阵（供客户端展示用，1=占用 0=空闲）"""
        return [
            [1 if v > 0 else 0 for v in row]
            for row in self.seats
        ]
