class_name ShopSystem
extends Node
##
## 商店：买入种子、卖出作物；余额与库存边界都在这里检查。
##

const STARTING_GOLD := 50

var gold: int = STARTING_GOLD
var last_result_status: String = "idle"

func buy_seed(seed_id: String, seed_data: Node, inventory: RefCounted) -> Dictionary:
	var def: Dictionary = seed_data.get_seed(seed_id)
	if def.is_empty():
		last_result_status = "failed"
		return {"ok": false, "status": "failed", "reason": "unknown_seed"}
	var price: int = int(def["buy_price"])
	if gold < price:
		last_result_status = "failed"
		return {"ok": false, "status": "failed", "reason": "not_enough_gold"}
	gold -= price
	inventory.add_item("seed:" + seed_id, 1)
	last_result_status = "bought"
	return {"ok": true, "status": "bought", "seed_id": seed_id, "gold": gold}

func sell_crop(item_id: String, amount: int, sell_price: int, inventory: RefCounted) -> Dictionary:
	if amount <= 0 or sell_price <= 0:
		last_result_status = "failed"
		return {"ok": false, "status": "failed"}
	var removed: int = inventory.remove_item(item_id, amount)
	if removed != amount:
		last_result_status = "failed"
		return {"ok": false, "status": "failed"}
	gold += removed * sell_price
	last_result_status = "sold"
	return {"ok": true, "status": "sold", "gold": gold}
