# SPDX-License-Identifier: GPL-3.0-or-later
"""Typed views of Petra API data, plus normalisation of trip status."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any


class Phase(StrEnum):
    """Normalised trip phase. Stable vocabulary for automations, independent of
    the raw API strings (which may change)."""

    SCHEDULED = "scheduled"  # booked, no car yet
    APPROACHING = "approaching"  # car assigned and driving to pickup
    AT_PICKUP = "at_pickup"  # car has arrived at pickup
    ONBOARD = "onboard"  # passenger picked up, driving to destination
    FINISHED = "finished"  # passenger dropped off
    CANCELLED = "cancelled"  # deleted / cancelled
    NO_SHOW = "no_show"  # the driver ended the trip without the passenger
    UNKNOWN = "unknown"  # status we do not recognise


ACTIVE_PHASES = frozenset({Phase.APPROACHING, Phase.AT_PICKUP, Phase.ONBOARD})
TERMINAL_PHASES = frozenset({Phase.FINISHED, Phase.CANCELLED, Phase.NO_SHOW})

_COMBINED_STATUS_TO_PHASE = {
    "booked": Phase.SCHEDULED,
    "arriving": Phase.APPROACHING,
    "arrived": Phase.AT_PICKUP,
    "personIn": Phase.ONBOARD,
    "concluded": Phase.FINISHED,
    "completed": Phase.FINISHED,
    "deleted": Phase.CANCELLED,
    "cancelled": Phase.CANCELLED,
}
_STATE_TO_PHASE = {
    "booked": Phase.SCHEDULED,
    "arriving": Phase.APPROACHING,
    "arrived": Phase.AT_PICKUP,
    "customer": Phase.ONBOARD,
    "concluded": Phase.FINISHED,
    "completed": Phase.FINISHED,
    "deleted": Phase.CANCELLED,
    "cancelled": Phase.CANCELLED,
}

PERSON_EVENT_ARRIVED = 3
PERSON_EVENT_PICKED_UP = 0
PERSON_EVENT_DROPPED_OFF = 1
# Not documented; seen when a driver ended a trip at the pickup without the
# passenger (status "completed", no pickup event). The app has a "No show" status.
PERSON_EVENT_NO_SHOW = 2


def phase_of(combined_status: str | None, state: str | None) -> Phase:
    if combined_status in _COMBINED_STATUS_TO_PHASE:
        return _COMBINED_STATUS_TO_PHASE[combined_status]
    if state in _STATE_TO_PHASE:
        return _STATE_TO_PHASE[state]
    return Phase.UNKNOWN


def passenger_was_in(events: list[PersonEvent]) -> bool:
    return any(e.type in (PERSON_EVENT_PICKED_UP, PERSON_EVENT_DROPPED_OFF) for e in events)


def ended_as_no_show(phase: Phase, events: list[PersonEvent]) -> bool:
    """The trip is over, marked as no-show, and the passenger never got in."""
    return (
        phase in TERMINAL_PHASES
        and any(e.type == PERSON_EVENT_NO_SHOW for e in events)
        and not passenger_was_in(events)
    )


def parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


@dataclass(frozen=True)
class LatLon:
    lat: float
    lon: float


def decode_address_coordinates(coords: Any) -> LatLon | None:
    """addresses[].coordinates are integers scaled by 1e7 (x=lon, y=lat)."""
    if not isinstance(coords, dict):
        return None
    x, y = coords.get("x"), coords.get("y")
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        return None
    if x == 0 and y == 0:
        return None
    return LatLon(lat=y / 1e7, lon=x / 1e7)


@dataclass(frozen=True)
class GpsFix:
    """status.gpsPositions entries are plain decimal degrees (x=lon, y=lat)."""

    time: datetime
    lat: float
    lon: float


EARTH_RADIUS_M = 6_371_000.0

# Some cars keep sending one old position. Cars do stand still for minutes, but
# near the pickup or destination (seen: within 1.5 km), so a position counts as
# stuck when it repeats this long far from both...
STUCK_AFTER = timedelta(minutes=5)
STUCK_MIN_DISTANCE_M = 2000.0
# ...or when the car "jumps back" to exactly an earlier position. (The driver's
# button presses carry a real position; the next regular one is the old one again.)
JUMP_MIN_M = 1000.0
JUMP_MIN_SPEED_KMH = 300.0


def haversine_m(a: LatLon | GpsFix, b: LatLon | GpsFix) -> float:
    p = math.pi / 180
    dlat = (b.lat - a.lat) * p
    dlon = (b.lon - a.lon) * p
    h = math.sin(dlat / 2) ** 2 + math.cos(a.lat * p) * math.cos(b.lat * p) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def position_stuck(gps: list[GpsFix], stops: list[LatLon]) -> bool:
    """Is the newest position an old one that the car just keeps repeating?"""
    if len(gps) < 2:
        return False
    newest = gps[-1]

    def same(f: GpsFix) -> bool:
        return (f.lat, f.lon) == (newest.lat, newest.lon)

    start = len(gps) - 1
    while start > 0 and same(gps[start - 1]):
        start -= 1
    if (
        newest.time - gps[start].time >= STUCK_AFTER
        and stops
        and all(haversine_m(newest, s) > STUCK_MIN_DISTANCE_M for s in stops)
    ):
        return True
    if start == 0 or not any(same(f) for f in gps[:start]):
        return False
    jump = haversine_m(gps[start - 1], gps[start])
    seconds = max((gps[start].time - gps[start - 1].time).total_seconds(), 1.0)
    return jump > JUMP_MIN_M and jump / seconds * 3.6 > JUMP_MIN_SPEED_KMH


def decode_gps_positions(raw: Any) -> list[GpsFix]:
    fixes: list[GpsFix] = []
    if not isinstance(raw, list):
        return fixes
    for item in raw:
        if not isinstance(item, dict):
            continue
        t = parse_time(item.get("timeStamp"))
        x, y = item.get("x"), item.get("y")
        if t is None or not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            continue
        fixes.append(GpsFix(time=t, lat=float(y), lon=float(x)))
    fixes.sort(key=lambda f: f.time)
    return fixes


@dataclass(frozen=True)
class RoutedLeg:
    """Road route from the car's last fix to the next stop (set by routing.py)."""

    leg: str  # eta.Leg value
    duration_s: float
    distance_m: float
    engine: str


