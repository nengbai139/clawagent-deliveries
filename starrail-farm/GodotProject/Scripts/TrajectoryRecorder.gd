class_name TrajectoryRecorder
extends Node
##
## 游玩轨迹录制器（验收标准 2 的关键实现）：
##   - _process 中按固定间隔采样；
##   - 每行四列：timestamp, frame, action, result_status；
##   - 写入前校验四列非空且 result_status 合法；任一不合法则跳过该帧并置
##     last_write_failed = true；
##   - FileAccess 追加模式写入（已有文件 seek_end 续写），文件头固定。
##

const SAMPLE_INTERVAL_SECONDS := 0.5
const HEADER := "timestamp,frame,action,result_status"
const ALLOWED_RESULT_STATUS := [
	"idle", "planted", "growing", "harvested", "failed",
	"bought", "sold", "quest_progress", "quest_done",
	"scene_main", "scene_farm", "scene_shop", "scene_quest", "scene_hud",
]

var sample_interval_seconds: float = SAMPLE_INTERVAL_SECONDS
var recording_enabled: bool = false
var current_action: String = "idle"
var result_status: String = "idle"
var last_write_failed: bool = false
var last_write_error: String = ""
var _elapsed_since_last_sample: float = 0.0
var _session_path: String = ""
var _file: FileAccess = null

func set_action(action: String) -> void:
	var cleaned := action.strip_edges()
	if cleaned != "":
		current_action = cleaned

func set_result_status(status: String) -> void:
	var cleaned := status.strip_edges()
	if cleaned != "":
		result_status = cleaned

func start_session(session_name: String, output_dir: String = "user://trajectories") -> String:
	var safe_name := session_name.strip_edges()
	if safe_name == "":
		last_write_failed = true
		last_write_error = "empty_session_name"
		return ""
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(output_dir))
	_session_path = output_dir.path_join(safe_name + ".csv")
	if FileAccess.file_exists(_session_path):
		# 追加模式：已有文件从末尾续写；仅在为空时补文件头。
		_file = FileAccess.open(_session_path, FileAccess.READ_WRITE)
		if _file == null:
			last_write_failed = true
			last_write_error = "open_failed"
			return ""
		_file.seek_end()
		if _file.get_length() == 0:
			_file.store_line(HEADER)
	else:
		_file = FileAccess.open(_session_path, FileAccess.WRITE)
		if _file == null:
			last_write_failed = true
			last_write_error = "open_failed"
			return ""
		_file.store_line(HEADER)
	_file.flush()
	recording_enabled = true
	_elapsed_since_last_sample = 0.0
	last_write_failed = false
	last_write_error = ""
	return _session_path

func stop_session() -> void:
	recording_enabled = false
	if _file != null:
		_file.close()
		_file = null

func _process(delta: float) -> void:
	if not recording_enabled:
		return
	_elapsed_since_last_sample += delta
	if _elapsed_since_last_sample >= sample_interval_seconds:
		_elapsed_since_last_sample = 0.0
		record_sample()

func record_sample() -> bool:
	var timestamp := "%.3f" % (float(Time.get_ticks_msec()) / 1000.0)
	var frame := str(Engine.get_process_frames())
	var action := current_action.strip_edges()
	var status := result_status.strip_edges()
	if timestamp == "" or frame == "" or action == "" or status == "":
		last_write_failed = true
		last_write_error = "empty_field"
		return false
	if not ALLOWED_RESULT_STATUS.has(status):
		last_write_failed = true
		last_write_error = "unknown_result_status"
		return false
	if _file == null:
		last_write_failed = true
		last_write_error = "no_open_session"
		return false
	_file.store_line(",".join([timestamp, frame, action, status]))
	_file.flush()
	last_write_failed = false
	last_write_error = ""
	return true
