"""Check which request each command sends to the myenergi cloud.

The expected URLs are written out by hand. A typo in a URL sends the wrong
command to a real charger, and no other test would notice.
"""

import json
from unittest.mock import patch

import pytest
import pytest_asyncio

from pymyenergi.client import MyenergiClient
from pymyenergi.libbi import Libbi

pytestmark = pytest.mark.asyncio

EDDI = 10000001
ZAPPI_ECO_PLUS = 10000021  # in Eco+ mode, which start_boost needs
ZAPPI_FAST = 10000321
LIBBI = 10000031


class RecordingConnection:
    """Records every request instead of sending it."""

    username = "10000000"

    def __init__(self, app_email="", app_password=""):
        self.app_email = app_email
        self.app_password = app_password
        self.requests = []

    async def get(self, url, data=None, oauth=False):
        self.requests.append(("GET", url))
        return {"cpm": 5}

    async def put(self, url, data=None, oauth=False):
        self.requests.append(("PUT", url))
        return {}


async def load_devices(connection):
    with open("tests/fixtures/sites/two_of_each.json") as site_file:
        data = json.load(site_file)
    client = MyenergiClient(connection)
    with patch("pymyenergi.client.MyenergiClient.fetch_data", return_value=data):
        await client.refresh()
    return {d.serial_number: d for d in client.get_devices_sync()}


@pytest.fixture(name="connection")
def connection_fixture():
    return RecordingConnection()


@pytest_asyncio.fixture(name="devices")
async def devices_fixture(connection):
    devices = await load_devices(connection)
    devices[LIBBI] = Libbi(connection, LIBBI, {"lmo": "BALANCE"})
    return devices


# (serial, method, arguments, expected requests)
COMMANDS = [
    (ZAPPI_FAST, "stop_charge", (), ["/cgi-zappi-mode-Z10000321-4-0-0-0000"]),
    (ZAPPI_FAST, "stop_boost", (), ["/cgi-zappi-mode-Z10000321-0-2-0-0000"]),
    (
        ZAPPI_FAST,
        "set_charge_mode",
        ("Fast",),
        ["/cgi-zappi-mode-Z10000321-1-0-0-0000"],
    ),
    (ZAPPI_FAST, "set_charge_mode", ("Eco",), ["/cgi-zappi-mode-Z10000321-2-0-0-0000"]),
    (
        ZAPPI_FAST,
        "set_charge_mode",
        ("Eco+",),
        ["/cgi-zappi-mode-Z10000321-3-0-0-0000"],
    ),
    (
        ZAPPI_FAST,
        "set_charge_mode",
        ("Stopped",),
        ["/cgi-zappi-mode-Z10000321-4-0-0-0000"],
    ),
    (ZAPPI_FAST, "set_minimum_green_level", (30,), ["/cgi-set-min-green-Z10000321-30"]),
    (ZAPPI_FAST, "set_phase_setting", ("1",), ["/cgi-zappi-phase-setting-Z10000321-0"]),
    (ZAPPI_FAST, "set_phase_setting", ("3",), ["/cgi-zappi-phase-setting-Z10000321-1"]),
    (
        ZAPPI_FAST,
        "set_phase_setting",
        ("auto",),
        ["/cgi-zappi-phase-setting-Z10000321-2"],
    ),
    (ZAPPI_ECO_PLUS, "start_boost", (10,), ["/cgi-zappi-mode-Z10000021-0-10-10-0000"]),
    (
        ZAPPI_FAST,
        "start_smart_boost",
        (12, "07:30"),
        ["/cgi-zappi-mode-Z10000321-0-11-12-0730"],
    ),
    (ZAPPI_FAST, "set_priority", (2,), ["/cgi-set-priority-Z10000321-2"]),
    (ZAPPI_FAST, "unlock", (), ["/cgi-jlock-10000321-00000010"]),
    (EDDI, "set_operating_mode", ("Stopped",), ["/cgi-eddi-mode-E10000001-0"]),
    (EDDI, "set_operating_mode", ("Normal",), ["/cgi-eddi-mode-E10000001-1"]),
    (EDDI, "manual_boost", ("Heater 1", 30), ["/cgi-eddi-boost-E10000001-10-1-30"]),
    (EDDI, "manual_boost", ("Heater 2", 30), ["/cgi-eddi-boost-E10000001-10-2-30"]),
    (EDDI, "manual_boost", ("Relay 1", 30), ["/cgi-eddi-boost-E10000001-10-11-30"]),
    (EDDI, "manual_boost", ("Relay 2", 30), ["/cgi-eddi-boost-E10000001-10-12-30"]),
    (EDDI, "manual_boost", ("Heater 1", 0), ["/cgi-eddi-boost-E10000001-1-1-0"]),
    (EDDI, "set_priority", (3,), ["/cgi-set-priority-E10000001-3"]),
    (
        EDDI,
        "set_heater_priority",
        ("Heater 2",),
        [
            "/cgi-set-heater-priority-E10000001",
            "/cgi-set-heater-priority-E10000001-2-5",  # 5 = cpm from the first reply
        ],
    ),
    (LIBBI, "set_operating_mode", ("Stopped",), ["/cgi-libbi-mode-L10000031-0"]),
    (LIBBI, "set_operating_mode", ("Normal",), ["/cgi-libbi-mode-L10000031-1"]),
    (LIBBI, "set_operating_mode", ("Export",), ["/cgi-libbi-mode-L10000031-5"]),
    (LIBBI, "set_priority", (1,), ["/cgi-set-priority-L10000031-1"]),
]


@pytest.mark.parametrize(("serial", "method", "args", "urls"), COMMANDS)
async def test_command_requests(devices, connection, serial, method, args, urls):
    """Each command sends exactly these GET requests, in this order."""
    assert await getattr(devices[serial], method)(*args) is True
    assert connection.requests == [("GET", url) for url in urls]


@pytest.mark.parametrize(
    ("serial", "method", "args", "field", "expected"),
    [
        (ZAPPI_FAST, "set_charge_mode", ("Eco",), "charge_mode", "Eco"),
        (ZAPPI_FAST, "set_minimum_green_level", (30,), "minimum_green_level", 30),
        (ZAPPI_FAST, "set_priority", (2,), "priority", 2),
        (EDDI, "set_priority", (3,), "priority", 3),
        (EDDI, "set_heater_priority", ("Heater 2",), "heater_priority", 2),
        (LIBBI, "set_priority", (1,), "priority", 1),
    ],
)
async def test_command_updates_local_value(
    devices, serial, method, args, field, expected
):
    """After a command, the device reports the new value without a refresh."""
    await getattr(devices[serial], method)(*args)
    assert getattr(devices[serial], field) == expected


async def test_libbi_app_commands_without_login(devices, connection):
    """Charge target and charge from grid need the app login. Without it nothing is sent."""
    assert await devices[LIBBI].set_charge_target(8.5) is False
    assert await devices[LIBBI].set_charge_from_grid(True) is False
    assert connection.requests == []


async def test_libbi_app_commands_with_login():
    """With the app login, the two app-only commands send these PUT requests."""
    connection = RecordingConnection("me@example.com", "secret")
    libbi = Libbi(connection, LIBBI, {"lmo": "BALANCE"})
    assert await libbi.set_charge_target(8.5) is True
    assert await libbi.set_charge_from_grid(True) is True
    assert connection.requests == [
        ("PUT", "/api/AccountAccess/10000031/TargetEnergy?targetEnergy=8.5"),
        ("PUT", "/api/AccountAccess/LibbiMode?chargeFromGrid=True&serialNo=10000031"),
    ]
