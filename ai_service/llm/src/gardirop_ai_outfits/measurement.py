"""Labelled process-RSS samples and whole-device GPU samples, not an allocator peak fiction."""

import os
import subprocess
import threading
import time
from pathlib import Path


class MemorySampler:
    def __init__(self, child_pid=None):
        self.child_pid = child_pid
        self.samples = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _rss(self, pid):
        try:
            return int(Path(f"/proc/{pid}/status").read_text().split("VmRSS:")[1].split()[0]) * 1024
        except (OSError, IndexError):
            return None

    def _run(self):
        gpu_available = True
        while not self.stop.is_set():
            row = {
                "monotonic": time.monotonic(),
                "parentRssBytes": self._rss(os.getpid()),
                "narratorRssBytes": self._rss(self.child_pid) if self.child_pid else None,
            }
            if gpu_available:
                try:
                    r = subprocess.run(
                        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                        capture_output=True,
                        text=True,
                        timeout=2,
                        check=True,
                    )
                    row["wholeDeviceGpuMiB"] = [int(x.strip()) for x in r.stdout.splitlines()]
                except (OSError, ValueError, subprocess.SubprocessError):
                    gpu_available = False
            self.samples.append(row)
            self.stop.wait(0.2)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=3)

    def summary(self):
        def maximum(key):
            values = [r[key] for r in self.samples if r.get(key) is not None]
            return max(values) if values else None

        gpu = [r["wholeDeviceGpuMiB"] for r in self.samples if "wholeDeviceGpuMiB" in r]
        return {
            "parentPeakSampledRssBytes": maximum("parentRssBytes"),
            "narratorPeakSampledRssBytes": maximum("narratorRssBytes"),
            "wholeDevicePeakSampledGpuMiB": [max(v[i] for v in gpu) for i in range(len(gpu[0]))]
            if gpu
            else None,
            "samples": len(self.samples),
            "scope": "RSS maxima sampled at ~0.2s; RSS includes shared pages. GPU covers the WHOLE device including other services, not a true allocation peak.",
        }
