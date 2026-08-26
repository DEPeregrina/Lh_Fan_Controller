#!/usr/bin/env python3
"""Lanzador: permite ejecutar `python run.py` sin usar `python -m`."""
import sys

from fan_widget.main import main

if __name__ == "__main__":
    sys.exit(main())
