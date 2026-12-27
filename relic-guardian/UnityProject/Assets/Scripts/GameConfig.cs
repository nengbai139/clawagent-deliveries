using System;
using System.Collections.Generic;
using UnityEngine;

namespace RelicGuardian
{
    /// <summary>玩家可调参数（来自 Assets/Resources/game_config.json → player）。</summary>
    [Serializable]
    public class PlayerSettings
    {
        public float moveSpeed;
        public float jumpForce;
        public float groundCheckDistance;
        public float maxFallSpeed;
    }

    /// <summary>全局玩法参数（来自 game_config.json → gameplay）。</summary>
    [Serializable]
    public class GameplaySettings
    {
        public float pickupRadius;
        public float deathY;
        public float cameraOrthographicSize;
        public float cameraFollowLerp;
    }

    /// <summary>轨迹录制参数（来自 game_config.json → recording）。</summary>
    [Serializable]
    public class RecordingSettings
    {
        public string trajectoryDir;
        public int flushEveryRows;
        public int maxSessionFiles;
    }

    /// <summary>矩形几何定义（平台 / 陷阱）。</summary>
    [Serializable]
    public class RectDef
    {
        public float x;
        public float y;
        public float width;
        public float height;
    }

    /// <summary>点位定义（遗物 / 出生点）。</summary>
    [Serializable]
    public class PointDef
    {
        public float x;
        public float y;
    }

    /// <summary>单个关卡定义（来自 game_config.json → levels[]）。</summary>
    [Serializable]
    public class LevelDefinition
    {
        public string id;
        public string displayName;
        public int relicTarget;
        public float timeLimitSeconds;
        public float startX;
        public float startY;
        public RectDef[] platforms;
        public PointDef[] relics;
        public RectDef[] hazards;
    }

    /// <summary>game_config.json 的根对象。</summary>
    [Serializable]
    public class GameConfigData
    {
        public string version;
        public PlayerSettings player;
        public GameplaySettings gameplay;
        public RecordingSettings recording;
        public LevelDefinition[] levels;
    }

    /// <summary>
    /// 参数载体：所有玩法数值从 Resources/game_config.json 读取，
    /// 代码里不写死数值；改 JSON 后 Unity 自动重导入，重新进入 Play 即生效。
    /// 回滚值见 relic-guardian/README.md「参数与配置」。
    /// </summary>
    public static class GameConfig
    {
        public const string ResourcePath = "game_config";

        private static GameConfigData _current;

        public static GameConfigData Current
        {
            get
            {
                if (_current == null)
                {
                    _current = LoadAndValidate();
                }
                return _current;
            }
        }

        /// <summary>清空缓存，下次访问重新读取 JSON（Editor 修改配置后可调用）。</summary>
        public static void Reload()
        {
            _current = null;
        }

        private static GameConfigData LoadAndValidate()
        {
            TextAsset asset = Resources.Load<TextAsset>(ResourcePath);
            if (asset == null)
            {
                throw new InvalidOperationException(
                    "Missing Resources/" + ResourcePath + ".json; restore it before entering Play mode.");
            }

            GameConfigData data = JsonUtility.FromJson<GameConfigData>(asset.text);
            Validate(data);
            return data;
        }

        public static bool Validate(GameConfigData data)
        {
            if (data == null)
            {
                throw new InvalidOperationException("game_config.json parsed to null.");
            }
            if (string.IsNullOrWhiteSpace(data.version))
            {
                throw new InvalidOperationException("game_config.version is required.");
            }
            if (data.player == null)
            {
                throw new InvalidOperationException("game_config.player is required.");
            }
            if (data.player.moveSpeed <= 0f || data.player.jumpForce <= 0f
                || data.player.groundCheckDistance <= 0f || data.player.maxFallSpeed <= 0f)
            {
                throw new InvalidOperationException("game_config.player values must all be > 0.");
            }
            if (data.gameplay == null || data.gameplay.pickupRadius <= 0f
                || data.gameplay.cameraOrthographicSize <= 0f
                || data.gameplay.cameraFollowLerp <= 0f || data.gameplay.cameraFollowLerp > 1f)
            {
                throw new InvalidOperationException("game_config.gameplay is invalid.");
            }
            if (data.recording == null || string.IsNullOrWhiteSpace(data.recording.trajectoryDir)
                || data.recording.flushEveryRows <= 0 || data.recording.maxSessionFiles <= 0)
            {
                throw new InvalidOperationException("game_config.recording is invalid.");
            }
            if (data.levels == null || data.levels.Length == 0)
            {
                throw new InvalidOperationException("game_config.levels must not be empty.");
            }

            HashSet<string> seen = new HashSet<string>();
            foreach (LevelDefinition level in data.levels)
            {
                ValidateLevel(level, seen);
            }
            return true;
        }

        private static void ValidateLevel(LevelDefinition level, HashSet<string> seen)
        {
            if (level == null || string.IsNullOrWhiteSpace(level.id))
            {
                throw new InvalidOperationException("Every level needs a non-empty id.");
            }
            if (!seen.Add(level.id))
            {
                throw new InvalidOperationException("Duplicate level id: " + level.id);
            }
            if (level.relicTarget <= 0 || level.timeLimitSeconds <= 0f)
            {
                throw new InvalidOperationException("Level " + level.id + " has non-positive target/limit.");
            }
            if (level.relics == null || level.relics.Length != level.relicTarget)
            {
                throw new InvalidOperationException("Level " + level.id + " relics count must equal relicTarget.");
            }
            if (level.platforms == null || level.platforms.Length == 0)
            {
                throw new InvalidOperationException("Level " + level.id + " needs at least one platform.");
            }
            foreach (RectDef platform in level.platforms)
            {
                if (platform == null || platform.width <= 0f || platform.height <= 0f)
                {
                    throw new InvalidOperationException("Level " + level.id + " has an invalid platform.");
                }
            }
            if (level.hazards != null)
            {
                foreach (RectDef hazard in level.hazards)
                {
                    if (hazard == null || hazard.width <= 0f || hazard.height <= 0f)
                    {
                        throw new InvalidOperationException("Level " + level.id + " has an invalid hazard.");
                    }
                }
            }
        }
    }
}
