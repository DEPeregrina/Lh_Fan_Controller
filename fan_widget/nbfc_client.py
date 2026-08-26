"""Cliente de dominio para NBFC-Linux.

Usa primero el protocolo JSON sobre el socket Unix del servicio. La CLI queda
como fallback para versiones antiguas o instalaciones con otro socket.
"""
from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

DEFAULT_SOCKET_PATH = Path("/var/run/nbfc_service.socket")
_DELIMITER = b"\nEND"
_MAX_RESPONSE_BYTES = 1_048_576


class NbfcError(Exception):
    """Error base para cualquier fallo relacionado con NBFC."""


class NbfcNotFoundError(NbfcError):
    """No existe ni socket ni cliente CLI disponible."""


class NbfcCommandError(NbfcError):
    """NBFC rechazó una orden o devolvió datos inválidos."""


class NbfcTimeoutError(NbfcError):
    """NBFC no respondió dentro del tiempo límite."""


@dataclass(frozen=True)
class FanStatus:
    index: int
    name: str
    temperature_c: Optional[float]
    current_speed_percent: Optional[int]
    target_speed_percent: Optional[int]
    requested_speed_percent: Optional[int]
    auto_control_enabled: Optional[bool]
    critical_mode_enabled: Optional[bool]
    speed_steps: Optional[int]

    @property
    def is_valid(self) -> bool:
        return self.temperature_c is not None or self.current_speed_percent is not None


@dataclass(frozen=True)
class NbfcStatus:
    fans: tuple[FanStatus, ...]
    read_only: Optional[bool] = None
    selected_config: Optional[str] = None

    @property
    def is_valid(self) -> bool:
        return any(fan.is_valid for fan in self.fans)

    @property
    def primary_fan(self) -> Optional[FanStatus]:
        return self.fans[0] if self.fans else None

    @property
    def temperature_c(self) -> Optional[float]:
        return self.primary_fan.temperature_c if self.primary_fan else None

    @property
    def fan_speed_percent(self) -> Optional[int]:
        return self.primary_fan.current_speed_percent if self.primary_fan else None

    @property
    def fan_speed_target_percent(self) -> Optional[int]:
        return self.primary_fan.target_speed_percent if self.primary_fan else None

    @property
    def auto_control_enabled(self) -> Optional[bool]:
        return self.primary_fan.auto_control_enabled if self.primary_fan else None


_NUMBER = r"([+-]?\d+(?:[.,]\d+)?)"
_TEMP_RE = re.compile(rf"Temperature\s*:\s*{_NUMBER}", re.IGNORECASE)
_FAN_RE = re.compile(rf"Current Fan Speed\s*:\s*{_NUMBER}", re.IGNORECASE)
_FAN_TARGET_RE = re.compile(rf"Target Fan Speed\s*:\s*{_NUMBER}", re.IGNORECASE)
_REQUESTED_RE = re.compile(rf"Requested Fan Speed\s*:\s*{_NUMBER}", re.IGNORECASE)
_STEPS_RE = re.compile(r"Fan Speed Steps\s*:\s*(\d+)", re.IGNORECASE)
_AUTO_RE = re.compile(r"Auto Control Enabled\s*:\s*(true|false)", re.IGNORECASE)
_CRITICAL_RE = re.compile(r"Critical Mode Enabled\s*:\s*(true|false)", re.IGNORECASE)
_READ_ONLY_RE = re.compile(r"Read-only\s*:\s*(true|false)", re.IGNORECASE)
_CONFIG_RE = re.compile(r"Selected Config Name\s*:\s*(.+)", re.IGNORECASE)
_FAN_BLOCK_RE = re.compile(
    r"Fan Display Name\s*:\s*(?P<name>[^\r\n]*)(?P<body>.*?)(?=\n\s*Fan Display Name\s*:|\Z)",
    re.IGNORECASE | re.DOTALL,
)


