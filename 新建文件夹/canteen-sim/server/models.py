# server/models.py  —  核心数据模型
from dataclasses import dataclass, field
from collections import deque
from enum import Enum, auto
from typing import List, Optional, Tuple


class State(Enum):
    QUEUING      = auto()   # 排队中
    WAITING_SEAT = auto()   # 候座
    EATING       = auto()   # 就餐中
    LEFT         = auto()   # 已离场


@dataclass
class Student:
    sid: int
    state: State = State.QUEUING
    remain_service: int = 0   # 剩余打饭时间（步）
    remain_eat: int = 0       # 剩余就餐时间（步）
    seat: Optional[Tuple[int, int]] = None  # (row, col)


@dataclass
class WindowQueue:
    wid: int
    queue: deque = field(default_factory=deque)   # 排队学生
    current: Optional[Student] = None             # 正在服务的学生
    served_count: int = 0                         # 累计服务份数

    def queue_len(self) -> int:
        return len(self.queue) + (1 if self.current else 0)


@dataclass
class TickSnapshot:
    tick: int
    queues: List[int]       # 各窗口队列长度
    in_hall: int            # 在堂人数
    empty_seats: int        # 空座数
    total_served: int       # 累计接待量
    total_seats: int        # 总座位数

    def to_dict(self) -> dict:
        return {
            "type":         "SNAPSHOT",
            "tick":         self.tick,
            "queues":       self.queues,
            "in_hall":      self.in_hall,
            "empty_seats":  self.empty_seats,
            "total_served": self.total_served,
            "total_seats":  self.total_seats,
        }
