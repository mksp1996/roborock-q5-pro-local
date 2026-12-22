"""Verify the onboarding adapter against real python-roborock data structures."""
import asyncio
import importlib
import sys
import types
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, Mock, patch

from roborock.data.containers import HomeData, HomeDataDevice, HomeDataProduct
from roborock.data.code_mappings import RoborockCategory
from roborock.web_api import RoborockApiClient

# Import the setup adapter independently of the HA runtime.
name = "_local_setup_test"
pkg = types.ModuleType(name)
pkg.__path__ = [str(Path(__file__).parents[1] / "custom_components/roborock_q5_local")]
sys.modules[name] = pkg
cloud = importlib.import_module(name + ".cloud_setup")
KEY = "test-key-1234567"


def home_fixture():
    return HomeData(
        id=1, name="Home",
        products=[
            HomeDataProduct("q5", "Q5", "roborock.vacuum.a72", RoborockCategory.VACUUM),
            HomeDataProduct("other", "Other", "roborock.vacuum.a73", RoborockCategory.VACUUM),
        ],
        devices=[
            HomeDataDevice("d1", "Kitchen", KEY, "q5", pv="1.0"),
            HomeDataDevice("d2", "Other", "abcdefghijklmnop", "other", pv="1.0"),
            HomeDataDevice("d3", "Bad key", "bad", "q5", pv="1.0"),
            HomeDataDevice("d4", "Other protocol", "abcdefghijklmnop", "q5", pv="B01"),
        ],
        received_devices=[
            HomeDataDevice("d5", "Shared", "abcdefghijklmnop", "q5", pv="1.0"),
            HomeDataDevice("d1", "Duplicate", KEY, "q5", pv="1.0"),
        ],
    )


class CloudSetup(unittest.IsolatedAsyncioTestCase):
    def test_device_filter(self):
        items = cloud.extract_devices(home_fixture())
        self.assertEqual(list(items), ["1", "2"])
        self.assertEqual(items["1"].local_key, KEY)
        self.assertEqual(items["2"].name, "Shared")
        self.assertNotIn(KEY, repr(items))
        self.assertNotIn(KEY, items["1"].label)

    def test_empty_account(self):
        self.assertEqual(cloud.extract_devices(HomeData(3, "Empty")), {})

    async def test_v4_request(self):
        with patch.object(RoborockApiClient, "request_code_v4", new_callable=AsyncMock) as send:
            session = Mock()
            client = await cloud.request_login("test@example.invalid", "eu", session)
            self.assertIsInstance(client, RoborockApiClient)
            self.assertIs(client.session, session)
            send.assert_awaited_once()

    async def test_v4_login_v3_device_lookup(self):
        user_data = object()
        client = Mock(spec=RoborockApiClient)
        client.code_login_v4 = AsyncMock(return_value=user_data)
        client.get_home_data_v3 = AsyncMock(return_value=home_fixture())
        result = await cloud.fetch_devices(client, "012345")
        client.code_login_v4.assert_awaited_once_with("012345")
        client.get_home_data_v3.assert_awaited_once_with(user_data)
        self.assertEqual(result["1"].local_key, KEY)
        self.assertNotIn("user_data", vars(result["1"]))

    async def test_login_failure_does_not_fetch_home(self):
        client = Mock(spec=RoborockApiClient)
        client.code_login_v4 = AsyncMock(side_effect=TimeoutError)
        client.get_home_data_v3 = AsyncMock()
        with self.assertRaises(TimeoutError):
            await cloud.fetch_devices(client, "012345")
        client.get_home_data_v3.assert_not_called()

    def test_l01_device_is_supported(self):
        home = home_fixture()
        home.devices[0].pv = "L01"
        self.assertEqual(cloud.extract_devices(home)["1"].local_key, KEY)
