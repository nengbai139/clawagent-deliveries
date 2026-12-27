class_name QuestSystem
extends Node
##
## 任务进度：按虚构任务定义累计进度，达标后返回 quest_done 与奖励金币。
##

const QUESTS := {
	"q_first_harvest": {
		"title": "首次收获（虚构）",
		"target_item": "crop:star_wheat",
		"target_count": 3,
		"reward_gold": 20,
	},
	"q_shop_visit": {
		"title": "光顾商店（虚构）",
		"target_item": "seed:moon_carrot",
		"target_count": 1,
		"reward_gold": 15,
	},
}

var progress: Dictionary = {}
var completed: Dictionary = {}
var last_result_status: String = "idle"

func record_progress(quest_id: String, item_id: String, amount: int) -> Dictionary:
	if not QUESTS.has(quest_id):
		last_result_status = "failed"
		return {"status": "failed", "quest_id": quest_id, "progress": 0}
	var quest: Dictionary = QUESTS[quest_id]
	if item_id != String(quest["target_item"]):
		last_result_status = "failed"
		return {"status": "failed", "quest_id": quest_id, "progress": int(progress.get(quest_id, 0))}
	progress[quest_id] = int(progress.get(quest_id, 0)) + maxi(amount, 0)
	if int(progress[quest_id]) >= int(quest["target_count"]):
		completed[quest_id] = true
		last_result_status = "quest_done"
		return {
			"status": "quest_done",
			"quest_id": quest_id,
			"progress": int(progress[quest_id]),
			"reward_gold": int(quest["reward_gold"]),
		}
	last_result_status = "quest_progress"
	return {"status": "quest_progress", "quest_id": quest_id, "progress": int(progress[quest_id])}
