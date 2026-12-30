
from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.device_tracker import TrackerEntityDescription

from .const import DOMAIN, LocationSource
from .coordinator import _365GPSEntity

try:
    from homeassistant.components.device_tracker import TrackerEntity
except ImportError:
    from homeassistant.components.device_tracker.config_entry import TrackerEntity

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

    entities = []

    for imei in coordinator.data.keys():
        entities.append(
            GPSDeviceTracker(
                coordinator, imei, coordinator.device_tracker_description
            )
        )

        entities.append(
            FilteredGPSDeviceTracker(
                coordinator,
                imei,
                TrackerEntityDescription(
                    key="device_tracker_gps",
                    name="GPS",
                ),
                LocationSource.GPS,
            )
        )

        entities.append(
            FilteredGPSDeviceTracker(
                coordinator,
                imei,
                TrackerEntityDescription(
                    key="device_tracker_lbs",
                    name="LBS",
                ),
                LocationSource.LBS,
            )
        )

    async_add_entities(entities)


class GPSDeviceTracker(_365GPSEntity, TrackerEntity):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._attr_name = self.coordinator.data[self._imei].name

    @property
    def latitude(self) -> float | None:
        data = self.coordinator.data[self._imei]
        if data.location_source == LocationSource.LBS and data.ignore_lbs:
            return None
        return data.latitude

    @property
    def longitude(self) -> float | None:
        data = self.coordinator.data[self._imei]
        if data.location_source == LocationSource.LBS and data.ignore_lbs:
            return None
        return data.longitude

    @property
    def source_type(self) -> LocationSource:
        return self.coordinator.data[self._imei].location_source

    @property
    def location_accuracy(self) -> int:
        return 10 if self.source_type == LocationSource.GPS else 100

    @property
    def extra_state_attributes(self) -> dict:
        data = self.coordinator.data[self._imei]
        return {
            "update_time": data.update_time,
            "speed": data.speed,
            "altitude": data.altitude,
            "direction": data.direction,
            "status": data.status,
            "location_source": data.location_source,
            "battery_level": data.battery_level,
            "cellular_signal": data.cellular_signal,
            "update_interval": data.update_interval,
            "imei": data.imei,
            "device": data.device,
            "sw_version": data.sw_version,
            "hw_version": data.hw_version,
        }


class FilteredGPSDeviceTracker(GPSDeviceTracker):
    def __init__(
        self,
        coordinator,
        imei,
        entity_description,
        source: LocationSource,
    ):
        super().__init__(coordinator, imei, entity_description)
        self._source_filter = source
        self._attr_name = (
            f"{coordinator.data[imei].name} "
            f"{'GPS' if source == LocationSource.GPS else 'LBS'}"
        )

    @property
    def latitude(self) -> float | None:
        data = self.coordinator.data[self._imei]

        if data.location_source != self._source_filter:
            return None

        if self._source_filter == LocationSource.LBS and data.ignore_lbs:
            return None

        return data.latitude

    @property
    def longitude(self) -> float | None:
        data = self.coordinator.data[self._imei]

        if data.location_source != self._source_filter:
            return None

        if self._source_filter == LocationSource.LBS and data.ignore_lbs:
            return None

        return data.longitude

    @property
    def source_type(self) -> LocationSource:
        return self._source_filter

    @property
    def location_accuracy(self) -> int:
        return 10 if self._source_filter == LocationSource.GPS else 100
