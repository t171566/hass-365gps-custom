from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
)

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

    devices = []

    for imei in coordinator.data.keys():
        devices.extend(
            [
                _365GPSSensorEntity(coordinator, imei, desc)
                for desc in coordinator.sensor_descriptions
            ]
        )

        devices.append(
            GPSRouteHistorySensor(
                coordinator,
                imei,
                SensorEntityDescription(
                    key="route_history",
                    name="Routenverlauf",
                ),
            )
        )

    async_add_entities(devices)


class _365GPSSensorEntity(_365GPSEntity, SensorEntity):
    @property
    def native_value(self):
        return getattr(
            self.coordinator.data[self._imei],
            self.entity_description.key,
        )


class GPSRouteHistorySensor(_365GPSEntity, SensorEntity):
    @property
    def native_value(self) -> int:
        day = self.coordinator.route_selected_date
        source = self.coordinator.route_selected_source

        if not day:
            return 0

        return len(self.coordinator.get_route_history(day, source))

    @property
    def extra_state_attributes(self) -> dict:
        from datetime import datetime
        from math import radians, sin, cos, sqrt, atan2

        day = self.coordinator.route_selected_date
        source = self.coordinator.route_selected_source
        selected_route = self.coordinator.route_selected_route

        points = (
            self.coordinator.get_route_history(day, source)
            if day
            else []
        )

        points = sorted(
            points,
            key=lambda point: point["timestamp"],
        )

        segments = []
        current_segment = []
        previous_time = None

        for point in points:
            try:
                current_time = datetime.fromisoformat(
                    point["timestamp"]
                )
                coordinate = [
                    point["longitude"],
                    point["latitude"],
                ]
            except (ValueError, KeyError, TypeError):
                continue

            if (
                previous_time is not None
                and (current_time - previous_time).total_seconds() > 600
            ):
                if len(current_segment) >= 2:
                    segments.append(current_segment)
                current_segment = []

            current_segment.append({
                "coordinate": coordinate,
                "time": current_time,
            })
            previous_time = current_time

        if len(current_segment) >= 2:
            segments.append(current_segment)

        features = []
        route_details = []

        for index, segment in enumerate(segments, start=1):
            if selected_route != "all" and str(index) != str(selected_route):
                continue
            distance = 0.0

            for first, second in zip(segment, segment[1:]):
                lon1, lat1 = first["coordinate"]
                lon2, lat2 = second["coordinate"]

                lat1 = radians(lat1)
                lat2 = radians(lat2)
                dlat = lat2 - lat1
                dlon = radians(lon2 - lon1)

                a = (
                    sin(dlat / 2) ** 2
                    + cos(lat1) * cos(lat2)
                    * sin(dlon / 2) ** 2
                )

                distance += (
                    6371 * 2 * atan2(sqrt(a), sqrt(1 - a))
                )

            start_time = segment[0]["time"]
            end_time = segment[-1]["time"]
            duration = (
                end_time - start_time
            ).total_seconds() / 60

            distance = round(distance, 2)

            route_details.append({
                "route": index,
                "start": start_time.strftime("%H:%M"),
                "end": end_time.strftime("%H:%M"),
                "duration_minutes": round(duration),
                "distance_km": distance,
                "point_count": len(segment),
            })

            features.append({
                "type": "Feature",
                "properties": {
                    "route": index,
                    "distance_km": distance,
                    "duration_minutes": round(duration),
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        item["coordinate"] for item in segment
                    ],
                },
            })

        return {
            "date": day,
            "source": source,
            "point_count": len(points),
            "segment_count": len(segments),
            "routes": route_details,
            "route_geojson": {
                "type": "FeatureCollection",
                "features": features,
            },
        }

