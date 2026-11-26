import shutil
import subprocess
import threading
import time

import psutil


def read_gpu():
    """GPU utilisation(%) and used GPU memory(MB)"""
    if shutil.which("nvidia-smi") is None:
        return None, None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5).stdout
        percent, memory = out.splitlines()[0].split(",")
        return float(percent), float(memory)
    except Exception:
        return None, None


def gpu_name():
    if shutil.which("nvidia-smi") is None:
        return "none"
    out = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                         capture_output=True, text=True).stdout
    return out.strip().splitlines()[0] if out.strip() else "none"


class Monitor(threading.Thread):

    def __init__(self):
        super().__init__(daemon=True)
        self.process = psutil.Process()
        self.samples = []
        self.running = True

    def run(self):
        start = time.perf_counter()
        self.process.cpu_percent()
        while self.running:
            time.sleep(0.5)
            gpu_percent, gpu_memory = read_gpu()
            self.samples.append((
                time.perf_counter() - start,
                self.process.cpu_percent(),
                self.process.memory_info().rss / 1e6,
                gpu_percent,
                gpu_memory,
            ))

    def stop(self):
        self.running = False
        self.join()
