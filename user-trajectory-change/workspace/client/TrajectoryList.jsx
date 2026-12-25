import React from "react";

export default function TrajectoryList({ trajectory }) {
  if (!trajectory) {
    return <p className="empty">暂无轨迹数据</p>;
  }

  return (
    <section className="trajectory">
      <h2>轨迹 {trajectory.id}</h2>
      <dl>
        <dt>用户</dt>
        <dd>{trajectory.userId}</dd>
        <dt>坐标点</dt>
        <dd className="points">{trajectory.points}</dd>
        <dt>掩码标记</dt>
        <dd>{String(trajectory.mask)}</dd>
        <dt>创建时间</dt>
        <dd>{trajectory.createdAt}</dd>
      </dl>
    </section>
  );
}
