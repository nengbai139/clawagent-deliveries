extends Node2D
## Ball physics: bounces off players along the impact normal and emits a
## timestamped scoring event that server.gd logs (mirrored in TRAJECTORY.md).

signal scored(scorer_peer_id: int, position: Vector2, timestamp: float, scores: Dictionary)

const GameConfig := preload("res://scripts/config.gd")
const BALL_RADIUS := 14.0
const ARENA_WIDTH := 1280.0
const ARENA_HEIGHT := 720.0

var velocity: Vector2 = Vector2.ZERO
var radius: float = BALL_RADIUS
var elapsed: float = 0.0

func _ready() -> void:
	velocity = Vector2(GameConfig.ball_speed(), 0.0)

func _physics_process(delta: float) -> void:
	elapsed += delta
	position += velocity * delta
	if position.y < radius or position.y > ARENA_HEIGHT - radius:
		velocity.y = -velocity.y
	if position.x < radius or position.x > ARENA_WIDTH - radius:
		velocity.x = -velocity.x

func bounce_from(player_position: Vector2, player_velocity: Vector2) -> Vector2:
	var normal := position - player_position
	if normal.length() < 0.001:
		normal = Vector2.RIGHT
	normal = normal.normalized()
	var speed := maxf(velocity.length(), GameConfig.ball_speed())
	velocity = (normal + player_velocity * 0.15).normalized() * speed
	return velocity

func score_event(scorer_peer_id: int, scores: Dictionary) -> Dictionary:
	var event := {
		"scorer_peer_id": scorer_peer_id,
		"position": [position.x, position.y],
		"timestamp": elapsed,
		"scores": scores.duplicate(),
	}
	scored.emit(scorer_peer_id, position, elapsed, scores)
	return event
