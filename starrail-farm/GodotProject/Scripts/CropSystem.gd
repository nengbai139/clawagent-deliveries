class_name CropSystem
extends Node
##
## 作物生长状态机：由 SeedData.gd 的虚构种子驱动，状态 =
## planted -> growing -> harvested / failed。
##

signal crop_status_changed(plot_index: int, status: String)

const STATUS_PLANTED := "planted"
const STATUS_GROWING := "growing"
const STATUS_HARVESTED := "harvested"
const STATUS_FAILED := "failed"
const WATER_LIMIT_SECONDS := 30.0

var plots: Dictionary = {}
var crop_count: int = 0
var last_result_status: String = "idle"

func plant(plot_index: int, seed_id: String, seed_data: Node) -> String:
	if plots.has(plot_index) or seed_id.strip_edges() == "":
		last_result_status = STATUS_FAILED
		return STATUS_FAILED
	var plot: Dictionary = seed_data.make_plot_state(seed_id)
	if plot.is_empty():
		last_result_status = STATUS_FAILED
		return STATUS_FAILED
	plots[plot_index] = plot
	crop_count += 1
	last_result_status = STATUS_PLANTED
	emit_signal("crop_status_changed", plot_index, STATUS_PLANTED)
	return STATUS_PLANTED

func advance(delta: float, water_ok: bool = true) -> Dictionary:
	var changed: Dictionary = {}
	for plot_index in plots.keys():
		var plot: Dictionary = plots[plot_index]
		plot["elapsed"] = float(plot["elapsed"]) + maxf(delta, 0.0)
		if not water_ok and float(plot["elapsed"]) > WATER_LIMIT_SECONDS:
			plot["status"] = STATUS_FAILED
			last_result_status = STATUS_FAILED
		elif float(plot["elapsed"]) >= float(plot["grow_seconds"]):
			plot["status"] = STATUS_HARVESTED
			last_result_status = STATUS_HARVESTED
		elif float(plot["elapsed"]) > 0.0:
			plot["status"] = STATUS_GROWING
			last_result_status = STATUS_GROWING
		else:
			plot["status"] = STATUS_PLANTED
		changed[plot_index] = plot["status"]
		emit_signal("crop_status_changed", int(plot_index), String(plot["status"]))
	return changed

func harvest(plot_index: int, seed_data: Node) -> Dictionary:
	if not plots.has(plot_index):
		last_result_status = STATUS_FAILED
		return {"status": STATUS_FAILED, "seed_id": "", "amount": 0}
	var plot: Dictionary = plots[plot_index]
	if String(plot["status"]) != STATUS_HARVESTED:
		last_result_status = STATUS_FAILED
		return {"status": STATUS_FAILED, "seed_id": String(plot["seed_id"]), "amount": 0}
	var def: Dictionary = seed_data.get_seed(String(plot["seed_id"]))
	var amount: int = int(def.get("yield", 0))
	plots.erase(plot_index)
	crop_count = maxi(crop_count - 1, 0)
	last_result_status = STATUS_HARVESTED
	emit_signal("crop_status_changed", plot_index, STATUS_HARVESTED)
	return {"status": STATUS_HARVESTED, "seed_id": String(plot["seed_id"]), "amount": amount}
