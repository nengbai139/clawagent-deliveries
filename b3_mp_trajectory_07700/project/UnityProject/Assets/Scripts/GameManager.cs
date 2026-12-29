using System;
using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
using Unity.Netcode;
using UnityEngine;

namespace B3MpTrajectory
{
    /// <summary>
    /// 大厅 → 房间 → 对局 三幕状态机（Unity 2021.3 LTS + Netcode for GameObjects 1.2.0）。
    /// 对局结束时调用 ResultLogger.WriteResult() 落盘对局结果 JSON（result_<matchId>.json）。
    /// </summary>
    public class GameManager : NetworkBehaviour
    {
        public enum MatchStage
        {
            Lobby = 0,
            Room = 1,
            Match = 2
        }

        [Header("场景配置")]
        [SerializeField] private string sceneLobbyId = "lobby";
        [SerializeField] private string sceneRoomId = "room";
        [SerializeField] private string sceneMatchId = "match";
        [SerializeField] private int framesPerScene = 150;
        [SerializeField] private int frameIntervalMs = 20;

        public MatchStage CurrentStage { get; private set; } = MatchStage.Lobby;
        public string CurrentSceneId => SceneIdOf(CurrentStage);
        public string CurrentMatchId => _matchId;
        public int FramesPerScene => framesPerScene;
        public int FrameIntervalMs => frameIntervalMs;
        public long CurrentTimestampMs => _frameNo * (long)frameIntervalMs;

        private readonly List<PlayerController> _players = new List<PlayerController>();
        private int _matchNo;
        private int _frameNo;
        private bool _finished;
        private string _matchId;
        private int _matchStartMs;

        public override void OnNetworkSpawn()
        {
            if (!IsServer) return;
            _matchNo = ReadConfiguredMatchNo();
            _matchId = $"M-{_matchNo:D4}";
            _matchStartMs = NowMs();
            _finished = false;
            EnterStage(MatchStage.Lobby);
        }

        public void RegisterPlayer(PlayerController player)
        {
            if (player == null || _players.Contains(player)) return;
            _players.Add(player);
        }

        public string SceneIdOf(MatchStage stage)
        {
            switch (stage)
            {
                case MatchStage.Lobby: return sceneLobbyId;
                case MatchStage.Room: return sceneRoomId;
                case MatchStage.Match: return sceneMatchId;
                default: return sceneMatchId;
            }
        }

        public int StageStartFrame(MatchStage stage)
        {
            return (int)stage * framesPerScene;
        }

        public void EnterStage(MatchStage stage)
        {
            CurrentStage = stage;
            _frameNo = StageStartFrame(stage);
            Debug.Log($"[{_matchId}] enter scene={CurrentSceneId} frame={_frameNo}");
        }

        private void Update()
        {
            if (!IsServer || _finished) return;
            if (_frameNo >= StageStartFrame(MatchStage.Match) + framesPerScene)
            {
                FinishMatch();
                return;
            }

            int localFrame = _frameNo - StageStartFrame(CurrentStage);
            if (localFrame >= framesPerScene)
            {
                if (CurrentStage == MatchStage.Lobby) EnterStage(MatchStage.Room);
                else if (CurrentStage == MatchStage.Room) EnterStage(MatchStage.Match);
            }

            long timestampMs = _frameNo * (long)frameIntervalMs;
            foreach (PlayerController player in _players)
            {
                player.RecordFrame(_matchId, _frameNo, timestampMs, CurrentSceneId);
            }
            _frameNo++;
        }

        private void FinishMatch()
        {
            _finished = true;
            string version = CurrentVersionFromHistory();
            var outcome = ScoreBoard.Compute(_players);
            ResultLogger.WriteResult(
                _matchId,
                outcome.WinnerPlayerId,
                outcome.WinnerClientId,
                outcome.WinnerScore,
                framesPerScene * 3 * frameIntervalMs,
                version);
            Debug.Log($"[{_matchId}] match finished winner={outcome.WinnerPlayerId}");
        }

        private string CurrentVersionFromHistory()
        {
            string metaDir = Path.Combine(Application.dataPath, "..", "..", "..", "meta");
            string historyPath = Path.Combine(metaDir, "version_history.md");
            string text = File.ReadAllText(historyPath);
            MatchCollection matches = Regex.Matches(text, @"\|\s*(v\d+(?:\.\d+)*)\s*\|");
            if (matches.Count == 0)
                throw new InvalidOperationException("version_history.md has no version entry");
            return matches[matches.Count - 1].Groups[1].Value;
        }

        private static int ReadConfiguredMatchNo()
        {
            string raw = Environment.GetEnvironmentVariable("B3_MATCH_NO");
            return int.TryParse(raw, out int value) && value > 0 ? value : 1;
        }

        private static int NowMs()
        {
            return Environment.TickCount;
        }
    }
}
