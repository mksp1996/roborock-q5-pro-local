"""Test actual HA flow objects with cloud and LAN transports mocked."""
import unittest
from unittest.mock import AsyncMock, Mock, patch

from custom_components.roborock_q5_local import config_flow as cf
from custom_components.roborock_q5_local.cloud_setup import LocalDevice
from custom_components.roborock_q5_local.protocol import ConnectionFailed
from roborock.exceptions import RoborockException

KEY = "test-key-1234567"


class SetupFlow(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.flow = cf.RoborockQ5LocalConfigFlow()
        self.flow.hass = Mock()
        self.flow.async_set_unique_id = AsyncMock()
        self.flow._abort_if_unique_id_configured = Mock()
        self.flow.async_create_entry = Mock(side_effect=lambda **kw: kw)
        # Keep actual selector/schema construction while avoiding HA's flow manager.
        self.flow.async_show_form = Mock(side_effect=lambda **kw: kw)
        self.flow.async_show_menu = Mock(side_effect=lambda **kw: kw)
        self.flow.async_abort = Mock(side_effect=lambda **kw: kw)

    async def test_menu(self):
        result = await self.flow.async_step_user()
        self.assertEqual(result["menu_options"], ["cloud", "manual"])

    async def test_cloud_end_to_end_and_no_cloud_credentials_saved(self):
        with patch.object(cf, "async_get_clientsession", return_value=Mock()), \
             patch("custom_components.roborock_q5_local.cloud_setup.request_login", new_callable=AsyncMock) as request, \
             patch("custom_components.roborock_q5_local.cloud_setup.fetch_devices", new_callable=AsyncMock) as fetch, \
             patch.object(cf.LocalClient, "status", new_callable=AsyncMock) as status:
            request.return_value = object()
            fetch.return_value = {"1": LocalDevice("Q5", KEY, "Q5")}
            result = await self.flow.async_step_cloud({"email": "test@example.invalid", "region": "auto"})
            self.assertEqual(result["step_id"], "code")
            result = await self.flow.async_step_code({"code": "012345"})
            self.assertEqual(result["step_id"], "device")
            self.assertIsNone(self.flow._cloud_client)
            result = await self.flow.async_step_device({"device": "1"})
            self.assertEqual(result["step_id"], "lan")
            self.assertEqual(self.flow._devices, {})
            result = await self.flow.async_step_lan({"host": "192.168.1.50", "name": "Q5 Local"})
            self.assertEqual(result["data"], {"host": "192.168.1.50", "name": "Q5 Local", "local_key": KEY})
            self.assertIsNone(self.flow._selected)
            status.assert_awaited_once()
            request.assert_awaited_once()
            fetch.assert_awaited_once()

    async def test_manual_without_cloud(self):
        with patch.object(cf.LocalClient, "status", new_callable=AsyncMock):
            result = await self.flow.async_step_manual({"host": "192.168.1.50", "name": "Q5", "local_key": KEY})
            self.assertEqual(result["data"]["local_key"], KEY)
            self.assertIsNone(self.flow._cloud_client)

    async def test_invalid_ip_no_lan_request(self):
        with patch.object(cf.LocalClient, "status", new_callable=AsyncMock) as status:
            result = await self.flow.async_step_manual({"host": "8.8.8.8", "name": "Q5", "local_key": KEY})
            self.assertEqual(result["errors"]["host"], "invalid_ip")
            status.assert_not_called()

    async def test_invalid_code(self):
        self.flow._cloud_client = object()
        result = await self.flow.async_step_code({"code": "not-a-code"})
        self.assertEqual(result["errors"]["code"], "invalid_code_format")

    async def test_wrong_code(self):
        self.flow._cloud_client = object()
        with patch("custom_components.roborock_q5_local.cloud_setup.fetch_devices", new_callable=AsyncMock,
                   side_effect=RoborockException("secret error message")):
            result = await self.flow.async_step_code({"code": "123456"})
            self.assertEqual(result["errors"], {"base": "login_failed"})
            self.flow.async_create_entry.assert_not_called()

    async def test_lan_retry_without_cloud(self):
        self.flow._selected = LocalDevice("Q5", KEY, "Q5")
        with patch.object(cf.LocalClient, "status", new_callable=AsyncMock, side_effect=ConnectionFailed):
            result = await self.flow.async_step_lan({"host": "192.168.1.50", "name": "Q5"})
        self.assertEqual(result["errors"]["base"], "cannot_connect")
        self.assertIsNotNone(self.flow._selected)
        self.assertIsNone(self.flow._cloud_client)

    async def test_no_matching_device(self):
        self.flow._cloud_client = object()
        with patch("custom_components.roborock_q5_local.cloud_setup.fetch_devices", new_callable=AsyncMock, return_value={}):
            result = await self.flow.async_step_code({"code": "123456"})
        self.assertEqual(result["reason"], "no_supported_devices")
        self.assertIsNone(self.flow._cloud_client)

    async def test_code_request_failure(self):
        with patch.object(cf, "async_get_clientsession", return_value=Mock()), \
             patch("custom_components.roborock_q5_local.cloud_setup.request_login", new_callable=AsyncMock,
                   side_effect=RoborockException("private server response")):
            result = await self.flow.async_step_cloud({"email": "test@example.invalid", "region": "auto"})
        self.assertEqual(result["errors"], {"base": "code_request_failed"})
        self.assertIsNone(self.flow._cloud_client)

    async def test_restart_entry_uses_only_local_client(self):
        from custom_components import roborock_q5_local as integration
        entry = Mock()
        entry.data = {"host": "192.168.1.50", "name": "Q5", "local_key": KEY}
        hass = Mock()
        hass.config_entries.async_forward_entry_setups = AsyncMock()
        with patch.object(integration, "LocalClient") as local, \
             patch.object(integration, "RoborockCoordinator") as coordinator, \
             patch("custom_components.roborock_q5_local.cloud_setup.request_login", new_callable=AsyncMock) as request, \
             patch("custom_components.roborock_q5_local.cloud_setup.fetch_devices", new_callable=AsyncMock) as fetch:
            coordinator.return_value.async_config_entry_first_refresh = AsyncMock()
            self.assertTrue(await integration.async_setup_entry(hass, entry))
            local.assert_called_once_with("192.168.1.50", KEY)
            coordinator.return_value.async_config_entry_first_refresh.assert_awaited_once()
            request.assert_not_called()
            fetch.assert_not_called()
