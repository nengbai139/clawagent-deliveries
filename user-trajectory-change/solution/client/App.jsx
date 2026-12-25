import React, { useCallback, useEffect, useState } from "react";
import { fetchRule, fetchTrajectory, updateRule } from "./api.js";
import TrajectoryList from "./TrajectoryList.jsx";

const TRAJECTORY_IDS = ["traj-001", "traj-002", "traj-003"];
const DEFAULT_TRAJECTORY_ID = "traj-001";

export default function App() {
  const [trajectoryId, setTrajectoryId] = useState(DEFAULT_TRAJECTORY_ID);
  const [trajectory, setTrajectory] = useState(null);
  const [rule, setRule] = useState({ truncate: 30, mask: 0 });
  const [truncateInput, setTruncateInput] = useState("30");
  const [maskInput, setMaskInput] = useState(false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const loadTrajectory = useCallback(async (id) => {
    try {
      const data = await fetchTrajectory(id);
      setTrajectory(data);
      setError("");
    } catch (err) {
      setTrajectory(null);
      setError(err.message || "加载失败");
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.all([fetchRule(), fetchTrajectory(trajectoryId)])
      .then(([ruleData, trajectoryData]) => {
        if (cancelled) return;
        setRule(ruleData);
        setTruncateInput(String(ruleData.truncate));
        setMaskInput(ruleData.mask === 1);
        setTrajectory(trajectoryData);
        setError("");
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || "加载失败");
      });
    return () => {
      cancelled = true;
    };
  }, [trajectoryId]);

  async function handleSaveRule(event) {
    event.preventDefault();
    setSaving(true);
    try {
      const nextRule = await updateRule({
        truncate: Number(truncateInput),
        mask: maskInput ? 1 : 0,
      });
      setRule(nextRule);
      setTruncateInput(String(nextRule.truncate));
      setMaskInput(nextRule.mask === 1);
      await loadTrajectory(trajectoryId);
      setError("");
    } catch (err) {
      setError(err.message || "规则保存失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="app">
      <h1>用户轨迹采集</h1>

      <form className="rule-form" onSubmit={handleSaveRule}>
        <label>
          轨迹编号
          <select
            value={trajectoryId}
            onChange={(event) => setTrajectoryId(event.target.value)}
          >
            {TRAJECTORY_IDS.map((id) => (
              <option key={id} value={id}>
                {id}
              </option>
            ))}
          </select>
        </label>
        <label>
          截断长度（含空格）
          <input
            type="number"
            min="0"
            max="200"
            value={truncateInput}
            onChange={(event) => setTruncateInput(event.target.value)}
          />
        </label>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={maskInput}
            onChange={(event) => setMaskInput(event.target.checked)}
          />
          开启掩码
        </label>
        <button type="submit" disabled={saving}>
          {saving ? "保存中…" : "保存规则"}
        </button>
        <span className="rule-current">
          当前规则：truncate={rule.truncate}，mask={rule.mask}
        </span>
      </form>

      {error ? (
        <p className="error" role="alert">
          加载失败：{error}
        </p>
      ) : (
        <TrajectoryList trajectory={trajectory} />
      )}
    </main>
  );
}
