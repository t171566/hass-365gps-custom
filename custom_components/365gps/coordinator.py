from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Optional, Type

from homeassistant.components.button import ButtonEntityDescription
from homeassistant.components.device_tracker import TrackerEntityDescription
from homeassistant.components.number import NumberEntityDescription, NumberMode
from homeassistant.components.sensor import SensorDeviceClass, SensorEntityDescription
from homeassistant.components.switch import SwitchEntityDescription
from homeassistant.components.time import TimeEntityDescription
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    UnitOfLength,
    UnitOfSpeed,
    UnitOfTime,
)
from homeassistant.helpers.entity import DeviceInfo, EntityDescription
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .api import _365GPSAPI, Saving
from .const import DATA_UPDATE_INTERVAL, DOMAIN, LocationSource

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


LOGGER = logging.getLogger(DOMAIN)


@dataclass
class DeviceData:
    name: str
    imei: str
    device: str
    sw_version: str
    hw_version: str

    latitude: float
    longitude: float
    update_time: datetime
    speed: Optional[int]
    altitude: int
    direction: int
    status: str
    location_source: LocationSource
    ignore_lbs: bool

    battery_level: int
    cellular_signal: int

    update_interval: int
    led: bool
    speaker: bool

    saving: Optional[Saving]

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            name=self.name,
            identifiers={(DOMAIN, self.imei)},
            model=self.device,
            sw_version=self.sw_version,
            hw_version=self.hw_version,
        )


