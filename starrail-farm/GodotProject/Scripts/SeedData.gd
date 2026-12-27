class_name SeedData
extends Node
##
## 虚构种子数据源：不读外部文件、不联网，全部内容在内存中定义。
## 字段：name / grow_seconds / yield / buy_price / sell_price
##

const SEEDS := {
	"star_wheat": {
		"name": "星麦（虚构）",
		"grow_seconds": 6.0,
		"yield": 3,
		"buy_price": 12,
		"sell_price": 9,
	},
	"moon_carrot": {
		"name": "月萝卜（虚构）",
		"grow_seconds": 8.0,
		"yield": 2,
		"buy_price": 20,
		"sell_price": 16,
	},
	"nebula_berry": {
		"name": "星云莓（虚构）",
		"grow_seconds": 10.0,
		"yield": 4,
		"buy_price": 36,
		"sell_price": 24,
	},
}

func seed_ids() -> Array:
	return SEEDS.keys()

func get_seed(seed_id: String) -> Dictionary:
	return SEEDS.get(seed_id, {})

func make_plot_state(seed_id: String) -> Dictionary:
	var def: Dictionary = get_seed(seed_id)
	if def.is_empty():
		return {}
	return {
		"seed_id": seed_id,
		"elapsed": 0.0,
		"grow_seconds": float(def["grow_seconds"]),
		"status": "planted",
	}
