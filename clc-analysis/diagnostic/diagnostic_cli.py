"""Run a read-only CLC CLI request without printing process details."""

import os
import subprocess

from cli import Connection


def lambda_handler(event: dict, context: object) -> dict[str, object]:
    """Run -I once with the submit Lambda's CLI and connection settings."""
    connection = Connection.from_environment()
    environment = os.environ.copy()
    environment.pop("CLC_PASSWORD", None)
    try:
        result = subprocess.run(
            [*connection.command(), "-I"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=60, check=False,
            env=environment,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("CLC CLI process listing timed out after 60 seconds.") from None
    except OSError as exc:
        raise RuntimeError(
            f"CLC CLI could not start: {type(exc).__name__} (errno {exc.errno})."
        ) from None
    if result.returncode:
        raise RuntimeError(
            f"CLC CLI process listing failed with exit status {result.returncode}. "
            "Check restricted CLC server logs."
        )
    return {"cli_command": "process_listing", "exit_code": result.returncode}
