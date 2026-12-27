class_name PlayerController
extends CharacterBody2D
##
## 处理移动、交互与场景动作；只有有效按键键名才会写入
## TrajectoryRecorder.current_action，无效输入不记录。
##

const SPEED := 160.0
const VALID_ACTIONS := [
	"move_left", "move_right", "move_up", "move_down",
	"interact", "harvest", "plant", "shop", "quest",
]

var recorder: Node = null
var last_action: String = ""

func attach_recorder(target: Node) -> void:
	recorder = target

static func action_for_key(keycode: int) -> String:
	match keycode:
		KEY_A, KEY_LEFT:
			return "move_left"
		KEY_D, KEY_RIGHT:
			return "move_right"
		KEY_W, KEY_UP:
			return "move_up"
		KEY_S, KEY_DOWN:
			return "move_down"
		KEY_E:
			return "interact"
		KEY_H:
			return "harvest"
		KEY_P:
			return "plant"
		KEY_B:
			return "shop"
		KEY_Q:
			return "quest"
	return ""

func handle_action(action: String) -> bool:
	if not VALID_ACTIONS.has(action):
		return false
	last_action = action
	if recorder != null:
		recorder.set_action(action)
	velocity = Vector2.ZERO
	if action == "move_left":
		velocity.x = -SPEED
	elif action == "move_right":
		velocity.x = SPEED
	elif action == "move_up":
		velocity.y = -SPEED
	elif action == "move_down":
		velocity.y = SPEED
	return true

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		var action := action_for_key((event as InputEventKey).keycode)
		if action != "":
			handle_action(action)

func _physics_process(_delta: float) -> void:
	move_and_slide()
	if velocity == Vector2.ZERO and recorder != null:
		recorder.set_action("idle")
