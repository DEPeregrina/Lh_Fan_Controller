"""Detección y activación conservadora de perfiles instalados por NBFC-Linux."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .profile_tools import SystemFingerprint


class ProfileSelectionError(RuntimeError):
    """Fallo controlado durante la detección o activación de un perfil."""


@dataclass(frozen=True)
class ProfileCandidate:
    identifier: str
    name: str
    confidence: int
    reason: str
    is_current: bool = False


@dataclass(frozen=True)
class ProfileDiscovery:
    vendor: str
    model: str
    candidates: tuple[ProfileCandidate, ...]
    warning: str | None = None


CommandRunner = Callable[[list[str], float], subprocess.CompletedProcess[str]]


def discover_profiles(
    nbfc_path: str | None = None,
    *,
    fingerprint: SystemFingerprint | None = None,
    settings_path: Path | str = "/etc/nbfc/nbfc.json",
    runner: CommandRunner | None = None,
) -> ProfileDiscovery:
    """Usa la recomendación del propio NBFC y antepone el perfil ya activo."""
    system = fingerprint or SystemFingerprint.detect()
    executable = nbfc_path or shutil.which("nbfc")
    if executable is None:
        return ProfileDiscovery(system.vendor, system.model, (), "NBFC-Linux no está instalado")

    current = _read_selected_config(Path(settings_path))
    recommendations: list[str] = []
    warning: str | None = None
    try:
        result = (runner or _run_command)([executable, "config", "--recommend"], 8.0)
        if result.returncode == 0:
            recommendations = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        else:
            warning = (result.stderr or result.stdout).strip() or "NBFC no pudo recomendar perfiles"
    except (OSError, subprocess.TimeoutExpired) as exc:
        warning = f"No se pudieron consultar los perfiles: {exc}"

    candidates: list[ProfileCandidate] = []
    seen: set[str] = set()
    if current:
        candidates.append(
            ProfileCandidate(
                identifier=current,
                name=_display_name(current),
                confidence=100,
                reason="Perfil activo actualmente",
                is_current=True,
            )
        )
        seen.add(_profile_key(current))

    model_key = _profile_key(system.model)
    for index, identifier in enumerate(recommendations):
        key = _profile_key(identifier)
        if not key or key in seen:
            continue
        exact = key == model_key
        candidates.append(
            ProfileCandidate(
                identifier=identifier,
                name=_display_name(identifier),
                confidence=95 if exact else max(60, 85 - index * 3),
                reason="Coincidencia exacta del modelo" if exact else "Recomendado por NBFC-Linux",
            )
        )
        seen.add(key)

    if not candidates and warning is None:
        warning = "No se encontró un perfil compatible; no se activará ningún perfil genérico"
    return ProfileDiscovery(system.vendor, system.model, tuple(candidates), warning)


class ProfileActivator:
    """Invoca NBFC directamente; pkexec solo presenta la autenticación del sistema."""

    def __init__(self, nbfc_path: str | None = None, pkexec_path: str | None = None):
        self.nbfc_path = nbfc_path or shutil.which("nbfc")
        self.pkexec_path = pkexec_path if pkexec_path is not None else shutil.which("pkexec")

    def configure_read_only(
        self, profile_identifier: str, previous_identifier: str | None = None
    ) -> None:
        self._validate()
        self._privileged([self.nbfc_path, "config", "--set", profile_identifier])
        try:
            self._privileged([self.nbfc_path, "restart", "--read-only"])
        except ProfileSelectionError as restart_error:
            rollback = (
                [self.nbfc_path, "config", "--set", previous_identifier]
                if previous_identifier
                else [self.nbfc_path, "config", "--reset"]
            )
            try:
                self._privileged(rollback)
            except ProfileSelectionError as rollback_error:
                raise ProfileSelectionError(
                    f"No se pudo iniciar el modo seguro ({restart_error}) ni restaurar "
                    f"la selección anterior ({rollback_error}). No reinicies NBFC hasta revisarlo."
                ) from restart_error
            raise ProfileSelectionError(
                f"No se pudo iniciar el modo seguro; se restauró la selección anterior: {restart_error}"
            ) from restart_error

    def enable_write_mode(self) -> None:
        self._validate()
        self._privileged([self.nbfc_path, "restart"])

    def _validate(self) -> None:
        if not self.nbfc_path:
            raise ProfileSelectionError("NBFC-Linux no está instalado")
        if os.geteuid() != 0 and not self.pkexec_path:
            raise ProfileSelectionError(
                "No está disponible el diálogo de autorización del sistema (pkexec)"
            )

    def _privileged(self, command: list[str | None]) -> None:
        args = [str(part) for part in command if part is not None]
        if os.geteuid() != 0:
            args.insert(0, str(self.pkexec_path))
        try:
            result = subprocess.run(args, capture_output=True, text=True, timeout=120, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ProfileSelectionError("La autorización del sistema agotó el tiempo de espera") from exc
        except OSError as exc:
            raise ProfileSelectionError(f"No se pudo ejecutar NBFC: {exc}") from exc
        if result.returncode != 0:
            message = (result.stderr or result.stdout).strip()
            if result.returncode in (126, 127) and not message:
                message = "Autorización cancelada"
            raise ProfileSelectionError(message or f"NBFC terminó con código {result.returncode}")


def _run_command(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)


def _read_selected_config(path: Path) -> str | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    selected = data.get("SelectedConfigId") if isinstance(data, dict) else None
    return selected.strip() if isinstance(selected, str) and selected.strip() else None


def _display_name(identifier: str) -> str:
    value = identifier.strip()
    return Path(value).stem if value.endswith(".json") or "/" in value else value


def _profile_key(identifier: str) -> str:
    return "".join(character for character in _display_name(identifier).casefold() if character.isalnum())
