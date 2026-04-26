# shared/protocol.py  —  C/S 通信协议常量与消息构造
import json

# 控制指令 type 字段
CMD_START  = "START"
CMD_PAUSE  = "PAUSE"
CMD_STEP   = "STEP"
CMD_RESET  = "RESET"
CMD_CONFIG = "CONFIG"

# 响应 type 字段
MSG_SNAPSHOT = "SNAPSHOT"
MSG_ACK      = "ACK"
MSG_ERROR    = "ERROR"

def encode(obj: dict) -> bytes:
    """序列化为 NDJSON（换行结尾）"""
    return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")

def decode(line: str) -> dict:
    """反序列化一行 NDJSON"""
    return json.loads(line.strip())

# 默认仿真配置
DEFAULT_CONFIG = {
    "windows":      4,      # 打饭窗口数
    "rows":         10,     # 座位行数
    "cols":         8,      # 座位列数
    "lam":          3.0,    # 泊松到达率（人/步）
    "service_min":  2,      # 最短服务时间（步）
    "service_max":  5,      # 最长服务时间（步）
    "eat_min":      8,      # 最短就餐时间（步）
    "eat_max":      20,     # 最长就餐时间（步）
    "total_ticks":  200,    # 仿真总步数
    "seed":         42,     # 随机种子
    "speed":        0.3,    # 连续运行每步间隔（秒）
}
