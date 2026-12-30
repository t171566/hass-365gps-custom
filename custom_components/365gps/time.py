from __future__ import annotations

from datetime import time
from typing import TYPE_CHECKING

from homeassistant.components.time import TimeEntity

from .const import DOMAIN
from .coordinator import LOGGER, _365GPSEntity

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import _365GPSDataUpdateCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: _365GPSDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    devices = []
    for imei in coordinator.data.keys():
        devices.extend(
            [
                _365GPSPowerSavingTime(
                    coordinator,
                    imei,
                    coordinator.on_time_description,
                ),
                _365GPSPowerSavingTime(
                    coordinator,
                    imei,
                    coordinator.off_time_description,
                ),
            ],
        )

    async_add_entities(devices)


class _365GPSPowerSavingTime(_365GPSEntity, TimeEntity):
    @property
    def native_value(self) -> time | None:
        saving = self.coordinator.data[self._imei].saving

        if saving is None:
            return None

        return getattr(
            saving,
            self.entity_description.key,
        )

    async def async_set_value(self, value: time):
        saving = self.coordinator.data[self._imei].saving

        if saving is None:
            LOGGER.warning(
                "[%s] Power saving settings are not available",
                self._imei,
            )
            return

        LOGGER.debug(
            f"[{self._imei}] Setting {self.entity_description.key} to {value}"
        )

        setattr(saving, self.entity_description.key, value)

        await self.coordinator.api.set_sav(imei=self._imei, saving=saving)
        await self.coordinator.async_request_refresh()
