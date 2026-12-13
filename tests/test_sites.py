"""Check what the library reports for recorded myenergi sites.

The expected values are written by hand from the raw fields in
tests/fixtures/sites/*.json (see the field notes in each docstring), not copied
from the library's own output.
"""

import json
from unittest.mock import patch

import pytest
import pytest_asyncio

from pymyenergi.client import MyenergiClient

pytestmark = pytest.mark.asyncio


class FakeConnection:
    """The client only reads the hub serial from the connection."""

    username = "10000000"


async def load_site(name):
    """Refresh a client from a recorded site without calling the API."""
    with open(f"tests/fixtures/sites/{name}.json") as site_file:
        data = json.load(site_file)
    client = MyenergiClient(FakeConnection())
    with patch("pymyenergi.client.MyenergiClient.fetch_data", return_value=data):
        await client.refresh()
    return client


@pytest_asyncio.fixture(name="two_of_each")
async def two_of_each_fixture():
    return await load_site("two_of_each")


def device(client, serial):
    return next(d for d in client.get_devices_sync() if d.serial_number == serial)


# (serial, property, expected). Raw field in the comment.
EDDI_VALUES = [
    (10000001, "name", "Test Eddi 1"),  # keys.E
    (10000001, "status", "Paused"),  # sta 1
    (10000001, "supply_voltage", 231.8),  # vol 2318 / 10
    (10000001, "supply_frequency", 50.09),  # frq
    (10000001, "priority", 3),  # pri
    (10000001, "heater_priority", 1),  # hpri
    (10000001, "active_heater", 1),  # hno
    (10000001, "temp_name_1", "Tank 2"),  # ht1
    (10000001, "temp_name_2", "Underfloor"),  # ht2
    (10000001, "firmware_version", "3200S5.402"),  # fwv
    (10000002, "name", "Test Eddi 2"),
    (10000002, "status", "Boosting"),  # sta 4
    (10000002, "supply_voltage", 227.7),  # vol 2277 / 10
    (10000002, "supply_frequency", 50.11),
    (10000002, "priority", 2),
    (10000002, "heater_priority", 2),
    (10000002, "active_heater", 2),
    (10000002, "temp_1", 48),  # tp1
    (10000002, "temp_2", 61),  # tp2
    (10000002, "temp_name_2", "Tank 1"),
    (10000002, "firmware_version", "3202S5.408"),
]

ZAPPI_VALUES = [
    (10000021, "name", "Test Zappi 1"),
    (10000021, "charge_mode", "Eco+"),  # zmo 3
    (10000021, "plug_status", "EV Disconnected"),  # pst A
    (10000021, "charge_added", 0),  # che
    (10000021, "pwm", 10.0),  # pwm 1000 / 100
    (10000021, "supply_voltage", 235.5),  # vol 2355 / 10
    (10000021, "supply_frequency", 49.92),
    (10000021, "priority", 1),
    (10000021, "num_phases", "3"),  # phaseSetting THREE_PHASE
    (10000021, "minimum_green_level", 100),  # mgl
    (10000021, "smart_boost_start_hour", 17),  # sbh
    (10000021, "smart_boost_start_minute", 0),  # sbm
    (10000021, "smart_boost_amount", 5),  # sbk
    (10000021, "firmware_version", "3560S5.402"),
    (10000321, "name", "Test Zappi 2"),
    (10000321, "charge_mode", "Fast"),  # zmo 1
    (10000321, "plug_status", "EV Disconnected"),
    (10000321, "charge_added", 39.8),  # che
    (10000321, "pwm", 40.14),  # pwm 4014 / 100
    (10000321, "supply_voltage", 229.4),
    (10000321, "supply_frequency", 50.01),
    (10000321, "priority", 2),
    (10000321, "num_phases", "1"),  # phaseSetting SINGLE_PHASE
    (10000321, "smart_boost_start_hour", 23),
    (10000321, "firmware_version", "3560S5.418"),
]

HARVI_VALUES = [
    (10000011, "name", "Test Harvi 1"),
    (10000011, "firmware_version", "3170S0.000"),
    (10000111, "name", "Test Harvi 2"),
    (10000111, "firmware_version", "3170S0.000"),
]


@pytest.mark.parametrize(("serial", "prop", "expected"), EDDI_VALUES)
async def test_eddi_values(two_of_each, serial, prop, expected):
    """Each Eddi property reports what the recorded cloud data says."""
    assert getattr(device(two_of_each, serial), prop) == expected


@pytest.mark.parametrize(("serial", "prop", "expected"), ZAPPI_VALUES)
async def test_zappi_values(two_of_each, serial, prop, expected):
    """Each Zappi property reports what the recorded cloud data says."""
    assert getattr(device(two_of_each, serial), prop) == expected


@pytest.mark.parametrize(("serial", "prop", "expected"), HARVI_VALUES)
async def test_harvi_values(two_of_each, serial, prop, expected):
    """Each Harvi property reports what the recorded cloud data says."""
    assert getattr(device(two_of_each, serial), prop) == expected


@pytest.mark.parametrize(
    ("serial", "ct", "name", "power"),
    [
        (10000011, "ct1", "Generation & Battery", -1857),  # ectt1, ectp1
        (10000011, "ct2", "Generation & Battery", 2093),
        (10000011, "ct3", "Generation & Battery", 1451),
        (10000111, "ct1", "Generation", None),  # power left out, see README
        (10000111, "ct2", "Generation & Battery", 353),
        (10000021, "ct4", "Grid", 5191),
        (10000021, "ct5", "Grid", 5745),
        (10000021, "ct6", "Grid", 5764),
        (10000002, "ct1", "Internal Load", 2698),
    ],
)
async def test_current_transformers(two_of_each, serial, ct, name, power):
    """Each clamp reports its configured name and its measured power."""
    clamp = getattr(device(two_of_each, serial), ct)
    assert clamp.name == name
    if power is not None:
        assert clamp.power == power


async def test_unassigned_clamps(two_of_each):
    """Clamps set to None are not counted: Harvi 2 ct3, Zappi 2 ct4 to ct6."""
    assert not device(two_of_each, 10000111).ct3.is_assigned
    for ct in ("ct4", "ct5", "ct6"):
        assert not getattr(device(two_of_each, 10000321), ct).is_assigned


async def test_site_totals(two_of_each):
    """Site totals add up the clamps of all devices.

    Grid: 5191 + 5745 + 5764 (Zappi 1 ct4-6). Charging: Eddi 2 ectp1 2698.
    Generation & Battery: -1857 + 2093 + 1451 (Harvi 1) + 353 (Harvi 2).
    Voltage and frequency come from the last Zappi or Eddi (Zappi 2).
    """
    assert two_of_each.power_grid == 16700
    assert two_of_each.power_charging == 2698
    assert two_of_each.voltage_grid == 229.4
    assert two_of_each.frequency_grid == 50.01
    assert two_of_each.get_power_totals()["Generation & Battery"] == 2040
