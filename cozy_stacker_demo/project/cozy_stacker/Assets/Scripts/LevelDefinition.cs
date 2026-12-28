using System;

namespace CozyStacker
{
    [Serializable]
    public class LevelSpec
    {
        public string levelId;
        public string sceneName;
        public int roundsDelivered;
        public int roundsAvailable;
    }

    /// <summary>
    /// 三关的唯一事实来源；与 Sim/headless_game.py 的 LEVELS 常量保持一致。
    /// 版本 0.1.2；固定 30fps；每局 90 帧。
    /// </summary>
    public static class LevelDefinition
    {
        public const string Version = "0.1.2";
        public const int Fps = 30;
        public const int FramesPerRound = 90;
        public const int TotalDeliveredFrames = 900;
        public const int TotalAvailableFrames = 1350;

        public static readonly string[] ValidLevelIds = { "Level_01", "Level_02", "Level_03" };

        public static readonly LevelSpec[] Levels =
        {
            new LevelSpec { levelId = "Level_01", sceneName = "Level_01_StackRoom", roundsDelivered = 4, roundsAvailable = 5 },
            new LevelSpec { levelId = "Level_02", sceneName = "Level_02_TowerYard", roundsDelivered = 3, roundsAvailable = 5 },
            new LevelSpec { levelId = "Level_03", sceneName = "Level_03_MoonShelf", roundsDelivered = 3, roundsAvailable = 5 },
        };

        public static bool IsValidLevelId(string levelId)
        {
            return !string.IsNullOrEmpty(levelId) && Array.IndexOf(ValidLevelIds, levelId) >= 0;
        }

        /// <summary>仅接受 Level_01～Level_03；非法值直接回退 Level_01。</summary>
        public static string NormalizeLevelId(string levelId)
        {
            return IsValidLevelId(levelId) ? levelId : "Level_01";
        }

        public static LevelSpec GetLevel(string levelId)
        {
            string normalized = NormalizeLevelId(levelId);
            return Levels[Array.IndexOf(ValidLevelIds, normalized)];
        }

        public static string GetSceneName(string levelId)
        {
            return GetLevel(levelId).sceneName;
        }

        public static int DeliveredFrames(string levelId)
        {
            return GetLevel(levelId).roundsDelivered * FramesPerRound;
        }
    }
}
