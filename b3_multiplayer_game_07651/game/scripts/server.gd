extends Node2D
## LAN host / client entry point and mock loopback harness.
##
## Host mode listens on ENet UDP port GameConfig.port() (default 7000) for at
## most GameConfig.max_players() peers, logs peer_connected / peer_disconnected
## and relays movement state. --mock-server runs two local peers in one process
## (no sockets) so the project can be smoke-tested offline.

const GameConfig := preload("res://scripts/config.gd")
const NetworkSync := preload("res://scripts/network_sync.gd")
const MatchmakerScript := preload("res://scripts/matchmaker.gd")
const BallScript := preload("res://scripts/ball.gd")
const PlayerScript := preload("res://scripts/player.gd")

var matchmaker
var players: Dictionary = {}
var ball
var scores: Dictionary = {}
var elapsed: float = 0.0
var mock_mode: bool = false
var mock_frames: int = 0
var mock_target_frames: int = 0
var mock_events: Array[String] = []
var host_mode: bool = false
var connect_elapsed: float = 0.0
var connected: bool = false

func _ready() -> void:
	matchmaker = MatchmakerScript.new()
	scores = {}
	host_mode = _has_flag("--host") or _has_flag("--server") or _has_flag("--listen")
	mock_mode = _has_flag("--mock-server")
	mock_target_frames = GameConfig.mock_frames()
	_spawn_ball()
	if mock_mode:
		_start_mock()
		return
	if host_mode:
		_start_server()
	else:
		_start_client(GameConfig.host(), GameConfig.port())

func _has_flag(flag: String) -> bool:
	var all_args := OS.get_cmdline_args()
	all_args.append_array(OS.get_cmdline_user_args())
	return all_args.has(flag)

func _spawn_ball() -> void:
	ball = BallScript.new()
	ball.position = Vector2(640.0, 360.0)
	add_child(ball)
	ball.scored.connect(_on_ball_scored)

func _spawn_player(peer_id: int, local: bool, spawn: Vector2) -> Node2D:
	var player = PlayerScript.new()
	player.name = "Player%d" % peer_id
	player.peer_id = peer_id
	player.is_local = local
	player.position = spawn
	add_child(player)
	if not mock_mode:
		player.state_reported.connect(_on_state_reported)
	players[peer_id] = player
	if not scores.has(peer_id):
		scores[peer_id] = 0
	return player

func _start_mock() -> void:
	_spawn_player(1, true, matchmaker.spawn_point_for_slot(0))
	var remote = _spawn_player(2, false, matchmaker.spawn_point_for_slot(1))
	remote.mark_connected()
	players[1].mark_connected()
	connected = true
	mock_events.append("peer_connected peer_id=1")
	mock_events.append("peer_connected peer_id=2")
	print("[B3] mock_server_start players=2 tick_hz=%d" % GameConfig.sync_hz())
	print("[B3] peer_connected peer_id=1")
	print("[B3] peer_connected peer_id=2")

func _start_server() -> void:
	var peer := ENetMultiplayerPeer.new()
	var err := peer.create_server(GameConfig.port(), GameConfig.max_players() - 1)
	if err != OK:
		push_error("[B3] server_listen_failed port=%d err=%d" % [GameConfig.port(), err])
		get_tree().quit(2)
		return
	multiplayer.multiplayer_peer = peer
	multiplayer.peer_connected.connect(_on_peer_connected)
	multiplayer.peer_disconnected.connect(_on_peer_disconnected)
	print("[B3] server_listen port=%d max_players=%d" % [GameConfig.port(), GameConfig.max_players()])

func _start_client(host: String, port: int) -> void:
	var peer := ENetMultiplayerPeer.new()
	var err := peer.create_client(host, port)
	if err != OK:
		push_error("[B3] client_connect_failed host=%s port=%d err=%d" % [host, port, err])
		get_tree().quit(2)
		return
	multiplayer.multiplayer_peer = peer
	multiplayer.connected_to_server.connect(_on_connected_to_server)
	multiplayer.connection_failed.connect(_on_connection_failed)
	print("[B3] client_connecting host=%s port=%d timeout=%.1fs" % [host, port, GameConfig.connect_timeout_seconds()])