class NbfcClient:
    """Cliente sin estado mutable y seguro para uso desde trabajadores."""

    def __init__(
        self,
        nbfc_path: Optional[str] = None,
        timeout_s: float = 3.0,
        socket_path: Path | str = DEFAULT_SOCKET_PATH,
    ):
        self.timeout_s = timeout_s
        self.socket_path = Path(socket_path)
        self._nbfc_path = nbfc_path or shutil.which("nbfc")

    @property
    def is_available(self) -> bool:
        return self.socket_path.exists() or self._nbfc_path is not None

    @property
    def path(self) -> str:
        if self._nbfc_path is None:
            raise NbfcNotFoundError("nbfc no está instalado o no está en el PATH")
        return self._nbfc_path

    def get_status(self) -> NbfcStatus:
        socket_error: NbfcError | None = None
        if self.socket_path.exists():
            try:
                status = self._status_from_json(self._request({"Command": "status"}))
                if status.is_valid:
                    return status
                raise NbfcCommandError("NBFC devolvió un estado JSON sin ventiladores válidos")
            except NbfcError as exc:
                socket_error = exc
        try:
            status = self._parse_status(self._run([self.path, "status"]))
        except NbfcError:
            if socket_error is not None:
                raise socket_error
            raise
        if not status.is_valid:
            raise NbfcCommandError("nbfc devolvió un estado sin temperatura ni velocidad")
        return status

    def set_speed(self, percent: int, fan_index: Optional[int] = None) -> None:
        speed = max(0, min(100, int(percent)))
        command: dict[str, Any] = {"Command": "set-fan-speed", "Speed": speed}
        if fan_index is not None:
            command["Fan"] = _validated_fan_index(fan_index)
        if self.socket_path.exists():
            try:
                self._request(command)
                return
            except NbfcError:
                if self._nbfc_path is None:
                    raise
        args = [self.path, "set", "-s", str(speed)]
        if fan_index is not None:
            args.extend(["-f", str(_validated_fan_index(fan_index))])
        self._run(args)

    def set_auto(self, fan_index: Optional[int] = None) -> None:
        command: dict[str, Any] = {"Command": "set-fan-speed", "Speed": "auto"}
        if fan_index is not None:
            command["Fan"] = _validated_fan_index(fan_index)
        if self.socket_path.exists():
            try:
                self._request(command)
                return
            except NbfcError:
                if self._nbfc_path is None:
                    raise
        args = [self.path, "set", "-a"]
        if fan_index is not None:
            args.extend(["-f", str(_validated_fan_index(fan_index))])
        self._run(args)

    def set_speeds(self, speeds_by_fan: dict[int, int]) -> None:
        """Aplica una instantánea completa manteniendo el orden por ventilador."""
        for fan_index, speed in sorted(speeds_by_fan.items()):
            self.set_speed(speed, fan_index)

    def set_auto_all(self, fan_count: int) -> None:
        """Devuelve cada ventilador conocido al control automático de NBFC."""
        for fan_index in range(max(0, int(fan_count))):
            self.set_auto(fan_index)

    def _request(self, command: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(command, separators=(",", ":")).encode("utf-8") + _DELIMITER
        data = bytearray()
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.settimeout(self.timeout_s)
                client.connect(str(self.socket_path))
                client.sendall(payload)
                while _DELIMITER not in data:
                    chunk = client.recv(65_536)
                    if not chunk:
                        raise NbfcCommandError("El socket NBFC cerró la conexión sin respuesta completa")
                    data.extend(chunk)
                    if len(data) > _MAX_RESPONSE_BYTES:
                        raise NbfcCommandError("La respuesta de NBFC excede el límite de seguridad")
        except socket.timeout as exc:
            raise NbfcTimeoutError(f"NBFC no respondió en {self.timeout_s}s") from exc
        except FileNotFoundError as exc:
            raise NbfcNotFoundError(f"No existe el socket {self.socket_path}") from exc
        except OSError as exc:
            raise NbfcCommandError(f"No se pudo comunicar con el socket NBFC: {exc}") from exc
        raw = bytes(data).split(_DELIMITER, 1)[0]
        try:
            response = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise NbfcCommandError("NBFC devolvió JSON inválido") from exc
        if not isinstance(response, dict):
            raise NbfcCommandError("NBFC devolvió una respuesta inesperada")
        error = response.get("Error") or response.get("error")
        if error:
            raise NbfcCommandError(str(error))
        return response

    def _run(self, args: list[str]) -> str:
        try:
            result = subprocess.run(
                args, check=True, timeout=self.timeout_s, capture_output=True, text=True
            )
            return result.stdout
        except subprocess.CalledProcessError as exc:
            raise NbfcCommandError((exc.stderr or "").strip() or str(exc)) from exc
        except subprocess.TimeoutExpired as exc:
            raise NbfcTimeoutError(f"nbfc no respondió en {self.timeout_s}s") from exc
        except FileNotFoundError as exc:
            raise NbfcNotFoundError(str(exc)) from exc
        except OSError as exc:
            raise NbfcCommandError(f"No se pudo ejecutar nbfc: {exc}") from exc

    @staticmethod
    def _status_from_json(raw: dict[str, Any]) -> NbfcStatus:
        fans_raw = raw.get("Fans")
        if not isinstance(fans_raw, list):
            fans_raw = []
        fans = tuple(
            FanStatus(
                index=index,
                name=str(item.get("Name") or f"Fan #{index + 1}"),
                temperature_c=_optional_float(item.get("Temperature")),
                current_speed_percent=_optional_percent(item.get("CurrentSpeed")),
                target_speed_percent=_optional_percent(item.get("TargetSpeed")),
                requested_speed_percent=_optional_percent(item.get("RequestedSpeed")),
                auto_control_enabled=_optional_bool(item.get("AutoMode")),
                critical_mode_enabled=_optional_bool(item.get("Critical")),
                speed_steps=_optional_int(item.get("SpeedSteps")),
            )
            for index, item in enumerate(fans_raw)
            if isinstance(item, dict)
        )
        return NbfcStatus(
            fans=fans,
            read_only=_optional_bool(raw.get("ReadOnly")),
            selected_config=str(raw["SelectedConfigId"]) if raw.get("SelectedConfigId") else None,
        )

    @staticmethod
    def _parse_status(raw: str) -> NbfcStatus:
        fans: list[FanStatus] = []
        for index, match in enumerate(_FAN_BLOCK_RE.finditer(raw)):
            body = match.group("body")
            fans.append(
                FanStatus(
                    index=index,
                    name=match.group("name").strip() or f"Fan #{index + 1}",
                    temperature_c=_match_number(_TEMP_RE, body),
                    current_speed_percent=_match_percent(_FAN_RE, body),
                    target_speed_percent=_match_percent(_FAN_TARGET_RE, body),
                    requested_speed_percent=_match_percent(_REQUESTED_RE, body),
                    auto_control_enabled=_match_bool(_AUTO_RE, body),
                    critical_mode_enabled=_match_bool(_CRITICAL_RE, body),
                    speed_steps=_match_int(_STEPS_RE, body),
                )
            )
        if not fans and (_TEMP_RE.search(raw) or _FAN_RE.search(raw)):
            fans.append(
                FanStatus(
                    index=0,
                    name="Fan #1",
                    temperature_c=_match_number(_TEMP_RE, raw),
                    current_speed_percent=_match_percent(_FAN_RE, raw),
                    target_speed_percent=_match_percent(_FAN_TARGET_RE, raw),
                    requested_speed_percent=_match_percent(_REQUESTED_RE, raw),
                    auto_control_enabled=_match_bool(_AUTO_RE, raw),
                    critical_mode_enabled=_match_bool(_CRITICAL_RE, raw),
                    speed_steps=_match_int(_STEPS_RE, raw),
                )
            )
        config_match = _CONFIG_RE.search(raw)
        return NbfcStatus(
            fans=tuple(fans),
            read_only=_match_bool(_READ_ONLY_RE, raw),
            selected_config=config_match.group(1).strip() if config_match else None,
        )


def _validated_fan_index(value: int) -> int:
    index = int(value)
    if index < 0 or index > 255:
        raise ValueError("El índice de ventilador debe estar entre 0 y 255")
    return index


def _parse_number(value: str) -> float:
    return float(value.replace(",", "."))


def _optional_float(value: Any) -> Optional[float]:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _optional_percent(value: Any) -> Optional[int]:
    parsed = _optional_float(value)
    return round(parsed) if parsed is not None else None


def _optional_int(value: Any) -> Optional[int]:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _optional_bool(value: Any) -> Optional[bool]:
    return value if isinstance(value, bool) else None


def _match_number(pattern: re.Pattern[str], raw: str) -> Optional[float]:
    match = pattern.search(raw)
    return _parse_number(match.group(1)) if match else None


def _match_percent(pattern: re.Pattern[str], raw: str) -> Optional[int]:
    value = _match_number(pattern, raw)
    return round(value) if value is not None else None


def _match_int(pattern: re.Pattern[str], raw: str) -> Optional[int]:
    match = pattern.search(raw)
    return int(match.group(1)) if match else None


def _match_bool(pattern: re.Pattern[str], raw: str) -> Optional[bool]:
    match = pattern.search(raw)
    return match.group(1).lower() == "true" if match else None
