extends CharacterBody2D
## Local input moves immediately; state is reported at GameConfig.sync_hz()
## (default 15 Hz). Remote players converge by interpolation. A client that
## does not receive peer_connected within the configured timeout exits.

signal state_reported(peer_id: int, payload: Dictionary)

const GameConfig := preload("res://scripts/config.gd")
const NetworkSync := preload("res://scripts/network_sync.gd")
const MOVE_SPEED := 240.0

var peer_id: int = 0
var is_local: bool = false
var move_speed: float = MOVE_SPEED
var send_interval: float = 0.0
var send_accumulator: float = 0.0
var connect_elapsed: float = 0.0
var connected: bool = false
var target_position: Vector2 = Vector2.ZERO
var render_position: Vector2 = Vector2.ZERO

func _ready() -> void:
	send_interval = 1.0 / float(GameConfig.sync_hz())
	target_position = position
	render_position = position

func _physics_process(delta: float) -> void:
	if not connected:
		connect_elapsed += delta
		if connect_elapsed > GameConfig.connect_timeout_seconds():
			push_error("[B3] connect_timeout peer_id=%d elapsed=%.2f" % [peer_id, connect_elapsed])
			get_tree().quit(1)
		return
	if is_local:
		var direction := Vector2.ZERO
		if Input.is_key_pressed(KEY_A) or Input.is_key_pressed(KEY_LEFT):
			direction.x -= 1.0
		if Input.is_key_pressed(KEY_D) or Input.is_key_pressed(KEY_RIGHT):
			direction.x += 1.0
		if Input.is_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP):
			direction.y -= 1.0
		if Input.is_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN):
			direction.y += 1.0
		if direction.length() > 0.0:
			direction = direction.normalized()
		position += direction * move_speed * delta
		send_accumulator += delta
		if send_accumulator >= send_interval:
			send_accumulator = 0.0
			var payload: Dictionary = NetworkSync.encode(peer_id, position, Time.get_ticks_msec() / 1000.0)
			state_reported.emit(peer_id, payload)
		target_position = position
	else:
		var weight := clampf(delta * float(GameConfig.sync_hz()), 0.0, 1.0)
		render_position = NetworkSync.interpolate(render_position, target_position, weight)
		position = render_position

func apply_remote_state(payload: Dictionary, local_tick: float) -> bool:
	var state = NetworkSync.accept_remote_state(payload, local_tick)
	if state == null:
		return false
	target_position = state.position
	return true

func mark_connected() -> void:
	connected = true
	connect_elapsed = 0.0
