from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.select import SelectEntity, SelectEntityDescription

from .const import DOMAIN
from .coordinator import _365GPSEntity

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
            GPSRouteDateSelect(
                coordinator,
                imei,
                SelectEntityDescription(
                    key="route_date",
                    name="Routendatum",
                ),
            )
        )

        entities.append(
            GPSRouteSourceSelect(
                coordinator,
                imei,
                SelectEntityDescription(
                    key="route_source",
                    name="Routenquelle",
                ),
            )
        )

        entities.append(
            GPSRouteNumberSelect(
                coordinator,
                imei,
                SelectEntityDescription(
                    key="route_number",
                    name="Einzelne Route",
                ),
            )
        )

    async_add_entities(entities)

class GPSRouteDateSelect(_365GPSEntity, SelectEntity):
    def __init__(self, coordinator, imei, entity_description):
        super().__init__(coordinator, imei, entity_description)

        if not hasattr(coordinator, "route_selected_date"):
            dates = sorted(coordinator.route_history.keys(), reverse=True)
            coordinator.route_selected_date = dates[0] if dates else None

    @property
    def options(self) -> list[str]:
        return sorted(self.coordinator.route_history.keys(), reverse=True)

    @property
    def current_option(self) -> str | None:
        selected = self.coordinator.route_selected_date

        if selected in self.options:
            return selected

        return self.options[0] if self.options else None

    async def async_select_option(self, option: str) -> None:
        if option not in self.options:
            return

        self.coordinator.route_selected_date = option
        self.coordinator.route_selected_route = "all"
        self.coordinator.async_update_listeners()


class GPSRouteSourceSelect(_365GPSEntity, SelectEntity):
    def __init__(self, coordinator, imei, entity_description):
        super().__init__(coordinator, imei, entity_description)

        if not hasattr(coordinator, "route_selected_source"):
            coordinator.route_selected_source = "all"

    @property
    def options(self) -> list[str]:
        return ["all", "GPS", "LBS"]

    @property
    def current_option(self) -> str:
        return self.coordinator.route_selected_source

    async def async_select_option(self, option: str) -> None:
        if option not in self.options:
            return

        self.coordinator.route_selected_source = option
        self.coordinator.route_selected_route = "all"
        self.coordinator.async_update_listeners()
        
class GPSRouteNumberSelect(_365GPSEntity, SelectEntity):
    def __init__(self, coordinator, imei, entity_description):
        super().__init__(coordinator, imei, entity_description)

        if not hasattr(coordinator, "route_selected_route"):
            coordinator.route_selected_route = "all"

    @property
    def options(self) -> list[str]:
        from datetime import datetime

        day = self.coordinator.route_selected_date
        source = self.coordinator.route_selected_source

        points = (
            self.coordinator.get_route_history(day, source)
            if day else []
        )

        points = sorted(points, key=lambda point: point["timestamp"])

        segments = []
        current_segment = []
        previous_time = None

        for point in points:
            try:
                current_time = datetime.fromisoformat(point["timestamp"])
            except (ValueError, KeyError, TypeError):
                continue

            if (
                previous_time is not None
                and (current_time - previous_time).total_seconds() > 600
            ):
                if len(current_segment) >= 2:
                    segments.append(current_segment)
                current_segment = []

            current_segment.append(current_time)
            previous_time = current_time

        if len(current_segment) >= 2:
            segments.append(current_segment)

        return ["all"] + [
            str(index)
            for index in range(1, len(segments) + 1)
        ]

    @property
    def current_option(self) -> str:
        return self.coordinator.route_selected_route

    async def async_select_option(self, option: str) -> None:
        if option not in self.options:
            return

        self.coordinator.route_selected_route = option
        self.async_write_ha_state()
        self.coordinator.async_update_listeners()