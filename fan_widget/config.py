"""Configuración persistente de la aplicación (almacenada vía QSettings)."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Optional

from PyQt6.QtCore import QSettings

ORG_NAME = "DaniTools"
APP_NAME = "FanWidget"


@dataclass
class AppConfig:
    poll_interval_ms: int = 1000
    minimize_to_tray: bool = True
    start_minimized: bool = False
    always_on_top: bool = False
    temp_warning_c: float = 75.0
    temp_critical_c: float = 90.0
    notify_on_critical: bool = True
    nbfc_path_override: Optional[str] = None
    control_mode: str = "normal"
    first_run_completed: bool = False
    selected_profile: Optional[str] = None
    autostart_enabled: bool = False
    startup_profile: str = "normal"
    open_monitor_on_start: bool = False
    show_splash: bool = True

    MIN_POLL_INTERVAL_MS = 250
    MAX_POLL_INTERVAL_MS = 60_000

    @classmethod
    def load(cls) -> "AppConfig":
        settings = QSettings(ORG_NAME, APP_NAME)
        defaults = cls()
        config = cls(
            poll_interval_ms=_to_int(
                settings.value("poll_interval_ms", defaults.poll_interval_ms),
                defaults.poll_interval_ms,
            ),
            minimize_to_tray=_to_bool(settings.value("minimize_to_tray", defaults.minimize_to_tray)),
            start_minimized=_to_bool(settings.value("start_minimized", defaults.start_minimized)),
            always_on_top=_to_bool(settings.value("always_on_top", defaults.always_on_top)),
            temp_warning_c=_to_float(
                settings.value("temp_warning_c", defaults.temp_warning_c), defaults.temp_warning_c
            ),
            temp_critical_c=_to_float(
                settings.value("temp_critical_c", defaults.temp_critical_c), defaults.temp_critical_c
            ),
            notify_on_critical=_to_bool(settings.value("notify_on_critical", defaults.notify_on_critical)),
            nbfc_path_override=settings.value("nbfc_path_override", defaults.nbfc_path_override) or None,
            control_mode=str(settings.value("control_mode", defaults.control_mode)),
            first_run_completed=_to_bool(
                settings.value("first_run_completed", defaults.first_run_completed)
            ),
            selected_profile=settings.value("selected_profile", defaults.selected_profile) or None,
            autostart_enabled=_to_bool(
                settings.value("autostart_enabled", defaults.autostart_enabled)
            ),
            startup_profile=str(settings.value("startup_profile", defaults.startup_profile)),
            open_monitor_on_start=_to_bool(
                settings.value("open_monitor_on_start", defaults.open_monitor_on_start)
            ),
            show_splash=_to_bool(settings.value("show_splash", defaults.show_splash)),
        )
        config.validate()
        return config

    def validate(self) -> None:
        """Normaliza valores persistidos o recibidos por CLI a rangos seguros."""
        self.poll_interval_ms = max(
            self.MIN_POLL_INTERVAL_MS,
            min(self.MAX_POLL_INTERVAL_MS, int(self.poll_interval_ms)),
        )
        self.temp_warning_c = max(0.0, min(120.0, float(self.temp_warning_c)))
        self.temp_critical_c = max(0.0, min(120.0, float(self.temp_critical_c)))
        if self.temp_critical_c <= self.temp_warning_c:
            self.temp_warning_c = 75.0
            self.temp_critical_c = 90.0
        if self.control_mode not in ("nbfc", "eco", "normal", "performance", "manual"):
            self.control_mode = "normal"
        if self.startup_profile not in ("last", "nbfc", "eco", "normal", "performance"):
            self.startup_profile = "normal"

    def save(self) -> None:
        self.validate()
        settings = QSettings(ORG_NAME, APP_NAME)
        for key, value in asdict(self).items():
            settings.setValue(key, value)
        settings.sync()

    def save_control_mode(self) -> None:
        """Persiste solo el modo, sin convertir opciones CLI temporales en ajustes."""
        self.validate()
        settings = QSettings(ORG_NAME, APP_NAME)
        settings.setValue("control_mode", self.control_mode)
        settings.sync()

    def save_profile_setup(self) -> None:
        """Persiste solo el asistente, sin guardar opciones CLI temporales."""
        settings = QSettings(ORG_NAME, APP_NAME)
        settings.setValue("first_run_completed", self.first_run_completed)
        settings.setValue("selected_profile", self.selected_profile or "")
        settings.sync()


def _to_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _to_int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _to_float(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
