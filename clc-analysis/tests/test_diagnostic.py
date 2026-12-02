import importlib.util
import os
from pathlib import Path
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "diagnostic"))
import cli
import diagnostic_cli

path = Path(__file__).resolve().parents[1] / "diagnostic" / "handler.py"
spec = importlib.util.spec_from_file_location("tcp_diagnostic", path)
diagnostic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diagnostic)


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ, {"CLC_HOST": "10.0.0.108", "CLC_PORT": "7777"})
        environment.start()
        self.addCleanup(environment.stop)

    def test_connects_once_to_configured_server_without_using_event_address(self):
        with patch.object(diagnostic.socket, "create_connection") as connect:
            response = diagnostic.lambda_handler({"host": "other-host"}, None)
        connect.assert_called_once_with(("10.0.0.108", 7777), timeout=5)
        self.assertEqual(response, {"tcp_connection": "successful"})

    def test_connection_errors_are_explicit_and_do_not_leak_server_details(self):
        for error in (socket.timeout("private host"), ConnectionRefusedError("private host")):
            with self.subTest(error=type(error).__name__):
                with patch.object(diagnostic.socket, "create_connection", side_effect=error):
                    with self.assertRaises(ConnectionError) as raised:
                        diagnostic.lambda_handler({}, None)
                self.assertIn(type(error).__name__, str(raised.exception))
                self.assertNotIn("private host", str(raised.exception))

    def test_connects_to_live_local_listener(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            port = str(listener.getsockname()[1])
            with patch.dict(os.environ, {"CLC_HOST": "127.0.0.1", "CLC_PORT": port}):
                response = diagnostic.lambda_handler({}, None)
            connection, _ = listener.accept()
            connection.close()
        self.assertEqual(response, {"tcp_connection": "successful"})


class CliDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.connection = cli.Connection("server", "7777", "user", "fake-secret", "/opt/clc/clcserver")

    def test_runs_one_read_only_listing_using_same_connection_arguments(self):
        result = subprocess.CompletedProcess([], 0, "private process details", "")
        with (
            patch.object(diagnostic_cli.Connection, "from_environment", return_value=self.connection),
            patch.dict(os.environ, {"CLC_PASSWORD": "fake-secret"}),
            patch.object(diagnostic_cli.subprocess, "run", return_value=result) as run,
        ):
            response = diagnostic_cli.lambda_handler({"job_id": "cancel-all"}, None)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], self.connection.command() + ["-I"])
        self.assertEqual(run.call_args.kwargs["timeout"], 60)
        self.assertNotIn("CLC_PASSWORD", run.call_args.kwargs["env"])
        self.assertEqual(response, {"cli_command": "process_listing", "exit_code": 0})

    def test_nonzero_exit_is_reported_without_stdout_or_stderr(self):
        result = subprocess.CompletedProcess([], 42, "private process details", "fake-secret")
        with (
            patch.object(diagnostic_cli.Connection, "from_environment", return_value=self.connection),
            patch.object(diagnostic_cli.subprocess, "run", return_value=result),
        ):
            with self.assertRaises(RuntimeError) as raised:
                diagnostic_cli.lambda_handler({}, None)
        self.assertIn("exit status 42", str(raised.exception))
        self.assertNotIn("private", str(raised.exception))
        self.assertNotIn("fake-secret", str(raised.exception))

    def test_timeout_and_start_errors_are_sanitized_and_not_retried(self):
        errors = (
            subprocess.TimeoutExpired(["clcserver", "-W", "fake-secret"], 60),
            FileNotFoundError(2, "fake-secret"),
        )
        for error in errors:
            with self.subTest(error=type(error).__name__):
                with (
                    patch.object(diagnostic_cli.Connection, "from_environment", return_value=self.connection),
                    patch.object(diagnostic_cli.subprocess, "run", side_effect=error) as run,
                ):
                    with self.assertRaises(RuntimeError) as raised:
                        diagnostic_cli.lambda_handler({}, None)
                self.assertNotIn("fake-secret", str(raised.exception))
                run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
