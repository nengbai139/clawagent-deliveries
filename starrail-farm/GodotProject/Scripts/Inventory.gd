class_name Inventory
extends RefCounted
##
## 物品增删与数量边界：收获入背包、售出扣库存，每次操作回写 last_result_status。
##

signal item_changed(item_id: String, quantity: int)

const MAX_STACK := 99

var items: Dictionary = {}
var last_result_status: String = "idle"

func count(item_id: String) -> int:
	return int(items.get(item_id, 0))

func add_item(item_id: String, amount: int) -> int:
	var key := item_id.strip_edges()
	if key == "" or amount <= 0:
		last_result_status = "failed"
		return 0
	var current := int(items.get(key, 0))
	var accepted := mini(amount, MAX_STACK - current)
	if accepted <= 0:
		last_result_status = "failed"
		return 0
	items[key] = current + accepted
	last_result_status = "added"
	emit_signal("item_changed", key, int(items[key]))
	return accepted

func remove_item(item_id: String, amount: int) -> int:
	var key := item_id.strip_edges()
	if key == "" or amount <= 0:
		last_result_status = "failed"
		return 0
	var current := int(items.get(key, 0))
	if current < amount:
		last_result_status = "failed"
		return 0
	var remaining := current - amount
	if remaining == 0:
		items.erase(key)
	else:
		items[key] = remaining
	last_result_status = "removed"
	emit_signal("item_changed", key, remaining)
	return amount
