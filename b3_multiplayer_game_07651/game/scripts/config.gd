extends RefCounted
## Single source of truth for every tunable parameter.
##
## Each value is read from an environment variable (prefix B3_) at startup;
## unsetting the variable restores the default below (this is the rollback
## value). See b3_multiplayer_game_07651/TASK.md §4 for the full table.

const DEFAULT_PORT := 7000
const DEFAULT_HOST := "127.0.0.1"
const DEFAULT_MAX_PLAYERS := 4
const DEFAULT_SYNC_HZ := 15
const DEFAULT_SYNC_MAX_ERROR_SECONDS := 0.1
const DEFAULT_CONNECT_TIMEOUT_SECONDS := 15.0
const DEFAULT_BALL_SPEED := 420.0
const DEFAULT_MOCK_FRAMES := 120
const VERSION_TAG := "v1.0"

static func _env_int(name: String, fallback: int) -> int:
	var raw := OS.get_environment(name)
	if raw.is_valid_int():
		return int(raw)
	return fallback

static func _env_float(name: String, fallback: float) -> float:
	var raw := OS.get_environment(name)
	if raw.is_valid_float():
		return float(raw)
	return fallback

static func port() -> int:
	return _env_int("B3_PORT", DEFAULT_PORT)

static func host() -> String:
	var raw := OS.get_environment("B3_HOST")
	if raw.is_empty():
		return DEFAULT_HOST
	return raw

static func max_players() -> int:
	return clampi(_env_int("B3_MAX_PLAYERS", DEFAULT_MAX_PLAYERS), 2, 4)

static func sync_hz() -> int:
	return clampi(_env_int("B3_SYNC_HZ", DEFAULT_SYNC_HZ), 1, 60)

static func sync_max_error_seconds() -> float:
	return _env_float("B3_SYNC_MAX_ERROR_SECONDS", DEFAULT_SYNC_MAX_ERROR_SECONDS)

static func connect_timeout_seconds() -> float:
	return _env_float("B3_CONNECT_TIMEOUT_SECONDS", DEFAULT_CONNECT_TIMEOUT_SECONDS)

static func ball_speed() -> float:
	return _env_float("B3_BALL_SPEED", DEFAULT_BALL_SPEED)

static func mock_frames() -> int:
	return _env_int("B3_MOCK_FRAMES", DEFAULT_MOCK_FRAMES)
