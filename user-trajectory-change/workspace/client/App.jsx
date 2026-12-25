import React, { useEffect, useState } from "react";
import { fetchTrajectory } from "./api.js";
import TrajectoryList from "./TrajectoryList.jsx";

const DEFAULT_TRAJECTORY_ID = "traj-001";

export default function App() {
  const [trajectory, setTrajectory] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    fetchTrajectory(DEFAULT_TRAJECTORY_ID)
      .then((data) => {
        if (!cancelled) setTrajectory(data);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || "加载失败");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main className="app">
      <h1>用户轨迹采集</h1>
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
