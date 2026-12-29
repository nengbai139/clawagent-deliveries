using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace StarportWardens
{
    /// <summary>
    /// HUD bindings and build/upgrade button entry points.
    /// </summary>
    public class UIManager : MonoBehaviour
    {
        public TextMeshProUGUI baseHpLabel;
        public TextMeshProUGUI waveLabel;
        public TextMeshProUGUI goldLabel;
        public TextMeshProUGUI stateLabel;
        public Button buildButton;
        public Button upgradeButton;
        public string selectedTowerType = "pulse";
        public int selectedSlot;

        private GameLoop _loop;

        public void Bind(GameLoop loop)
        {
            _loop = loop;
            if (buildButton != null)
            {
                buildButton.onClick.RemoveAllListeners();
                buildButton.onClick.AddListener(OnBuildClicked);
            }

            if (upgradeButton != null)
            {
                upgradeButton.onClick.RemoveAllListeners();
                upgradeButton.onClick.AddListener(OnUpgradeClicked);
            }

            Refresh();
        }

        public void OnBuildClicked()
        {
            if (_loop != null && _loop.towerAI.TryBuild(selectedTowerType, selectedSlot))
            {
                Refresh();
            }
        }

        public void OnUpgradeClicked()
        {
            if (_loop != null && _loop.towerAI.TryUpgrade(selectedSlot))
            {
                Refresh();
            }
        }

        public void Refresh()
        {
            if (_loop == null)
            {
                return;
            }

            if (baseHpLabel != null) baseHpLabel.text = "HP " + _loop.BaseHp;
            if (waveLabel != null) waveLabel.text = "WAVE " + _loop.CurrentWave;
            if (goldLabel != null) goldLabel.text = "GOLD " + _loop.Gold;
            if (stateLabel != null) stateLabel.text = _loop.State.ToString();
        }
    }
}
