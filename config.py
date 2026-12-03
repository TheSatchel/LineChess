import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
HOST = os.getenv("LINECHESS_HOST", "127.0.0.1")
PORT = int(os.getenv("LINECHESS_PORT", "18765"))
RECONNECT_TIMEOUT = 300
