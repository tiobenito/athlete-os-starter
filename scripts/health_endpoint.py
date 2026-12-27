#!/usr/bin/env python3
"""Local-only Apple Health export receipt — diagnostic, not readiness.

The old unauthenticated LAN listener allowed anyone on that network to submit
arbitrary health data over cleartext. Direct phone/LAN reception is deliberately
not enabled. For a local test, use an explicit file export or the loopback-only
authenticated endpoint. This does not establish usable recovery or activities.
Do not expose this service publicly or put raw health exports in a repository.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hmac
import http.server
import json
import sys
from pathlib import Path

from common import Cache, Config, ConfigError, eprint
from connector_auth import athlete_today

MAX_BYTES = 10 * 1024 * 1024
SOURCE = "apple_health"


def receipt(payload, config, cache):
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise ValueError("Expected a Health Auto Export data object.")
    metrics, workouts = data.get("metrics", []), data.get("workouts", [])
    if not isinstance(metrics, list) or not isinstance(workouts, list) or not (metrics or workouts):
        raise ValueError("Export contains no metric groups or workouts.")
    # Receipt only: no raw personal health data is copied into the kit.
    result = {
        "provider": "apple_health_receipt_only",
        "sync_status": "receipt_only",
        "observation_date": None,
        "last_received_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "metric_groups_received": len(metrics),
        "workouts_received": len(workouts),
    }
    cache.write(SOURCE, athlete_today(config), result)
    return result


def make_handler(cache, config, token):
    class Handler(http.server.BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def do_POST(self):
            if self.path != "/" or not hmac.compare_digest(self.headers.get("Authorization", ""), f"Bearer {token}"):
                self._respond(401, {"ok": False, "error": "unauthorized"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_BYTES:
                    self._respond(413, {"ok": False, "error": "invalid body size"})
                    return
                data = json.loads(self.rfile.read(length))
                receipt(data, config, cache)
            except (OSError, ValueError, ConfigError):
                self._respond(400, {"ok": False, "error": "invalid export"})
                return
            self._respond(200, {"ok": True, "status": "receipt_only"})

        def _respond(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, _fmt, *_args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Diagnose local Apple Health export receipt, not training metrics.")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--import-file", type=Path, help="Read a manually exported local JSON file; keep only receipt metadata.")
    args = parser.parse_args()
    try:
        config = Config.load()
        if not config.connector_enabled(SOURCE):
            raise ConfigError("Apple Health receipt-only diagnostics are disabled.")
        cache = Cache()
        if args.import_file:
            if args.import_file.stat().st_size > MAX_BYTES:
                raise ValueError("Export exceeds size limit.")
            receipt(json.loads(args.import_file.read_text()), config, cache)
            print("Verified export receipt; no raw health data retained or readiness calculated.")
            return 0
        port = args.port or config.connector(SOURCE).get("endpoint_port", 8765)
        token = config.env_value(SOURCE, "receipt_token_env")
        if not token or len(token) < 32:
            raise ConfigError("Set a private APPLE_HEALTH_RECEIPT_TOKEN of at least 32 characters for loopback tests.")
        print(f"Listening only on http://127.0.0.1:{port}/ for authorized local tests. Phone LAN access disabled.")
        with http.server.HTTPServer(("127.0.0.1", port), make_handler(cache, config, token)) as server:
            server.serve_forever()
    except (ConfigError, OSError, ValueError) as error:
        eprint(f"Apple Health receipt failed ({type(error).__name__}); no usable recovery data was accepted.")
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
