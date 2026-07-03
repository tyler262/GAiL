"""Double-click entry point for GAiL Scout — used by the PyInstaller exe build."""

import multiprocessing

from gail_scout.app import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
