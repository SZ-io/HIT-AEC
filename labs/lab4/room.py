"""Simulated smart room state and device control tools."""

ROOM_NAME = "Living Room"
MIN_TEMP = 16
MAX_TEMP = 30
VALID_AC_MODES = ("cool", "heat", "fan")
VALID_BLINDS = ("open", "closed")

ROOM_STATE: dict[str, bool | int | str] = {
    "lights_on": False,
    "brightness": 70,
    "ac_on": True,
    "ac_temp": 24,
    "ac_mode": "cool",
    "blinds": "open",
}


def get_room_status() -> dict[str, bool | int | str]:
    """Return the current state of the Living Room lights, AC, and blinds."""
    return {"room": ROOM_NAME, **ROOM_STATE}


def set_lights(on: bool, brightness: int = 80) -> dict[str, bool | int | str] | str:
    """Turn the Living Room lights on or off and set brightness (0-100%)."""
    if not 0 <= brightness <= 100:
        return f"Invalid brightness {brightness}%. Must be between 0 and 100."
    ROOM_STATE["lights_on"] = on
    ROOM_STATE["brightness"] = brightness if on else 0
    return get_room_status()


def set_ac(on: bool, temperature: int = 24, mode: str = "cool") -> dict[str, bool | int | str] | str:
    """Control the Living Room AC power, target temperature (16-30°C), and mode (cool/heat/fan)."""
    normalized_mode = mode.strip().lower()
    if normalized_mode not in VALID_AC_MODES:
        return f"Invalid AC mode '{mode}'. Choose from: {', '.join(VALID_AC_MODES)}."
    if not MIN_TEMP <= temperature <= MAX_TEMP:
        return f"Invalid temperature {temperature}°C. Allowed range is {MIN_TEMP}-{MAX_TEMP}°C."
    ROOM_STATE["ac_on"] = on
    ROOM_STATE["ac_temp"] = temperature
    ROOM_STATE["ac_mode"] = normalized_mode
    return get_room_status()


def set_blinds(position: str) -> dict[str, bool | int | str] | str:
    """Set the Living Room blinds to 'open' or 'closed'."""
    normalized = position.strip().lower()
    if normalized not in VALID_BLINDS:
        return f"Invalid blinds position '{position}'. Choose 'open' or 'closed'."
    ROOM_STATE["blinds"] = normalized
    return get_room_status()
