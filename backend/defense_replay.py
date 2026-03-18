import os
import sys

BACKEND_DIR = os.path.dirname(__file__)
if BACKEND_DIR and BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from defense_replay_oop.cli import main

if __name__ == "__main__":
    main()
