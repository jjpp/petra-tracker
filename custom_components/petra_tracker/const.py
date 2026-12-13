# SPDX-License-Identifier: GPL-3.0-or-later
"""Constants for the Petra trip tracker integration."""

from __future__ import annotations

import logging

DOMAIN = "petra_tracker"
LOGGER = logging.getLogger(__package__)

# Config entry data
CONF_COUNTRY = "country"
CONF_TOKEN = "token"
CONF_BASE_URL = "base_url"
CONF_API_KEY = "api_key"
CONF_USER_ID = "user_id"
CONF_PERSONS = "persons"  # {person_id (str): first name or None}
CONF_USERNAME = "username"  # for pre-filling re-login; the password is never stored

# Options (with defaults)
OPT_ACTIVE_INTERVAL_S = "active_interval_s"
OPT_IDLE_INTERVAL_MIN = "idle_interval_min"
OPT_LEAD_TIME_MIN = "lead_time_min"
OPT_ETA_GRANULARITY_MIN = "eta_granularity_min"
OPT_HEARTBEAT_MIN = "heartbeat_min"
OPT_QUIET_HEARTBEAT_MIN = "quiet_heartbeat_min"
OPT_LATE_WARNING_MIN = "late_warning_min"
OPT_CAR_CHANGE_SETTLE_S = "car_change_settle_s"
OPT_FAILURE_ALERT_MIN = "failure_alert_min"
OPT_TRACK_ONBOARD = "track_onboard"
OPT_ASSUMED_SPEED_KMH = "assumed_speed_kmh"
OPT_TELEMETRY = "telemetry"
OPT_TELEMETRY_RETENTION_DAYS = "telemetry_retention_days"
OPT_END_NEAR_DESTINATION_M = "end_near_destination_m"
OPT_ROUTING = "routing"
OPT_ROUTING_URL = "routing_url"
OPT_ROUTING_API_KEY = "routing_api_key"
OPT_WAZE_REGION = "waze_region"

DEFAULT_OPTIONS: dict[str, int | float | bool] = {
    OPT_ACTIVE_INTERVAL_S: 30,
    OPT_IDLE_INTERVAL_MIN: 10,
    OPT_LEAD_TIME_MIN: 45,
    OPT_ETA_GRANULARITY_MIN: 1,
    OPT_HEARTBEAT_MIN: 0,
    OPT_QUIET_HEARTBEAT_MIN: 0,
    OPT_LATE_WARNING_MIN: 1,
    OPT_CAR_CHANGE_SETTLE_S: 30,
    OPT_FAILURE_ALERT_MIN: 3,
    OPT_TRACK_ONBOARD: True,
    OPT_ASSUMED_SPEED_KMH: 25,
    OPT_END_NEAR_DESTINATION_M: 1000,
    OPT_TELEMETRY: False,
    OPT_TELEMETRY_RETENTION_DAYS: 30,
    OPT_ROUTING: "straight_line",  # no external service unless the user picks one
    OPT_ROUTING_URL: "",  # empty = the engine's public default
    OPT_ROUTING_API_KEY: "",
    OPT_WAZE_REGION: "eu",
}

TOKEN_WARN_DAYS = 7
REAUTH_DAYS = 3  # ask for a new login this long before the token expires
PERSON_DISCOVERY_DAYS = 30

# Events fired on the HA bus (build notifications on these).
EVENT_STATE_CHANGED = f"{DOMAIN}_state_changed"
EVENT_ETA_CHANGED = f"{DOMAIN}_eta_changed"
EVENT_HEARTBEAT = f"{DOMAIN}_heartbeat"
EVENT_CAR_NOT_ASSIGNED = f"{DOMAIN}_car_not_assigned"
EVENT_CAR_CHANGED = f"{DOMAIN}_car_changed"
EVENT_SCHEMA_DRIFT = f"{DOMAIN}_schema_drift"
EVENT_TOKEN_EXPIRING = f"{DOMAIN}_token_expiring"
EVENT_CONNECTION_DEGRADED = f"{DOMAIN}_connection_degraded"
EVENT_CONNECTION_RESTORED = f"{DOMAIN}_connection_restored"

STATUS_IDLE = "idle"

STORAGE_VERSION = 1
