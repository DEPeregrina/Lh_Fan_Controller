"""CLI segura para diagnosticar, validar y derivar perfiles NBFC."""
from __future__ import annotations

import argparse
import json
import sys

from .profile_tools import (
    ProfileValidationError,
    build_calibrated_profile,
    diagnostic_report,
    load_profile,
    save_profile,
    validate_profile,
)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Diagnóstico y creación conservadora de perfiles NBFC-Linux"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("diagnose", help="muestra DMI y estado NBFC sin escribir en el EC")

    validate = commands.add_parser("validate", help="valida un perfil JSON sin aplicarlo")
    validate.add_argument("profile")

    clone = commands.add_parser(
        "clone", help="deriva un perfil desde otro cuya lectura ya fue validada"
    )
    clone.add_argument("base")
    clone.add_argument("output")
    clone.add_argument("--model", required=True)
    clone.add_argument("--author", default="Local calibrated profile")
    clone.add_argument("--critical", type=int, default=90)
    clone.add_argument("--critical-offset", type=int, default=10)
    clone.add_argument(
        "--max-speed",
        type=int,
        action="append",
        help="valor máximo de escritura; repetir una vez por ventilador",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if args.command == "diagnose":
            print(json.dumps(diagnostic_report(), indent=2, ensure_ascii=False))
            return 0
        profile = load_profile(args.profile if args.command == "validate" else args.base)
        if args.command == "validate":
            errors = validate_profile(profile)
            if errors:
                print("\n".join(f"ERROR: {error}" for error in errors), file=sys.stderr)
                return 1
            print("Perfil válido. No se ha escrito en el EC.")
            return 0
        generated = build_calibrated_profile(
            profile,
            notebook_model=args.model,
            author=args.author,
            critical_temperature=args.critical,
            critical_offset=args.critical_offset,
            max_speed_values=args.max_speed,
        )
        destination = save_profile(generated, args.output)
        print(f"Perfil generado en {destination}")
        print("Valídalo primero con NBFC en modo de solo lectura antes de habilitar escritura.")
        return 0
    except ProfileValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
