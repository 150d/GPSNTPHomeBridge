"""Update entity for the bridge running on the Pi."""

from __future__ import annotations

from homeassistant.components.update import UpdateEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.loader import async_get_integration

from .const import CONF_HOST, DOMAIN

RELEASE_URL = "https://github.com/ToledoEM/GPSNTPHomeBridge/releases/tag/v{}"
# Home Assistant cuts the summary off at 255 characters
RELEASE_SUMMARY = (
    "Run this on the machine with the bridge: "
    "`sudo /opt/ntphomebridge/gpsntphomebridge.sh --update`. "
    "Bridges older than 0.4.0 need the installer downloaded once, see the README."
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the update entity."""
    coordinator = hass.data[DOMAIN][entry.entry_id]["ntp"]
    integration = await async_get_integration(hass, DOMAIN)
    async_add_entities(
        [BridgeUpdate(coordinator, entry, entry.data[CONF_HOST], str(integration.version))]
    )


class BridgeUpdate(CoordinatorEntity, UpdateEntity):
    """Compare the bridge's version with the integration's.

    Both are released together under one version number, so no online lookup is
    needed. There is no install action: Home Assistant has no access to the Pi.
    """

    _attr_has_entity_name = True
    _attr_name = "Bridge"
    _attr_title = "GPS & NTP Home Bridge"
    _attr_release_summary = RELEASE_SUMMARY

    def __init__(self, coordinator, entry, host, version):
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_bridge"
        self._attr_latest_version = version
        self._attr_release_url = RELEASE_URL.format(version)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"GPS & NTP Bridge ({host})",
            manufacturer="GPSNTPHomeBridge",
            configuration_url=f"http://{host}",
        )

    @property
    def installed_version(self) -> str | None:
        """Bridges before 0.4.0 do not report a version."""
        return self.coordinator.data["system"].get("bridge_version")
