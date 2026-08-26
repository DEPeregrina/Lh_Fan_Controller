"""Curvas progresivas de ventilación gestionadas por la aplicación."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FanPreset:
    key: str
    label: str
    description: str
    points: tuple[tuple[float, int], ...]

    def speed_for_temperature(self, temperature_c: float) -> int:
        """Interpola la curva y cuantiza a pasos de 5% para evitar oscilaciones."""
        temperature = float(temperature_c)
        if temperature <= self.points[0][0]:
            return self.points[0][1]
        for (low_temp, low_speed), (high_temp, high_speed) in zip(
            self.points, self.points[1:]
        ):
            if temperature <= high_temp:
                fraction = (temperature - low_temp) / (high_temp - low_temp)
                speed = low_speed + fraction * (high_speed - low_speed)
                return max(0, min(100, int(round(speed / 5.0) * 5)))
        return self.points[-1][1]


PRESETS: dict[str, FanPreset] = {
    "eco": FanPreset(
        key="eco",
        label="ECO",
        description="Uso ligero: navegador, correo y documentos",
        points=((35, 20), (50, 30), (65, 50), (75, 75), (82, 100)),
    ),
    "normal": FanPreset(
        key="normal",
        label="NORMAL",
        description="Multitarea y carga media",
        points=((35, 30), (50, 45), (65, 70), (75, 90), (80, 100)),
    ),
    "performance": FanPreset(
        key="performance",
        label="RENDIMIENTO",
        description="Carga sostenida y máximo margen térmico",
        points=((30, 50), (45, 65), (60, 85), (70, 100)),
    ),
}

CONTROL_MODES = ("nbfc", "eco", "normal", "performance", "manual")


def get_preset(key: str | None) -> FanPreset | None:
    return PRESETS.get(key or "")
