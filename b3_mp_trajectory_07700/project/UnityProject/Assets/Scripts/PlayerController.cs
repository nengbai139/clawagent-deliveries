using System;
using System.Globalization;
using System.IO;
using System.Text;
using Unity.Netcode;
using UnityEngine;

namespace B3MpTrajectory
{
    /// <summary>
    /// 输入采集与帧写入。Update() 每帧追加 frame_log.csv，
    /// OnInputEvent() 按事件追加 input_log.csv，共用毫秒时间戳。
    /// </summary>
    public class PlayerController : NetworkBehaviour
    {
        [SerializeField] private string playerId = "player-1";
        [SerializeField] private int baseClientId = 1000;

        private GameManager _gameManager;
        private StreamWriter _frameWriter;
        private StreamWriter _inputWriter;
        private int _lastFrameNo = -1;

        public string PlayerId => playerId;
        public int VirtualClientId => baseClientId + (_matchNo * 10) + playerIndex;
        public int Score { get; private set; }
        public string AnimState { get; private set; } = "idle";

        private int _matchNo = 1;
        private int playerIndex = 1;

        public void Initialize(GameManager manager, string id, int index, int matchNo)
        {
            _gameManager = manager;
            playerId = id;
            playerIndex = index;
            _matchNo = matchNo;
            Score = 0;
            OpenWriters();
            _gameManager.RegisterPlayer(this);
        }

        public void RecordFrame(string matchId, int frameNo, long timestampMs, string sceneId)
        {
            if (_frameWriter == null) OpenWriters();
            if (_lastFrameNo == frameNo) return;
            _lastFrameNo = frameNo;
            string posX = transform.position.x.ToString("0.00", CultureInfo.InvariantCulture);
            string posY = transform.position.y.ToString("0.00", CultureInfo.InvariantCulture);
            _frameWriter.WriteLine(
                $"{matchId},{frameNo},{timestampMs},{sceneId},{playerId},{VirtualClientId},{posX},{posY},{AnimState}");
            AnimState = "idle";
        }

        public void OnInputEvent(long timestampMs, string key, string eventType)
        {
            AnimState = "run";
            if (_inputWriter == null) OpenWriters();
            string matchId = _gameManager != null ? _gameManager.CurrentMatchId : "M-0001";
            string sceneId = _gameManager != null ? _gameManager.CurrentSceneId : "lobby";
            _inputWriter.WriteLine(
                $"{matchId},{timestampMs},{sceneId},{playerId},{VirtualClientId},{key},{eventType}");
            _inputWriter.Flush();
        }

        private void Update()
        {
            if (!IsOwner || _gameManager == null) return;

            if (Input.GetKeyDown(KeyCode.W))
                OnInputEvent(CurrentTimestampMs(), "W", "key_down");
            if (Input.GetKeyUp(KeyCode.W))
                OnInputEvent(CurrentTimestampMs(), "W", "key_up");
            if (Input.GetKeyDown(KeyCode.Space))
                OnInputEvent(CurrentTimestampMs(), "SPACE", "key_down");
            if (Input.GetKeyUp(KeyCode.Space))
                OnInputEvent(CurrentTimestampMs(), "SPACE", "key_up");
        }

        private long CurrentTimestampMs()
        {
            return _gameManager != null ? _gameManager.CurrentTimestampMs : 0;
        }

        private void OpenWriters()
        {
            string trajectoryDir = Path.Combine(Application.dataPath, "..", "..", "..", "trajectory");
            Directory.CreateDirectory(trajectoryDir);
            _frameWriter = new StreamWriter(
                Path.Combine(trajectoryDir, "frame_log.csv"), append: true, Encoding.UTF8);
            _inputWriter = new StreamWriter(
                Path.Combine(trajectoryDir, "input_log.csv"), append: true, Encoding.UTF8);
        }

        private void OnDestroy()
        {
            _frameWriter?.Flush();
            _frameWriter?.Dispose();
            _inputWriter?.Flush();
            _inputWriter?.Dispose();
        }
    }
}
