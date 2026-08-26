import json
import socket
import subprocess
import unittest
from pathlib import Path
from unittest.mock import call, patch

from fan_widget.nbfc_client import (
    NbfcClient,
    NbfcCommandError,
    NbfcNotFoundError,
    NbfcTimeoutError,
)

NO_SOCKET = Path("/tmp/lh-fan-controller-test-no-socket")
SAMPLE_STATUS = """Read-only                : false
Selected Config Name     : Test Profile

Fan Display Name         : CPU Fan
Temperature              : 62.50
Auto Control Enabled     : true
Critical Mode Enabled    : false
Current Fan Speed        : 47.80
Target Fan Speed         : 50.00
Fan Speed Steps          : 100

Fan Display Name         : GPU Fan
Temperature              : 68,25
Auto Control Enabled     : false
Critical Mode Enabled    : true
Current Fan Speed        : 71.20
Target Fan Speed         : 70.00
Fan Speed Steps          : 100
"""


class FakeSocket:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.sent = b""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def settimeout(self, timeout):
        self.timeout = timeout

    def connect(self, path):
        self.path = path

    def sendall(self, payload):
        self.sent = payload

    def recv(self, size):
        return self.chunks.pop(0) if self.chunks else b""


class NbfcClientTests(unittest.TestCase):
    def test_parse_multifan_status_and_critical_mode(self):
        status = NbfcClient._parse_status(SAMPLE_STATUS)
        self.assertEqual(len(status.fans), 2)
        self.assertEqual(status.fans[0].name, "CPU Fan")
        self.assertEqual(status.fans[0].current_speed_percent, 48)
        self.assertEqual(status.fans[1].temperature_c, 68.25)
        self.assertTrue(status.fans[1].critical_mode_enabled)
        self.assertFalse(status.read_only)
        self.assertEqual(status.selected_config, "Test Profile")

    def test_get_status_rejects_unexpected_output(self):
        client = NbfcClient("/usr/bin/nbfc", socket_path=NO_SOCKET)
        with patch.object(client, "_run", return_value="salida desconocida"):
            with self.assertRaises(NbfcCommandError):
                client.get_status()

    def test_cli_set_speed_is_clamped_and_targets_fan_without_sudo(self):
        client = NbfcClient("/usr/bin/nbfc", socket_path=NO_SOCKET)
        with patch.object(client, "_run") as run:
            client.set_speed(180, fan_index=1)
        run.assert_called_once_with(["/usr/bin/nbfc", "set", "-s", "100", "-f", "1"])

    def test_batch_speeds_are_applied_in_fan_order(self):
        client = NbfcClient("/usr/bin/nbfc", socket_path=NO_SOCKET)
        with patch.object(client, "set_speed") as set_speed:
            client.set_speeds({2: 80, 0: 40, 1: 60})
        self.assertEqual(
            set_speed.call_args_list,
            [call(40, 0), call(60, 1), call(80, 2)],
        )

    def test_socket_status_handles_chunked_json(self):
        response = {
            "ReadOnly": False,
            "SelectedConfigId": "Profile",
            "Fans": [
                {
                    "Name": "CPU Fan",
                    "Temperature": 55.5,
                    "AutoMode": True,
                    "Critical": False,
                    "CurrentSpeed": 42.6,
                    "TargetSpeed": 43,
                    "RequestedSpeed": 43,
                    "SpeedSteps": 100,
                }
            ],
        }
        payload = json.dumps(response).encode() + b"\nEND"
        fake = FakeSocket([payload[:20], payload[20:]])
        client = NbfcClient(socket_path="/tmp/fake-nbfc.sock")
        with patch.object(Path, "exists", return_value=True), patch(
            "fan_widget.nbfc_client.socket.socket", return_value=fake
        ):
            status = client.get_status()
        self.assertEqual(status.fans[0].current_speed_percent, 43)
        self.assertEqual(status.selected_config, "Profile")
        self.assertIn(b'"Command":"status"', fake.sent)

    def test_socket_set_speed_uses_fan_index(self):
        fake = FakeSocket([b"{}\nEND"])
        client = NbfcClient(socket_path="/tmp/fake-nbfc.sock")
        with patch.object(Path, "exists", return_value=True), patch(
            "fan_widget.nbfc_client.socket.socket", return_value=fake
        ):
            client.set_speed(35, fan_index=2)
        command = json.loads(fake.sent.split(b"\nEND", 1)[0])
        self.assertEqual(command, {"Command": "set-fan-speed", "Speed": 35, "Fan": 2})

    def test_socket_set_auto_uses_fan_index(self):
        fake = FakeSocket([b"{}\nEND"])
        client = NbfcClient(socket_path="/tmp/fake-nbfc.sock")
        with patch.object(Path, "exists", return_value=True), patch(
            "fan_widget.nbfc_client.socket.socket", return_value=fake
        ):
            client.set_auto(fan_index=1)
        command = json.loads(fake.sent.split(b"\nEND", 1)[0])
        self.assertEqual(command["Speed"], "auto")
        self.assertEqual(command["Fan"], 1)

    def test_timeout_is_domain_error(self):
        client = NbfcClient("/usr/bin/nbfc", socket_path=NO_SOCKET)
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("nbfc", 3)):
            with self.assertRaises(NbfcTimeoutError):
                client.get_status()

    def test_missing_binary_is_domain_error(self):
        client = NbfcClient("/does/not/exist", socket_path=NO_SOCKET)
        with patch("subprocess.run", side_effect=FileNotFoundError("missing")):
            with self.assertRaises(NbfcNotFoundError):
                client.get_status()

    def test_os_error_is_domain_error(self):
        client = NbfcClient("/usr/bin/nbfc", socket_path=NO_SOCKET)
        with patch("subprocess.run", side_effect=PermissionError("denied")):
            with self.assertRaises(NbfcCommandError):
                client.get_status()


if __name__ == "__main__":
    unittest.main()