@dataclass(frozen=True)
class BookingAttribute:
    """A booking attribute, e.g. SK "SKOLTUR" (school trip). Set when amount > 0."""

    abbreviation: str | None
    description: str | None
    amount: float

    @property
    def is_set(self) -> bool:
        return self.amount > 0


@dataclass(frozen=True)
class PersonEvent:
    type: int
    time: datetime


@dataclass
class Trip:
    book_ref: int
    person_id: int
    person_name: str | None
    scheduled_pickup: datetime | None
    scheduled_dropoff: datetime | None
    combined_status: str | None
    state: str | None
    phase: Phase
    car_no: int | None
    trip_assigned: datetime | None
    trip_started: datetime | None
    trip_ended: datetime | None
    pickup: LatLon | None
    destination: LatLon | None
    coordinated_position: int | None
    coordinated_with_other: bool
    events: list[PersonEvent] = field(default_factory=list)
    gps: list[GpsFix] = field(default_factory=list)
    route: RoutedLeg | None = None
    status_time: datetime | None = None  # status.timeStamp: when the status last changed
    coordinable: bool | None = None  # the operator may pool this trip with others
    attributes: list[BookingAttribute] = field(default_factory=list)

    gps_stuck: bool = False  # the car keeps sending one old position

    @property
    def last_fix(self) -> GpsFix | None:
        """The car's position, or None when it is not known."""
        return self.gps[-1] if self.gps and not self.gps_stuck else None

    @property
    def pickup_recorded(self) -> bool:
        """The service recorded that the passenger got in (or out)."""
        return passenger_was_in(self.events)

    @property
    def last_update(self) -> datetime | None:
        """Latest news from the service about this trip: status change, GPS fix
        or pickup/drop-off event."""
        times = [t for t in (self.status_time, self.last_fix.time if self.last_fix else None) if t]
        times += [e.time for e in self.events]
        return max(times, default=None)

    def apply_detail(self, detail: dict[str, Any]) -> None:
        """Merge the order_detail response (which carries gpsPositions)."""
        status = detail.get("status") if isinstance(detail.get("status"), dict) else {}
        self.gps = decode_gps_positions(status.get("gpsPositions"))
        # Standing still only means "stuck" while the car should be driving.
        stops = [self.pickup, self.destination] if self.phase in ACTIVE_PHASES else []
        self.gps_stuck = position_stuck(self.gps, [s for s in stops if s])
        # The detail may be fresher than the list for these fields.
        self.trip_assigned = parse_time(status.get("tripAssigned")) or self.trip_assigned
        self.trip_started = parse_time(status.get("tripStarted")) or self.trip_started
        self.trip_ended = parse_time(status.get("tripEnded")) or self.trip_ended
        self.status_time = parse_time(status.get("timeStamp")) or self.status_time
        car = status.get("carNo")
        if isinstance(car, int) and car > 0:
            self.car_no = car