class _365GPSDataUpdateCoordinator(DataUpdateCoordinator):
    sensor_descriptions = (
        SensorEntityDescription(
            key="update_time",
            name="Update Time",
            device_class=SensorDeviceClass.TIMESTAMP,
        ),
        SensorEntityDescription(
            key="speed",
            name="Speed",
            device_class=SensorDeviceClass.SPEED,
            native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        ),
        SensorEntityDescription(
            key="altitude",
            name="Altitude",
            device_class=SensorDeviceClass.DISTANCE,
            native_unit_of_measurement=UnitOfLength.METERS,
        ),
        SensorEntityDescription(
            key="direction",
            name="Direction",
            native_unit_of_measurement=DEGREE,
            icon="mdi:compass-rose",
        ),
        SensorEntityDescription(
            key="status",
            name="Status",
            device_class=SensorDeviceClass.ENUM,
        ),
        SensorEntityDescription(
            key="location_source",
            name="Location Source",
            device_class=SensorDeviceClass.ENUM,
            icon="mdi:crosshairs-gps",
        ),
        SensorEntityDescription(
            key="battery_level",
            name="Battery Level",
            device_class=SensorDeviceClass.BATTERY,
            native_unit_of_measurement=PERCENTAGE,
        ),
        SensorEntityDescription(
            key="cellular_signal",
            name="Cellular Signal",
            icon="mdi:signal",
        ),
    )

    led_descriptions = SwitchEntityDescription(
        key="led",
        name="LED",
    )
    speaker_description = SwitchEntityDescription(
        key="speaker",
        name="Speaker",
    )
    find_description = SwitchEntityDescription(
        key="find",
        name="Find",
        icon="mdi:bell",
    )

    remote_description = SwitchEntityDescription(
        key="remote",
        name="Remote",
        icon="mdi:power-sleep",
    )
    ignore_lbs_description = SwitchEntityDescription(
        key="ignore_lbs",
        name="Ignore LBS",
        icon="mdi:crosshairs-gps",
    )
    power_saving_description = SwitchEntityDescription(
        key="power_saving",
        name="Power Saving",
        icon="mdi:power-sleep",
    )
    on_time_description = TimeEntityDescription(
        key="power_saving_on_time",
        name="Power Saving ON Time",
    )
    off_time_description = TimeEntityDescription(
        key="power_saving_off_time",
        name="Power Saving OFF Time",
    )

    update_interval_description = NumberEntityDescription(
        key="update_interval",
        name="Update Interval",
        mode=NumberMode.BOX,
        native_min_value=10,
        native_max_value=65535,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        icon="mdi:update",
    )
    precision_mode_description = ButtonEntityDescription(
        key="precision_mode",
        name="Precision Update Interval",
        icon="mdi:timer-10",
    )
    power_saving_mode_description = ButtonEntityDescription(
        key="power_saving_mode",
        name="Power Saving Update Interval",
        icon="mdi:clock-time-two",
    )
    sleep_mode_description = ButtonEntityDescription(
        key="sleep_mode",
        name="Sleep Update Interval",
        icon="mdi:sleep",
    )
    shutdown_description = ButtonEntityDescription(
        key="shutdown",
        name="Shutdown",
        icon="mdi:power",
    )
    reboot_description = ButtonEntityDescription(
        key="reboot",
        name="Reboot",
        icon="mdi:autorenew",
    )

    device_tracker_description = TrackerEntityDescription(
        key="device_tracker",
        name="Device Tracker",
    )

    def __init__(
        self,
        api: _365GPSAPI,
        hass: HomeAssistant,
    ):
        super().__init__(
            hass,
            LOGGER,
            name=f"{DOMAIN}_{api.username}",
            update_interval=timedelta(seconds=DATA_UPDATE_INTERVAL),
            update_method=self.get_device_data,
        )
        self.api = api

        self.route_store = Store(
            hass,
            1,
            f"{DOMAIN}_{api.username}_routes",
        )
        self.route_history = {}
        self.route_selected_date = None
        self.route_selected_source = "GPS"
        self.route_selected_route = "all"
        self._route_update_unsub = None
        

    async def async_load_route_history(self) -> None:
        stored_data = await self.route_store.async_load()

        if isinstance(stored_data, dict):
            self.route_history = stored_data
        else:
            self.route_history = {}


        dates = sorted(self.route_history.keys(), reverse=True)

        if dates:
            self.route_selected_date = dates[0]


    def async_start_route_updates(self) -> None:
        if self._route_update_unsub is None:
            self._route_update_unsub = async_track_time_interval(
                self.hass,
                self._async_update_route_history,
                timedelta(minutes=5),
            )

    def async_stop_route_updates(self) -> None:
        if self._route_update_unsub is not None:
            self._route_update_unsub()
            self._route_update_unsub = None

    def get_route_history(
        self,
        day: str,
        source: str = "all",
    ) -> list[dict]:
        points = self.route_history.get(day, [])

        if source == "all":
            return list(points)

        return [
            point
            for point in points
            if point.get("source") == source.upper()
        ]



    async def _async_update_route_history(self, now=None) -> None:
        from datetime import timezone
        from homeassistant.util import dt as dt_util

        try:
            local_now = dt_util.now()

            start_local = local_now.replace(
                hour=0,
                minute=0,
                second=0,
                microsecond=0,
            )
            end_local = start_local + timedelta(days=1) - timedelta(seconds=1)

            start_utc = dt_util.as_utc(start_local).replace(tzinfo=None)
            end_utc = dt_util.as_utc(end_local).replace(tzinfo=None)

            route_data = await self.api.get_route(
                start_utc.strftime("%Y-%m-%d %H:%M:%S"),
                end_utc.strftime("%Y-%m-%d %H:%M:%S"),
            )

            if not isinstance(route_data, list):
                return

            day_key = local_now.date().isoformat()

            existing_points = self.route_history.get(day_key, [])
            points_by_key = {}

            for point in existing_points:
                if isinstance(point, dict):
                    key = (
                        point.get("timestamp"),
                        point.get("source"),
                        point.get("latitude"),
                        point.get("longitude"),
                    )
                    points_by_key[key] = point

            for point in route_data:
                if not isinstance(point, dict):
                    continue

                gps_value = point.get("gps")
                if not isinstance(gps_value, str):
                    continue

                parts = gps_value.split(",")

                if len(parts) < 11:
                    continue

                if parts[2] == "1":
                    source = "GPS"
                elif parts[2] == "2":
                    source = "LBS"
                else:
                    continue

                try:
                    timestamp_utc = datetime.strptime(
                        parts[0],
                        "%Y-%m-%d %H:%M:%S",
                    ).replace(tzinfo=timezone.utc)

                    timestamp_local = dt_util.as_local(
                        timestamp_utc
                    )

                    latitude = float(parts[5])
                    longitude = float(parts[6])

                    if not (-90 <= latitude <= 90):
                        continue

                    if not (-180 <= longitude <= 180):
                        continue

                except (ValueError, IndexError):
                    continue

                saved_point = {
                    "timestamp": timestamp_local.isoformat(),
                    "source": source,
                    "latitude": latitude,
                    "longitude": longitude,
                }

                key = (
                    saved_point["timestamp"],
                    source,
                    latitude,
                    longitude,
                )

                points_by_key[key] = saved_point

            self.route_history[day_key] = list(points_by_key.values())

            if not getattr(self, "route_selected_date", None):
                self.route_selected_date = day_key

            if not hasattr(self, "route_selected_source"):
                self.route_selected_source = "all"

            cutoff = (
                local_now.date() - timedelta(days=29)
            ).isoformat()

            self.route_history = {
                day: points
                for day, points in self.route_history.items()
                if day >= cutoff
            }

            await self.route_store.async_save(self.route_history)

            LOGGER.warning(
                "365GPS Routenspeicherung: Datum=%s, Punkte=%s",
                day_key,
                len(self.route_history[day_key]),
            )

        except Exception:
            LOGGER.exception("365GPS Routenspeicherung fehlgeschlagen")

    async def get_device_data(self) -> dict[str, DeviceData]:
        raw_devices = await self.api.get_ilist()
        

        devices = {}


        for raw_device in raw_devices:
            imei = raw_device["imei"]
            name = raw_device["name"]
            device = raw_device["device"]
            version = raw_device["ver"].split(";")[0]

            gps_parts = raw_device["gps"].split(",")



            update_time = gps_parts[0]
            direction = int(gps_parts[4]) if gps_parts[4] != "" else None
            lat_google = float(gps_parts[5])
            lng_google = float(gps_parts[6])
            altitude = int(gps_parts[7]) or None

            update_time = datetime.strptime(
                update_time + "+00:00",
                "%Y-%m-%d %H:%M:%S%z",
            )
            speed_value = raw_device.get("speed")
            speed = int(speed_value) if speed_value not in (None, "") else None
            status = "Offline" if raw_device["log"].startswith("OUT") else "Static"
            status = "Moving" if speed else status

            source_type = (
                LocationSource.LBS
                if direction is None and altitude is None
                else LocationSource.GPS
            )

            battery_level = int(raw_device["bat"])
            cellular_signal = int(raw_device["level"])

            update_interval = int(raw_device["sec"])
            _onoff = int(raw_device["onoff"], base=16)
            led = bool((_onoff >> 0) & 1)
            speaker = bool((_onoff >> 1) & 1)

            saving_data = await self.api.get_sav(imei)
            saving_value = None

            if isinstance(saving_data, list) and saving_data:
                if isinstance(saving_data[0], dict):
                    saving_value = saving_data[0].get("saving")

            saving_config = (
                Saving(saving_value)
                if isinstance(saving_value, str) and len(saving_value) >= 26
                else None
            )

            devices[imei] = DeviceData(
                name=name,
                imei=imei,
                device=device,
                sw_version=self.api.ver,
                hw_version=version,
                latitude=lat_google,
                longitude=lng_google,
                update_time=update_time,
                speed=speed,
                altitude=altitude,
                direction=direction,
                status=status,
                location_source=source_type,
                ignore_lbs=False,
                battery_level=battery_level,
                cellular_signal=cellular_signal,
                update_interval=update_interval,
                led=led,
                speaker=speaker,
                saving=saving_config,
            )
            LOGGER.debug(devices[imei])

        return devices


class _365GPSEntity(CoordinatorEntity):
    def __init__(
        self,
        coordinator: _365GPSDataUpdateCoordinator,
        imei: str,
        entity_description: Type[EntityDescription],
    ):
        super().__init__(coordinator, context=imei)
        self._imei = imei
        self.entity_description = entity_description

        self._attr_device_info = self.coordinator.data[self._imei].device_info
        self._attr_unique_id = f"{self._imei}_{self.entity_description.key}"
        self._attr_name = (
            self.coordinator.data[self._imei].name + " " + entity_description.name
        )
