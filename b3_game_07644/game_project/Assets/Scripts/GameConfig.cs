using System;
using UnityEngine;

namespace StarportWardens
{
    [Serializable]
    public class TowerConfig
    {
        public string type;
        public string display_name;
        public int cost;
        public int upgrade_cost;
        public float range;
        public float damage;
        public float fire_rate;
        public string priority;
        public float slow_factor;
        public int chain_targets;
    }

    [Serializable]
    public class GameConfig
    {
        public string config_version;
        public float fixed_timestep;
        public int max_ticks_per_frame;
        public int trace_input_fps;
        public int trace_screenshot_interval_frames;
        public int trace_alignment_tolerance_frames;
        public float enemy_path_length;
        public TowerConfig[] towers;
    }

    /// <summary>
    /// Loads gameplay tunables from Assets/Resources/Config/game_config.json.
    /// No wave table or tower number is hardcoded in C# code.
    /// </summary>
    public static class GameConfigLoader
    {
        public const string ConfigResourcePath = "Config/game_config";

        public static GameConfig Load()
        {
            TextAsset asset = Resources.Load<TextAsset>(ConfigResourcePath);
            if (asset == null)
            {
                throw new InvalidOperationException(
                    "Missing config resource: Assets/Resources/" + ConfigResourcePath + ".json");
            }

            GameConfig config = JsonUtility.FromJson<GameConfig>(asset.text);
            if (config == null || config.fixed_timestep <= 0f || config.towers == null || config.towers.Length == 0)
            {
                throw new InvalidOperationException("Invalid game_config.json: fixed_timestep and towers are required.");
            }

            return config;
        }
    }
}
