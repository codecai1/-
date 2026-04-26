# server/exporter.py  —  CSV 过程数据导出
import csv
import os
from datetime import datetime
from models import TickSnapshot


class CSVExporter:
    def __init__(self, output_dir: str = "output"):
        os.makedirs(output_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.path = os.path.join(output_dir, f"sim_{ts}.csv")
        self._file = open(self.path, "w", newline="", encoding="utf-8-sig")
        self._writer = None
        self._header_written = False

    def write(self, snap: TickSnapshot):
        row = {
            "tick":         snap.tick,
            "in_hall":      snap.in_hall,
            "empty_seats":  snap.empty_seats,
            "total_served": snap.total_served,
        }
        for i, q in enumerate(snap.queues):
            row[f"queue_{i}"] = q

        if not self._header_written:
            self._writer = csv.DictWriter(self._file, fieldnames=list(row.keys()))
            self._writer.writeheader()
            self._header_written = True

        self._writer.writerow(row)
        self._file.flush()

    def close(self):
        self._file.close()
