"""Check TCP connectivity without submitting or modifying CLC jobs."""

import os
import socket


def lambda_handler(event: dict, context: object) -> dict[str, str]:
    """Connect to the configured CLC server once and report TCP reachability."""
    host = os.environ["CLC_HOST"]
    port = int(os.environ["CLC_PORT"])
    try:
        with socket.create_connection((host, port), timeout=5):
            return {"tcp_connection": "successful"}
    except OSError as exc:
        raise ConnectionError(
            f"TCP connection to the configured CLC server failed: {type(exc).__name__}."
        ) from None
