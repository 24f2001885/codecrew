"""File scanning service using ClamAV or a fake testing backend."""

import logging
import socket
import struct
from pathlib import Path

from flask import current_app

logger = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024
DEFAULT_CLAMAV_PORT = 3310
DEFAULT_TIMEOUT = 10


def _fake_scan():
    """
    Return a configurable fake scan result.

    Testing defaults to clean. Tests can set CLAMAV_FAKE_RESULT
    to 'infected' to simulate a detected threat.
    """
    result = str(
        current_app.config.get("CLAMAV_FAKE_RESULT", "clean")
    ).lower()

    if result not in {"clean", "infected"}:
        raise ValueError("Invalid fake scanner result.")

    return result


def _clamav_scan(file_path):
    """Scan a file using the ClamAV INSTREAM protocol."""

    host = current_app.config.get("CLAMAV_HOST")
    port = int(current_app.config.get("CLAMAV_PORT", DEFAULT_CLAMAV_PORT))
    timeout = float(current_app.config.get("CLAMAV_TIMEOUT", DEFAULT_TIMEOUT))

    if not host:
        raise RuntimeError("CLAMAV_HOST is not configured.")

    with socket.create_connection((host, port), timeout=timeout) as connection:
        connection.sendall(b"nINSTREAM\n")

        with file_path.open("rb") as uploaded_file:
            while True:
                chunk = uploaded_file.read(CHUNK_SIZE)

                if not chunk:
                    break

                connection.sendall(struct.pack("!I", len(chunk)))
                connection.sendall(chunk)

        # Zero-length chunk signals the end of the file.
        connection.sendall(struct.pack("!I", 0))

        response = bytearray()

        while b"\n" not in response:
            data = connection.recv(4096)

            if not data:
                break

            response.extend(data)

    result = response.decode("utf-8", errors="replace").strip()

    if result.endswith(" OK"):
        return "clean"

    if " FOUND" in result:
        return "infected"

    raise RuntimeError(
        "ClamAV returned an empty, invalid or error response."
    )


def scan(path):
    """
    Scan a file and return 'clean' or 'infected'.

    Testing mode uses a fake backend and never makes network calls.
    Other environments use the configured ClamAV server.

    Raises an exception if scanning cannot be completed. An
    unavailable scanner must never be treated as a clean result.
    """
    backend = "fake" if current_app.testing else "clamav"

    try:
        file_path = Path(path)

        if not file_path.exists() or not file_path.is_file():
            raise FileNotFoundError("The file to scan does not exist.")

        if backend == "fake":
            return _fake_scan()

        return _clamav_scan(file_path)

    except Exception as exc:
        logger.error(
            "File scanning failed (backend=%s, error_type=%s).",
            backend,
            type(exc).__name__,
        )
        raise
