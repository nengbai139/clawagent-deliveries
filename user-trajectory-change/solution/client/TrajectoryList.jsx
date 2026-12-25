import React from "react";

export default function TrajectoryList({ trajectory }) {
  if (!trajectory) {
    return <p className="empty">暂无轨迹数据</p>;
  }

  return (
    <section className="trajectory" data-testid="trajectory-card">
      <h2>轨迹 {trajectory.id}</h2>
      <dl>
        <dt>用户</dt>
        <dd data-testid="trajectory-user">{trajectory.userId}</dd>
        <dt>坐标点</dt>
        <dd className="points" data-testid="trajectory-points">
          {trajectory.points}
        </dd>
        <dt>掩码标记</dt>
        <dd data-testid="trajectory-mask">{String(trajectory.mask)}</dd>
        <dt>创建时间</dt>
        <dd>{trajectory.createdAt}</dd>
      </dl>
    </section>
  );
}
