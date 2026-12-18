"""In-memory DynamoDB emulator for development without Docker (uses moto).

python scripts/local_dynamodb.py        then set DYNAMODB_ENDPOINT_URL=http://127.0.0.1:8000
Data is lost when it stops.
"""

import sys
import time

try:
    from moto.server import ThreadedMotoServer
except ImportError:
    sys.exit("Run: python -m pip install -r requirements-dev.txt")

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = ThreadedMotoServer(ip_address="127.0.0.1", port=port, verbose=False)
    server.start()
    print(f"Local DynamoDB emulator on http://127.0.0.1:{port} (Ctrl+C to stop)", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        server.stop()
