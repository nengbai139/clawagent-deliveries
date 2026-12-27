class_name GameState
extends Node
##
## 顶层游戏状态：装配虚构种子、背包、作物、商店、任务与轨迹录制器；
## 支持 `-- --smoke-test` 无头自检（验证脚本用）。
##

signal scene_changed(scene_name: String)

const SCENES := {
	"Main": "res://Scenes/Main.tscn",
	"Farm": "res://Scenes/Farm.tscn",
	"Shop": "res://Scenes/Shop.tscn",
	"Quest": "res://Scenes/Quest.tscn",
	"HUD": "res://Scenes/HUD.tscn",
}

const SeedDataScript := preload("res://Scripts/SeedData.gd")
const InventoryScript := preload("res://Scripts/Inventory.gd")
const CropSystemScript := preload("res://Scripts/CropSystem.gd")
const ShopSystemScript := preload("res://Scripts/ShopSystem.gd")
const QuestSystemScript := preload("res://Scripts/QuestSystem.gd")
const TrajectoryRecorderScript := preload("res://Scripts/TrajectoryRecorder.gd")

var seed_data: Node
var inventory: RefCounted
var crops: Node
var shop: Node
var quests: Node
var recorder: Node

func _ready() -> void:
	seed_data = SeedDataScript.new()
	seed_data.name = "SeedData"
	add_child(seed_data)

	inventory = InventoryScript.new()

	crops = CropSystemScript.new()
	crops.name = "CropSystem"
	add_child(crops)

	shop = ShopSystemScript.new()
	shop.name = "ShopSystem"
	add_child(shop)

	quests = QuestSystemScript.new()
	quests.name = "QuestSystem"
	add_child(quests)

	recorder = TrajectoryRecorderScript.new()
	recorder.name = "TrajectoryRecorder"
	add_child(recorder)

	print("STARRAIL_FARM_READY scenes=%d seeds=%d scripts=8" % [SCENES.size(), seed_data.seed_ids().size()])
	if OS.get_cmdline_user_args().has("--smoke-test"):
		run_smoke_test()

func switch_scene(scene_name: String) -> String:
	if not SCENES.has(scene_name):
		return "unknown_scene"
	recorder.set_result_status("scene_" + scene_name.to_lower())
	emit_signal("scene_changed", scene_name)
	return scene_name

func run_smoke_test() -> void:
	var failed: Array = []

	# 1. 种子数据：3 个虚构种子，不依赖外部文件/网络
	if seed_data.seed_ids().size() != 3:
		failed.append("seed_count")

	# 2. 作物状态机：planted -> growing -> harvested，再收获
	if crops.plant(0, "star_wheat", seed_data) != "planted":
		failed.append("crop_plant")
	crops.advance(3.0, true)
	if crops.last_result_status != "growing":
		failed.append("crop_growing")
	crops.advance(4.0, true)
	if crops.last_result_status != "harvested":
		failed.append("crop_ready")
	var harvest: Dictionary = crops.harvest(0, seed_data)
	if String(harvest.get("status", "")) != "harvested":
		failed.append("crop_harvest")

	# 3. 背包：收获入包、售出扣库存
	var amount: int = int(harvest.get("amount", 0))
	if inventory.add_item("crop:star_wheat", amount) != 3:
		failed.append("inventory_add")
	if inventory.remove_item("crop:star_wheat", 3) != 3:
		failed.append("inventory_remove")

	# 4. 商店：买入种子、卖出作物
	var buy: Dictionary = shop.buy_seed("star_wheat", seed_data, inventory)
	if not bool(buy.get("ok", false)):
		failed.append("shop_buy")
	var sell: Dictionary = shop.sell_crop("seed:star_wheat", 1, 9, inventory)
	if not bool(sell.get("ok", false)):
		failed.append("shop_sell")

	# 5. 任务：进度达标返回 quest_done
	var quest: Dictionary = quests.record_progress("q_first_harvest", "crop:star_wheat", 3)
	if String(quest.get("status", "")) != "quest_done":
		failed.append("quest_done")

	# 6. 场景：除当前 Main 外的 4 个场景都能加载并实例化
	var loaded_scenes := 0
	for scene_name in ["Farm", "Shop", "Quest", "HUD"]:
		var packed = load(String(SCENES[scene_name]))
		if packed == null:
			failed.append("scene_" + scene_name)
			continue
		var instance = packed.instantiate()
		if instance == null:
			failed.append("scene_inst_" + scene_name)
			continue
		loaded_scenes += 1
		instance.free()
	if loaded_scenes != 4:
		failed.append("loaded_scenes")

	# 7. 轨迹录制器：空字段保护 + 合法行写入
	var session_path: String = recorder.start_session("smoke_runtime")
	if session_path == "":
		failed.append("recorder_open")
	recorder.current_action = ""
	if recorder.record_sample() or not recorder.last_write_failed:
		failed.append("recorder_empty_guard")
	recorder.set_action("harvest")
	recorder.set_result_status("harvested")
	if not recorder.record_sample() or recorder.last_write_failed:
		failed.append("recorder_write")
	recorder.stop_session()

	if failed.is_empty():
		print("SMOKE_OK checks=7 scenes=5 scripts=8 gold=%d" % shop.gold)
		get_tree().quit(0)
	else:
		print("SMOKE_FAIL %s" % ",".join(failed))
		get_tree().quit(1)