def _first_name(item: dict[str, Any]) -> str | None:
    name = item.get("firstName")
    if isinstance(name, str) and name.strip():
        return name.strip().title()
    return None


def parse_order(item: dict[str, Any]) -> Trip | None:
    """Parse one order from the order_list response. Returns None if unusable."""
    book_ref = item.get("bookRefNo")
    person_id = item.get("personID")
    if not isinstance(book_ref, int) or not isinstance(person_id, int):
        return None
    status = item.get("status") if isinstance(item.get("status"), dict) else {}
    combined = item.get("combinedStatus")
    state = status.get("state")
    pickup = destination = None
    for addr in item.get("addresses") or []:
        if not isinstance(addr, dict):
            continue
        coords = decode_address_coordinates(addr.get("coordinates"))
        if addr.get("type") == "pickup":
            pickup = coords
        elif addr.get("type") == "destination":
            destination = coords
    events = []
    for ev in item.get("persons") or []:
        if isinstance(ev, dict) and isinstance(ev.get("type"), int):
            t = parse_time(ev.get("timeStamp"))
            if t is not None:
                events.append(PersonEvent(type=ev["type"], time=t))
    events.sort(key=lambda e: e.time)
    phase = phase_of(combined, state)
    if ended_as_no_show(phase, events):
        phase = Phase.NO_SHOW
    car = status.get("carNo")
    coord_pos = item.get("coordinatedPosition")
    return Trip(
        book_ref=book_ref,
        person_id=person_id,
        person_name=_first_name(item),
        scheduled_pickup=parse_time(item.get("pickUpDateTime")),
        scheduled_dropoff=parse_time(item.get("dropOffTimeDateTime")),
        combined_status=combined if isinstance(combined, str) else None,
        state=state if isinstance(state, str) else None,
        phase=phase,
        car_no=car if isinstance(car, int) and car > 0 else None,
        trip_assigned=parse_time(status.get("tripAssigned")),
        trip_started=parse_time(status.get("tripStarted")),
        trip_ended=parse_time(status.get("tripEnded")),
        pickup=pickup,
        destination=destination,
        coordinated_position=coord_pos if isinstance(coord_pos, int) else None,
        coordinated_with_other=bool(item.get("coordinatedBookRefnr")),
        events=events,
        status_time=parse_time(status.get("timeStamp")),
        coordinable=item.get("coordinable") if isinstance(item.get("coordinable"), bool) else None,
        attributes=_attributes(item.get("attributes")),
    )


def _attributes(raw: Any) -> list[BookingAttribute]:
    out = []
    for a in raw if isinstance(raw, list) else []:
        if not isinstance(a, dict):
            continue
        amount = a.get("amount")
        out.append(BookingAttribute(
            abbreviation=a.get("abbreviation") if isinstance(a.get("abbreviation"), str) else None,
            description=a.get("description") if isinstance(a.get("description"), str) else None,
            amount=float(amount) if isinstance(amount, (int, float)) and not isinstance(amount, bool) else 0.0,
        ))
    return out


def parse_order_list(data: dict[str, Any]) -> list[Trip]:
    trips = []
    for item in data.get("items") or []:
        if isinstance(item, dict):
            trip = parse_order(item)
            if trip is not None:
                trips.append(trip)
    return trips
