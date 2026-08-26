"""Gestión reversible del inicio automático XDG para la cuenta del usuario."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path


class AutostartError(RuntimeError):
    pass


class AutostartManager:
    FILE_NAME = "lh-fan-controller.desktop"

    def __init__(self, executable: Path | str | None = None, config_home: Path | str | None = None):
        self.executable = Path(executable or _default_executable()).expanduser().resolve()
        base = Path(config_home).expanduser() if config_home else _config_home()
        self.directory = base / "autostart"
        self.path = self.directory / self.FILE_NAME

    @property
    def is_enabled(self) -> bool:
        return self.path.is_file()

    def set_enabled(self, enabled: bool) -> None:
        if enabled:
            self._install()
        else:
            try:
                self.path.unlink(missing_ok=True)
            except OSError as exc:
                raise AutostartError(f"No se pudo desactivar el inicio automático: {exc}") from exc

    def _install(self) -> None:
        if not self.executable.is_file():
            raise AutostartError(f"No se encontró el ejecutable: {self.executable}")
        content = (
            "[Desktop Entry]\n"
            "Version=1.0\n"
            "Type=Application\n"
            "Name=LH Fan Controller\n"
            "Comment=Control seguro de ventiladores mediante NBFC-Linux\n"
            f"Exec={_quote_exec(self.executable)}\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n"
        )
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            descriptor, temporary = tempfile.mkstemp(
                prefix=f".{self.FILE_NAME}.", dir=self.directory, text=True
            )
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                    handle.write(content)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(temporary, 0o644)
                os.replace(temporary, self.path)
            except Exception:
                Path(temporary).unlink(missing_ok=True)
                raise
        except OSError as exc:
            raise AutostartError(f"No se pudo configurar el inicio automático: {exc}") from exc


def _default_executable() -> Path:
    configured = os.environ.get("LH_FAN_CONTROLLER_EXECUTABLE")
    if configured:
        return Path(configured)
    installed = shutil.which("lh-fan-controller")
    return Path(installed or sys.argv[0])


def _config_home() -> Path:
    configured = os.environ.get("XDG_CONFIG_HOME")
    return Path(configured).expanduser() if configured else Path.home() / ".config"


def _quote_exec(path: Path) -> str:
    value = str(path)
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("`", "\\`")
        .replace("$", "\\$")
    )
    return f'"{escaped}"'
