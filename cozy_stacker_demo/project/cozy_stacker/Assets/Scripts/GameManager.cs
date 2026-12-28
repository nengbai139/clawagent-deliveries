using UnityEngine;
using UnityEngine.SceneManagement;

namespace CozyStacker
{
    /// <summary>
    /// 控制三关加载、版本标识、场景切换与操作事件流。
    /// 版本标识：LevelDefinition.Version（当前 0.1.2）。
    /// 非法 level_id 一律回退 Level_01（见 LevelDefinition.NormalizeLevelId）。
    /// </summary>
    public class GameManager : MonoBehaviour
    {
        public static GameManager Instance { get; private set; }

        public const string BuildVersion = LevelDefinition.Version;
        public string version = BuildVersion;
        public string currentLevelId = "Level_01";
        public string currentSceneName = "Level_01_StackRoom";
        public bool isPlaying;
        public int frameInLevel;
        public int dropCount;

        private TrajectoryRecorder recorder;

        private void Awake()
        {
            Instance = this;
            recorder = GetComponent<TrajectoryRecorder>();
        }

        private void Start()
        {
            LoadLevel(currentLevelId);
        }

        /// <summary>加载指定关卡；不允许的 level_id 回退到 Level_01。</summary>
        public void LoadLevel(string requestedLevelId)
        {
            string levelId = LevelDefinition.NormalizeLevelId(requestedLevelId);
            LevelSpec spec = LevelDefinition.GetLevel(levelId);

            currentLevelId = levelId;
            currentSceneName = spec.sceneName;
            frameInLevel = 0;
            dropCount = 0;
            isPlaying = true;

            if (recorder != null)
            {
                recorder.BeginLevel(BuildVersion, currentLevelId, currentSceneName);
            }

            // 编辑器/真机运行时切到对应场景；无头参考运行时不需要。
            if (Application.isPlaying && SceneManager.GetActiveScene().name != currentSceneName)
            {
                SceneManager.LoadScene(currentSceneName);
            }
        }

        /// <summary>每次 action 变更写入轨迹事件流（CSV 行）。</summary>
        public void OnActionChanged(string action)
        {
            if (!isPlaying)
            {
                return;
            }
            string result;
            if (action == "drop")
            {
                result = EvaluateDrop();
                dropCount++;
            }
            else
            {
                result = "pending";
            }

            if (recorder != null)
            {
                recorder.RecordFrame(currentLevelId, currentSceneName, action, result);
            }
            frameInLevel++;
        }

        /// <summary>确定性判定，与 Sim/headless_game.py::drop_result 一致。</summary>
        private string EvaluateDrop()
        {
            int levelIndex = System.Array.IndexOf(LevelDefinition.ValidLevelIds, currentLevelId);
            int dropIndex = dropCount;
            if (levelIndex == 0)
            {
                return dropIndex % 5 == 4 ? "fail" : "success";
            }
            if (levelIndex == 1)
            {
                return dropIndex % 2 == 0 ? "success" : "fail";
            }
            return dropIndex % 3 == 2 ? "fail" : "success";
        }
    }
}
