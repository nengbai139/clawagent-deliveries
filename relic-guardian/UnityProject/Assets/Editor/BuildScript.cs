using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

namespace RelicGuardian.EditorTools
{
    /// <summary>
    /// Windows 64 位打包入口（可选兜底）：
    ///   Unity.exe -batchmode -nographics -quit -projectPath relic-guardian/UnityProject \
    ///     -executeMethod RelicGuardian.EditorTools.BuildScript.BuildWindows -logFile -
    /// 输出到 relic-guardian/Builds/RelicGuardian_win64/RelicGuardian.exe。
    /// </summary>
    public static class BuildScript
    {
        private const string ScenePath = "Assets/Scenes/Level1_5.unity";
        private const string OutputRelativeToProject = "../Builds/RelicGuardian_win64/RelicGuardian.exe";

        public static void BuildWindows()
        {
            string projectRoot = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
            if (!File.Exists(Path.Combine(projectRoot, ScenePath)))
            {
                Debug.LogError("[relic-build] missing scene: " + ScenePath);
                EditorApplication.Exit(1);
                return;
            }
            string outputPath = Path.GetFullPath(Path.Combine(Application.dataPath, OutputRelativeToProject));
            string directory = Path.GetDirectoryName(outputPath);
            if (!string.IsNullOrEmpty(directory))
            {
                Directory.CreateDirectory(directory);
            }

            BuildPlayerOptions options = new BuildPlayerOptions
            {
                scenes = new[] { ScenePath },
                locationPathName = outputPath,
                target = BuildTarget.StandaloneWindows64,
                options = BuildOptions.None
            };
            BuildReport report = BuildPipeline.BuildPlayer(options);
            if (report.summary.result != BuildResult.Succeeded)
            {
                Debug.LogError("[relic-build] build failed: " + report.summary.result);
                EditorApplication.Exit(1);
                return;
            }
            Debug.Log("[relic-build] wrote " + outputPath + " (" + report.summary.totalSize + " bytes)");
            EditorApplication.Exit(0);
        }
    }
}
