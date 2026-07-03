"""Double-click entry point for GAiL — used by the PyInstaller exe build.

Launches the local war-room server and opens your browser. When frozen into
an exe, gail.json and gail_data/ are kept next to the exe so the whole thing
is a portable folder you can zip and hand to the next leader.
"""

import multiprocessing
import os
import sys


def main():
    if getattr(sys, "frozen", False):  # running as a PyInstaller bundle
        os.chdir(os.path.dirname(sys.executable))
    from gail.web import serve
    serve()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
