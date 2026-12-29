using System;
using System.IO;
using UnityEngine;

namespace StarportWardens
{
    [Serializable]
    public class SaveState
    {
        public string version;
        public string levelId;
        public int baseHp;
        public int gold;
        public int currentWave;
        public int enemiesDefeated;
        public float elapsed;
    }

    /// <summary>
    /// Writes a JSON save under Application.persistentDataPath and restores
    /// the matching level state.
    /// </summary>
    public class SaveLoad : MonoBehaviour
    {
        public string SaveFileName(string levelId)
        {
            return "save_" + levelId + ".json";
        }

        public string SavePath(string levelId)
        {
            return Path.Combine(Application.persistentDataPath, SaveFileName(levelId));
        }

        public void Save(GameLoop loop)
        {
            if (loop == null || loop.Level == null)
            {
                return;
            }

            SaveState state = new SaveState
            {
                version = loop.Level.version,
                levelId = loop.Level.level_id,
                baseHp = loop.BaseHp,
                gold = loop.Gold,
                currentWave = loop.CurrentWave,
                enemiesDefeated = loop.EnemiesDefeated,
                elapsed = loop.Elapsed
            };
            File.WriteAllText(SavePath(state.levelId), JsonUtility.ToJson(state, true));
        }

        public bool LoadInto(GameLoop loop, string levelId)
        {
            string path = SavePath(levelId);
            if (loop == null || !File.Exists(path))
            {
                return false;
            }

            SaveState state = JsonUtility.FromJson<SaveState>(File.ReadAllText(path));
            if (state == null || state.levelId != levelId)
            {
                return false;
            }

            loop.StartLevel(state.levelId);
            loop.RestoreProgress(state.baseHp, state.gold, state.currentWave, state.enemiesDefeated, state.elapsed);
            return true;
        }
    }
}
