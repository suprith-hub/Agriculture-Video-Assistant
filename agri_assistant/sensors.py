"""Soil sensor data from the IoT gateway, via the ThingSpeak REST API."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from .config import Settings

# Generic placeholder thresholds. NPK sensor output is only indicative and
# optimal levels depend on crop and soil; calibrate these for your field.
MOISTURE_LOW, MOISTURE_HIGH = 30.0, 70.0  # %
TEMP_LOW, TEMP_HIGH = 10.0, 35.0  # deg C
N_LOW, P_LOW, K_LOW = 50.0, 20.0, 100.0  # mg/kg


@dataclass
class SoilReading:
    moisture_pct: Optional[float]
    temperature_c: Optional[float]
    nitrogen: Optional[float]
    phosphorus: Optional[float]
    potassium: Optional[float]
    timestamp: Optional[datetime] = None

    def summary(self) -> str:
        def f(v, unit):
            return "n/a" if v is None else f"{v:g} {unit}"

        when = self.timestamp.strftime("%Y-%m-%d %H:%M UTC") if self.timestamp else "unknown time"
        return (
            f"Soil reading ({when}): moisture {f(self.moisture_pct, '%')}, "
            f"temperature {f(self.temperature_c, 'C')}, N {f(self.nitrogen, 'mg/kg')}, "
            f"P {f(self.phosphorus, 'mg/kg')}, K {f(self.potassium, 'mg/kg')}"
        )

    def flags(self) -> List[str]:
        out = []
        if self.moisture_pct is not None:
            if self.moisture_pct < MOISTURE_LOW:
                out.append("soil is dry")
            elif self.moisture_pct > MOISTURE_HIGH:
                out.append("soil is waterlogged / very wet")
        if self.temperature_c is not None:
            if self.temperature_c < TEMP_LOW:
                out.append("soil is cold")
            elif self.temperature_c > TEMP_HIGH:
                out.append("soil is hot")
        for name, val, low in (("nitrogen", self.nitrogen, N_LOW), ("phosphorus", self.phosphorus, P_LOW), ("potassium", self.potassium, K_LOW)):
            if val is not None and val < low:
                out.append(f"low {name}")
        return out

    def describe(self) -> str:
        flags = self.flags()
        return self.summary() + (". Observations: " + ", ".join(flags) + "." if flags else ". No out-of-range values.")


def _num(v) -> Optional[float]:
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def parse_feed(feed: dict, settings: Optional[Settings] = None) -> SoilReading:
    """Convert one ThingSpeak feed entry (field1..field5 + created_at) to a SoilReading."""
    s = settings or Settings()
    ts = None
    if feed.get("created_at"):
        try:
            ts = datetime.fromisoformat(feed["created_at"].replace("Z", "+00:00"))
        except ValueError:
            ts = None
    return SoilReading(
        moisture_pct=_num(feed.get(f"field{s.field_moisture}")),
        temperature_c=_num(feed.get(f"field{s.field_temperature}")),
        nitrogen=_num(feed.get(f"field{s.field_nitrogen}")),
        phosphorus=_num(feed.get(f"field{s.field_phosphorus}")),
        potassium=_num(feed.get(f"field{s.field_potassium}")),
        timestamp=ts,
    )


def fetch_latest(settings: Settings, timeout: float = 10.0) -> Optional[SoilReading]:
    """Latest reading from ThingSpeak, or None if unconfigured, unreachable or stale."""
    if not settings.sensors_configured:
        return None
    url = f"https://api.thingspeak.com/channels/{urllib.parse.quote(settings.thingspeak_channel)}/feeds/last.json"
    if settings.thingspeak_read_key:
        url += "?" + urllib.parse.urlencode({"api_key": settings.thingspeak_read_key})
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            feed = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    if not isinstance(feed, dict):  # ThingSpeak answers "-1" for an empty channel
        return None
    reading = parse_feed(feed, settings)
    if reading.timestamp is not None:
        age = (datetime.now(timezone.utc) - reading.timestamp).total_seconds()
        if age > settings.sensor_max_age_s:
            return None
    return reading
