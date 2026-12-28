#if UNITY_EDITOR
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace CozyStacker.EditorTools
{
    /// <summary>
    /// Unity 菜单 CozyStacker/Build Level Scenes：生成 Level_01~Level_03 三个场景并加入 Build Settings。
    /// </summary>
    public static class CozyStackerSceneBuilder
    {
        private const string ScenesDir = "Assets/Scenes";

        [MenuItem("CozyStacker/Build Level Scenes")]
        public static void BuildLevelScenes()
        {
            Directory.CreateDirectory(ScenesDir);
            var buildScenes = new EditorBuildSettingsScene[LevelDefinition.Levels.Length];

            for (int i = 0; i < LevelDefinition.Levels.Length; i++)
            {
                LevelSpec spec = LevelDefinition.Levels[i];
                var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

                var cameraGo = new GameObject("Main Camera");
                cameraGo.tag = "MainCamera";
                cameraGo.AddComponent<Camera>();
                cameraGo.AddComponent<AudioListener>();
                cameraGo.transform.position = new Vector3(0f, 1f, -10f);

                var managerGo = new GameObject("GameManager");
                managerGo.AddComponent<TrajectoryRecorder>();
                var manager = managerGo.AddComponent<GameManager>();
                manager.version = LevelDefinition.Version;
                manager.currentLevelId = spec.levelId;
                manager.currentSceneName = spec.sceneName;

                string scenePath = $"{ScenesDir}/{spec.levelId}.unity";
                EditorSceneManager.SaveScene(scene, scenePath);
                buildScenes[i] = new EditorBuildSettingsScene(scenePath, true);
            }

            EditorBuildSettings.scenes = buildScenes;
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            Debug.Log($"[CozyStacker] Built {buildScenes.Length} level scenes (version {LevelDefinition.Version})");
        }
    }
}
#endif
