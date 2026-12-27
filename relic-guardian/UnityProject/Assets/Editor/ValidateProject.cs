using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace RelicGuardian.EditorTools
{
    /// <summary>
    /// Unity 侧校验入口（由 scripts/validate_deliverables.py --unity-path 以 batchmode 调用）：
    ///   Unity.exe -batchmode -nographics -quit -projectPath relic-guardian/UnityProject \
    ///     -executeMethod RelicGuardian.EditorTools.ValidateProject.Run -logFile -
    /// 同时完成脚本编译、场景打开、配置/素材/组件存在性检查，并写出报告 JSON。
    /// </summary>
    public static class ValidateProject
    {
        private const string ScenePath = "Assets/Scenes/Level1_5.unity";
        private const string SpritesDir = "Assets/Sprites/";
        private const string AudioDir = "Assets/Audio/";
        private const string ReportRelativeToAssets = "../Temp/relic_validate_report.json";

        private static readonly string[] SpriteFiles =
        {
            "player.png", "tile_ground.png", "relic.png", "hazard.png", "background.png"
        };

        private static readonly string[] AudioFiles =
        {
            "jump.wav", "collect.wav", "hit.wav"
        };

        private static readonly string[] SceneRoots =
        {
            "Level1", "Level2", "Level3", "Level4", "Level5"
        };

        public static void Run()
        {
            List<string> failures = new List<string>();
            try
            {
                CheckProject(failures);
            }
            catch (Exception exception)
            {
                failures.Add("exception: " + exception.GetType().Name + ": " + exception.Message);
            }

            WriteReport(failures);
            if (failures.Count > 0)
            {
                foreach (string failure in failures)
                {
                    Debug.LogError("[relic-validate] " + failure);
                }
                EditorApplication.Exit(1);
                return;
            }
            Debug.Log("[relic-validate] all checks passed");
            EditorApplication.Exit(0);
        }

        private static string ProjectRoot()
        {
            return Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
        }

        private static void CheckProject(List<string> failures)
        {
            string sceneFullPath = Path.Combine(ProjectRoot(), ScenePath);
            if (!File.Exists(sceneFullPath))
            {
                failures.Add("missing scene " + ScenePath);
                return;
            }
            EditorSceneManager.OpenScene(sceneFullPath, OpenSceneMode.Single);

            HashSet<string> rootNames = new HashSet<string>();
            foreach (GameObject root in EditorSceneManager.GetActiveScene().GetRootGameObjects())
            {
                rootNames.Add(root.name);
            }
            foreach (string expected in SceneRoots)
            {
                if (!rootNames.Contains(expected))
                {
                    failures.Add("scene missing level root: " + expected);
                }
            }

            if (UnityEngine.Object.FindObjectOfType<LevelManager>() == null)
            {
                failures.Add("LevelManager component not found in scene");
            }
            if (UnityEngine.Object.FindObjectOfType<TrajectoryRecorder>() == null)
            {
                failures.Add("TrajectoryRecorder component not found in scene");
            }

            GameConfigData config = GameConfig.Current;
            if (config.levels == null || config.levels.Length < SceneRoots.Length)
            {
                failures.Add("game_config levels fewer than scene roots");
            }

            foreach (string spriteFile in SpriteFiles)
            {
                Sprite sprite = AssetDatabase.LoadAssetAtPath<Sprite>(SpritesDir + spriteFile);
                if (sprite == null)
                {
                    failures.Add("sprite not importable: " + SpritesDir + spriteFile);
                }
            }
            foreach (string audioFile in AudioFiles)
            {
                AudioClip clip = AssetDatabase.LoadAssetAtPath<AudioClip>(AudioDir + audioFile);
                if (clip == null)
                {
                    failures.Add("audio not importable: " + AudioDir + audioFile);
                }
            }
        }

        private static void WriteReport(List<string> failures)
        {
            string reportPath = Path.GetFullPath(Path.Combine(Application.dataPath, ReportRelativeToAssets));
            string directory = Path.GetDirectoryName(reportPath);
            if (!string.IsNullOrEmpty(directory))
            {
                Directory.CreateDirectory(directory);
            }
            StringBuilder builder = new StringBuilder();
            builder.Append("{\n");
            builder.Append("  \"ok\": ").Append(failures.Count == 0 ? "true" : "false").Append(",\n");
            builder.Append("  \"unity_version\": \"").Append(Escape(Application.unityVersion)).Append("\",\n");
            builder.Append("  \"scene\": \"").Append(Escape(ScenePath)).Append("\",\n");
            builder.Append("  \"failure_count\": ").Append(failures.Count).Append(",\n");
            builder.Append("  \"failures\": [");
            for (int i = 0; i < failures.Count; i++)
            {
                if (i > 0)
                {
                    builder.Append(", ");
                }
                builder.Append("\"").Append(Escape(failures[i])).Append("\"");
            }
            builder.Append("]\n}\n");
            File.WriteAllText(reportPath, builder.ToString(), new UTF8Encoding(false));
        }

        private static string Escape(string value)
        {
            if (value == null)
            {
                return string.Empty;
            }
            return value.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\n", " ");
        }
    }
}
