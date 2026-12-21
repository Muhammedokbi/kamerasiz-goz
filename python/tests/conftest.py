import os
import sys

KLASOR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if KLASOR not in sys.path:
    sys.path.insert(0, KLASOR)
