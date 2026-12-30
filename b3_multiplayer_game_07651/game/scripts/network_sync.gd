extends RefCounted
## Timestamp-aligned movement state.
##
## A remote state whose timestamp differs from the local tick by more than
## GameConfig.sync_max_error_seconds() (default 0.1 s, rollback = 0.1) is
## dropped and re-sampled; accepted states drive interpolation in player.gd.

const GameConfig := preload("res://scripts/config.gd")

class State:
	var peer_id: int = 0
	var position: Vector2 = Vector2.ZERO
	var timestamp: float = 0.0

static func encode(peer_id: int, position: Vector2, timestamp: float) -> Dictionary:
	return {"peer_id": peer_id, "position": position, "timestamp": timestamp}

static func decode(payload: Dictionary) -> State:
	var state := State.new()
	state.peer_id = int(payload.get("peer_id", 0))
	state.position = payload.get("position", Vector2.ZERO)
	state.timestamp = float(payload.get("timestamp", 0.0))
	return state

static func timestamp_error(remote_timestamp: float, local_tick: float) -> float:
	return absf(remote_timestamp - local_tick)

static func accept_remote_state(payload: Dictionary, local_tick: float) -> State:
	var state := decode(payload)
	if timestamp_error(state.timestamp, local_tick) > GameConfig.sync_max_error_seconds():
		return null
	return state

static func interpolate(from_position: Vector2, to_position: Vector2, weight: float) -> Vector2:
	return from_position.lerp(to_position, clampf(weight, 0.0, 1.0))
