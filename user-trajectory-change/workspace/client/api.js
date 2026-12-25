// 初始实现：只提供轨迹查询，还没有规则读取与更新。
export async function fetchTrajectory(id) {
  const response = await fetch(`/api/trajectory/${encodeURIComponent(id)}`);
  if (!response.ok) {
    let payload;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    throw new Error(payload?.error || `HTTP ${response.status}`);
  }
  return response.json();
}
