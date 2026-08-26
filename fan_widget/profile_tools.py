"""Creación y validación conservadora de perfiles NBFC-Linux."""
from __future__ import annotations

import copy
import json
import os
import platform
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ProfileValidationError(ValueError):
    pass


@dataclass(frozen=True)
class SystemFingerprint:
    vendor: str
    model: str
    version: str
    kernel: str

    @classmethod
    def detect(cls) -> "SystemFingerprint":
        dmi = Path("/sys/class/dmi/id")
        return cls(
            vendor=_read_text(dmi / "sys_vendor"),
            model=_read_text(dmi / "product_name"),
            version=_read_text(dmi / "product_version"),
            kernel=platform.release(),
        )


def load_profile(path: Path | str) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProfileValidationError(f"No se pudo leer el perfil: {exc}") from exc
    if not isinstance(data, dict):
        raise ProfileValidationError("La raíz del perfil debe ser un objeto JSON")
    return data


def validate_profile(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    model = data.get("NotebookModel")
    if not isinstance(model, str) or not model.strip():
        errors.append("NotebookModel debe ser un texto no vacío")
    critical = data.get("CriticalTemperature", 75)
    offset = data.get("CriticalTemperatureOffset", 15)
    if not _integer_between(critical, 40, 110):
        errors.append("CriticalTemperature debe ser un entero entre 40 y 110")
    if not _integer_between(offset, 1, 30):
        errors.append("CriticalTemperatureOffset debe ser un entero entre 1 y 30")
    if isinstance(critical, int) and isinstance(offset, int) and critical - offset < 30:
        errors.append("La salida del modo crítico no puede quedar por debajo de 30 °C")

    fans = data.get("FanConfigurations")
    if not isinstance(fans, list) or not fans:
        errors.append("FanConfigurations debe contener al menos un ventilador")
        return errors
    for index, fan in enumerate(fans):
        prefix = f"FanConfigurations[{index}]"
        if not isinstance(fan, dict):
            errors.append(f"{prefix} debe ser un objeto")
            continue
        _validate_fan(fan, prefix, errors, bool(data.get("ReadWriteWords")))
    return errors


def build_calibrated_profile(
    base: dict[str, Any],
    *,
    notebook_model: str,
    author: str,
    critical_temperature: int,
    critical_offset: int,
    max_speed_values: list[int] | None = None,
) -> dict[str, Any]:
    """Clona un perfil de lectura validada y modifica solo metadatos/escala."""
    profile = copy.deepcopy(base)
    profile["NotebookModel"] = notebook_model.strip()
    profile["Author"] = author.strip()
    profile["CriticalTemperature"] = int(critical_temperature)
    profile["CriticalTemperatureOffset"] = int(critical_offset)
    if max_speed_values is not None:
        fans = profile.get("FanConfigurations", [])
        if len(max_speed_values) != len(fans):
            raise ProfileValidationError("Debe indicarse un MaxSpeedValue por ventilador")
        for fan, value in zip(fans, max_speed_values):
            fan["MaxSpeedValue"] = int(value)
    errors = validate_profile(profile)
    if errors:
        raise ProfileValidationError("; ".join(errors))
    return profile


def save_profile(profile: dict[str, Any], destination: Path | str) -> Path:
    target = Path(destination).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def diagnostic_report() -> dict[str, Any]:
    fingerprint = SystemFingerprint.detect()
    report: dict[str, Any] = {
        "system": fingerprint.__dict__,
        "nbfc_path": None,
        "nbfc_model": None,
        "service_status": None,
        "socket": {},
    }
    socket_path = Path("/var/run/nbfc_service.socket")
    try:
        socket_stat = socket_path.stat()
        report["socket"] = {
            "path": str(socket_path),
            "exists": True,
            "mode": oct(socket_stat.st_mode & 0o777),
            "readable": os.access(socket_path, os.R_OK),
            "writable": os.access(socket_path, os.W_OK),
        }
    except OSError:
        report["socket"] = {"path": str(socket_path), "exists": False}
    path = _which("nbfc")
    report["nbfc_path"] = path
    if path:
        report["nbfc_model"] = _safe_command([path, "get-model-name"])
        report["service_status"] = _safe_command([path, "status"])
    return report


def _validate_fan(fan: dict[str, Any], prefix: str, errors: list[str], words: bool) -> None:
    limit = 65_535 if words else 255
    read_keys = [key for key in ("ReadRegister", "ReadAcpiMethod", "ReadLuaCode") if key in fan]
    write_keys = [key for key in ("WriteRegister", "WriteAcpiMethod", "WriteLuaCode") if key in fan]
    if len(read_keys) != 1:
        errors.append(f"{prefix} debe definir exactamente un método de lectura")
    if len(write_keys) != 1:
        errors.append(f"{prefix} debe definir exactamente un método de escritura")
    for key in ("ReadRegister", "WriteRegister"):
        if key in fan and not _integer_between(fan[key], 0, 255):
            errors.append(f"{prefix}.{key} debe estar entre 0 y 255")
    for key in ("MinSpeedValue", "MaxSpeedValue"):
        if not _integer_between(fan.get(key), 0, limit):
            errors.append(f"{prefix}.{key} debe ser un entero entre 0 y {limit}")
    method = fan.get("WriteAcpiMethod")
    if isinstance(method, str) and "$" not in method:
        errors.append(f"{prefix}.WriteAcpiMethod debe contener el marcador $")
    thresholds = fan.get("TemperatureThresholds", [])
    if thresholds and not isinstance(thresholds, list):
        errors.append(f"{prefix}.TemperatureThresholds debe ser una lista")


def _integer_between(value: Any, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


def _which(name: str) -> str | None:
    import shutil

    return shutil.which(name)


def _safe_command(args: list[str]) -> str:
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=5, check=False)
    except OSError as exc:
        return f"ERROR: {exc}"
    return (result.stdout or result.stderr).strip()
