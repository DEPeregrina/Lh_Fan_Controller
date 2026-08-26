"""Punto de entrada de la aplicación."""
from __future__ import annotations

import argparse
import sys

from PyQt6.QtWidgets import QApplication

from .config import AppConfig
from .logging_config import setup_logging
from .nbfc_client import NbfcClient
from .widgets.main_window import FanWidget
from .widgets.profile_setup import ProfileSetupDialog
from .widgets.splash_screen import StartupSplash


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Widget de control de ventilador (nbfc)")
    parser.add_argument("--debug", action="store_true", help="activa logging detallado")
    parser.add_argument("--poll-interval", type=int, default=None, help="intervalo de sondeo en ms")
    parser.add_argument(
        "--no-tray-minimize", action="store_true",
        help="al cerrar la ventana, salir en vez de minimizar a la bandeja",
    )
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv[1:])
    logger = setup_logging(debug=args.debug)

    config = AppConfig.load()
    if config.startup_profile != "last":
        config.control_mode = config.startup_profile
    if args.poll_interval is not None:
        config.poll_interval_ms = args.poll_interval
    if args.no_tray_minimize:
        config.minimize_to_tray = False
    config.validate()

    app = QApplication(sys.argv)
    # La splash puede ser temporalmente la única ventana durante un bucle de
    # eventos; cerrarla no debe finalizar la aplicación antes de crear el panel.
    app.setQuitOnLastWindowClosed(False)
    splash = StartupSplash() if config.show_splash else None
    if splash is not None:
        splash.show()
        splash.set_status("DETECTANDO NBFC-LINUX", 35)

    client = NbfcClient(nbfc_path=config.nbfc_path_override)
    if not client.is_available:
        logger.warning("nbfc no encontrado en el PATH")

    if not config.first_run_completed:
        if splash is not None:
            splash.set_status("PREPARANDO CONFIGURACIÓN INICIAL", 70)
            splash.finish(1100)
            splash = None
        ProfileSetupDialog(config, client).exec()

    if splash is not None:
        splash.set_status("CARGANDO CONTROL TÉRMICO", 72)
    window = FanWidget(config, client)
    keep_in_tray = config.minimize_to_tray and window.tray_available
    app.setQuitOnLastWindowClosed(not keep_in_tray)
    app.aboutToQuit.connect(window.shutdown)
    if splash is not None:
        splash.set_status("SISTEMA LISTO", 100)
        splash.finish(1400)
    if not config.start_minimized or not window.tray_available:
        window.show()

    exit_code = app.exec()
    logger.info("Aplicación cerrada correctamente")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