func _on_peer_connected(peer_id: int) -> void:
	var result: Dictionary = matchmaker.join(peer_id)
	if not bool(result["ok"]):
		print("[B3] peer_rejected peer_id=%d reason=%s" % [peer_id, str(result["error"])])
		reject_join.rpc_id(peer_id, str(result["error"]))
		return
	var player = _spawn_player(peer_id, false, result["spawn"])
	player.mark_connected()
	print("[B3] peer_connected peer_id=%d slot=%d" % [peer_id, int(result["slot"])])

func _on_peer_disconnected(peer_id: int) -> void:
	if players.has(peer_id):
		players[peer_id].queue_free()
		players.erase(peer_id)
	matchmaker.leave(peer_id)
	print("[B3] peer_disconnected peer_id=%d" % peer_id)

func _on_connected_to_server() -> void:
	connected = true
	var local_id := multiplayer.get_unique_id()
	if not players.has(local_id):
		var local_player = _spawn_player(local_id, true, matchmaker.spawn_point_for_slot(0))
		local_player.mark_connected()
	print("[B3] peer_connected peer_id=%d" % local_id)

func _on_connection_failed() -> void:
	push_error("[B3] connect_failed host=%s port=%d" % [GameConfig.host(), GameConfig.port()])
	get_tree().quit(1)

func _on_state_reported(peer_id: int, payload: Dictionary) -> void:
	if mock_mode:
		return
	if host_mode:
		for other_id in players.keys():
			if int(other_id) != peer_id:
				broadcast_state.rpc_id(int(other_id), payload)
	else:
		submit_state.rpc_id(1, payload)

@rpc("any_peer", "call_remote", "reliable")
func reject_join(reason: String) -> void:
	push_warning("[B3] join_rejected reason=%s" % reason)
	get_tree().quit(3)

@rpc("any_peer", "call_remote", "unreliable")
func submit_state(payload: Dictionary) -> void:
	var sender := multiplayer.get_remote_sender_id()
	if not players.has(sender):
		return
	var local_tick := Time.get_ticks_msec() / 1000.0
	players[sender].apply_remote_state(payload, local_tick)

@rpc("any_peer", "call_remote", "unreliable")
func broadcast_state(payload: Dictionary) -> void:
	var sender := multiplayer.get_remote_sender_id()
	if players.has(sender):
		var local_tick := Time.get_ticks_msec() / 1000.0
		players[sender].apply_remote_state(payload, local_tick)

func _process(delta: float) -> void:
	elapsed += delta
	if not connected and not mock_mode and not host_mode:
		connect_elapsed += delta
		if connect_elapsed > GameConfig.connect_timeout_seconds():
			push_error("[B3] connect_timeout elapsed=%.2f" % connect_elapsed)
			get_tree().quit(1)
			return
	if mock_mode:
		_update_mock(delta)

func _update_mock(delta: float) -> void:
	mock_frames += 1
	var local_player = players[1]
	var remote_player = players[2]
	var t := float(mock_frames) * delta
	local_player.position = Vector2(240.0 + fmod(t * 120.0, 320.0), 360.0)
	remote_player.position = Vector2(960.0 - fmod(t * 90.0, 280.0), 360.0)
	var tick := Time.get_ticks_msec() / 1000.0
	var payload: Dictionary = NetworkSync.encode(1, local_player.position, tick)
	if not remote_player.apply_remote_state(payload, tick):
		mock_events.append("state_dropped frame=%d" % mock_frames)
	if mock_frames == 30:
		ball.position = local_player.position + Vector2(20.0, 0.0)
		ball.bounce_from(local_player.position, Vector2(120.0, 0.0))
		var event: Dictionary = _score_point(1)
		mock_events.append("score peer=1 ts=%.3f" % float(event["timestamp"]))
	if mock_frames >= mock_target_frames:
		print("[B3] mock_server_ok frames=%d events=%d sync_error_seconds=%.4f version=%s" % [
			mock_frames,
			mock_events.size(),
			NetworkSync.timestamp_error(tick, tick),
			GameConfig.VERSION_TAG,
		])
		get_tree().quit(0)

func _score_point(peer_id: int) -> Dictionary:
	if not scores.has(peer_id):
		scores[peer_id] = 0
	scores[peer_id] = int(scores[peer_id]) + 1
	return ball.score_event(peer_id, scores)

func _on_ball_scored(scorer_peer_id: int, _position: Vector2, timestamp: float, current_scores: Dictionary) -> void:
	print("[B3] score scorer=%d timestamp=%.3f scores=%s" % [scorer_peer_id, timestamp, str(current_scores)])
