from __future__ import annotations

from typing import TYPE_CHECKING

import voluptuous as vol
from homeassistant.core import SupportsResponse

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import _365GPSAPI
from .const import DOMAIN, PLATFORMS
from .coordinator import _365GPSDataUpdateCoordinator

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    hass.data.setdefault(DOMAIN, {})

    async def async_get_route_history(call):
        day = call.data["date"]
        source = call.data.get("source", "all")

        coordinators = hass.data[DOMAIN].values()

        for coordinator in coordinators:
            points = coordinator.get_route_history(day, source)

            return {
                "date": day,
                "source": source,
                "count": len(points),
                "points": points,
            }

        return {
            "date": day,
            "source": source,
            "count": 0,
            "points": [],
        }

    hass.services.async_register(
        DOMAIN,
        "get_route_history",
        async_get_route_history,
        schema=vol.Schema(
            {
                vol.Required("date"): str,
                vol.Optional("source", default="all"): vol.In(
                    ["all", "GPS", "LBS"]
                ),
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    username = entry.data[CONF_USERNAME]
    password = entry.data[CONF_PASSWORD]

    api = _365GPSAPI(
        username=username,
        password=password,
        session=async_create_clientsession(
            hass,
            verify_ssl=False,
        ),
    )
    coordinator = _365GPSDataUpdateCoordinator(api=api, hass=hass)
    await coordinator.async_load_route_history()
    await coordinator.async_config_entry_first_refresh()
    await coordinator._async_update_route_history()
    
    coordinator.async_start_route_updates()
    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator = hass.data[DOMAIN].get(entry.entry_id)
        if coordinator:
            coordinator.async_stop_route_updates()
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
