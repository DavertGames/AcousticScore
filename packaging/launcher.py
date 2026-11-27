# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
"""Entry script frozen by PyInstaller (the installed command is ``acoustiscore-gui``)."""

import multiprocessing

from acoustiscore.gui.desktop import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
