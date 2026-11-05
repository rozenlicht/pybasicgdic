"""PyInstaller entry point for the PyBasicGDIC desktop application."""

import multiprocessing
import sys

from basicgdic.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
