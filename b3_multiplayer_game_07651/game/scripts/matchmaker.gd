extends RefCounted
## Assigns up to GameConfig.max_players() peers to slots in join order.
## A peer beyond capacity is rejected with error "room_full".

const GameConfig := preload("res://scripts/config.gd")
const SPAWN_SPACING := 160.0
const SPAWN_Y := 320.0

var slots: Dictionary = {}
var order: Array[int] = []

func capacity() -> int:
	return GameConfig.max_players()

func spawn_point_for_slot(slot: int) -> Vector2:
	return Vector2(SPAWN_SPACING * float(slot + 1), SPAWN_Y)

func join(peer_id: int) -> Dictionary:
	if slots.has(peer_id):
		var existing := int(slots[peer_id])
		return {
			"ok": true,
			"slot": existing,
			"spawn": spawn_point_for_slot(existing),
			"error": "",
		}
	if slots.size() >= capacity():
		return {"ok": false, "slot": -1, "spawn": Vector2.ZERO, "error": "room_full"}
	var slot := slots.size()
	slots[peer_id] = slot
	order.append(slot)
	return {"ok": true, "slot": slot, "spawn": spawn_point_for_slot(slot), "error": ""}

func leave(peer_id: int) -> void:
	if not slots.has(peer_id):
		return
	var removed_slot := int(slots[peer_id])
	slots.erase(peer_id)
	for id in slots.keys():
		var current := int(slots[id])
		if current > removed_slot:
			slots[id] = current - 1
	order.clear()
	for id in slots.keys():
		order.append(int(slots[id]))
	order.sort()
