"""Lectura ligera de métricas del sistema mediante /proc y /sys."""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class SystemMetrics:
    cpu_percent: Optional[float]
    cpu_temperature_c: Optional[float]
    memory_percent: Optional[float]
    memory_used_gib: Optional[float]
    memory_total_gib: Optional[float]
    gpu_name: str
    gpu_percent: Optional[float]
    gpu_temperature_c: Optional[float]


class SystemMetricsReader:
    """Mantiene únicamente la muestra CPU previa; no crea hilos ni temporizadores."""

    def __init__(self) -> None:
        self._previous_cpu: tuple[int, int] | None = None
        self._nvidia_smi = shutil.which("nvidia-smi")
        self._gpu = self._discover_drm_gpu()
        self._cpu_temperature_paths = self._discover_cpu_temperatures()

    def read(self) -> SystemMetrics:
        cpu_percent = self._read_cpu_percent()
        memory_percent, memory_used, memory_total = self._read_memory()
        gpu_name, gpu_percent, gpu_temperature = self._read_gpu()
        return SystemMetrics(
            cpu_percent=cpu_percent,
            cpu_temperature_c=self._read_max_temperature(self._cpu_temperature_paths),
            memory_percent=memory_percent,
            memory_used_gib=memory_used,
            memory_total_gib=memory_total,
            gpu_name=gpu_name,
            gpu_percent=gpu_percent,
            gpu_temperature_c=gpu_temperature,
        )

    def _read_cpu_percent(self) -> Optional[float]:
        try:
            fields = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0].split()[1:]
            values = [int(value) for value in fields]
        except (OSError, ValueError, IndexError):
            return None
        total = sum(values)
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        previous = self._previous_cpu
        self._previous_cpu = (total, idle)
        if previous is None:
            return None
        total_delta = total - previous[0]
        idle_delta = idle - previous[1]
        if total_delta <= 0:
            return None
        return max(0.0, min(100.0, 100.0 * (total_delta - idle_delta) / total_delta))

    @staticmethod
    def _read_memory() -> tuple[Optional[float], Optional[float], Optional[float]]:
        try:
            entries = {}
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                key, value = line.split(":", 1)
                entries[key] = int(value.strip().split()[0])
            total_kib = entries["MemTotal"]
            available_kib = entries["MemAvailable"]
        except (OSError, ValueError, KeyError, IndexError):
            return None, None, None
        used_kib = max(0, total_kib - available_kib)
        gib = 1024.0 * 1024.0
        return 100.0 * used_kib / total_kib, used_kib / gib, total_kib / gib

    def _read_gpu(self) -> tuple[str, Optional[float], Optional[float]]:
        if self._nvidia_smi:
            result = self._read_nvidia()
            if result is not None:
                return result
        if self._gpu is None:
            return "GPU no detectada", None, None
        name, busy_path, temperature_paths = self._gpu
        return name, self._read_number(busy_path), self._read_max_temperature(temperature_paths)

    def _read_nvidia(self) -> tuple[str, Optional[float], Optional[float]] | None:
        try:
            result = subprocess.run(
                [
                    self._nvidia_smi,
                    "--query-gpu=name,utilization.gpu,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=1.0,
                check=True,
            )
            first = result.stdout.splitlines()[0]
            name, usage, temperature = [part.strip() for part in first.split(",", 2)]
            return name, float(usage), float(temperature)
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            return None

    @staticmethod
    def _discover_drm_gpu() -> tuple[str, Path | None, tuple[Path, ...]] | None:
        vendor_names = {"0x8086": "Intel GPU", "0x1002": "AMD GPU", "0x10de": "NVIDIA GPU"}
        for card in sorted(Path("/sys/class/drm").glob("card[0-9]*")):
            device = card / "device"
            vendor = _read_text(device / "vendor").lower()
            name = vendor_names.get(vendor, "GPU")
            busy_path = device / "gpu_busy_percent"
            temperatures = tuple(device.glob("hwmon/hwmon*/temp*_input"))
            return name, busy_path if busy_path.exists() else None, temperatures
        return None

    @staticmethod
    def _discover_cpu_temperatures() -> tuple[Path, ...]:
        paths: list[Path] = []
        for hwmon in Path("/sys/class/hwmon").glob("hwmon*"):
            if _read_text(hwmon / "name") in {"coretemp", "k10temp", "zenpower"}:
                paths.extend(hwmon.glob("temp*_input"))
        return tuple(paths)

    @classmethod
    def _read_max_temperature(cls, paths: tuple[Path, ...]) -> Optional[float]:
        values = [value / 1000.0 for path in paths if (value := cls._read_number(path)) is not None]
        return max(values) if values else None

    @staticmethod
    def _read_number(path: Path | None) -> Optional[float]:
        if path is None:
            return None
        try:
            return float(path.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return None


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
