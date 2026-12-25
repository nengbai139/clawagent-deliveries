async function request(path, options = {}) {
  const response = await fetch(path, options);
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

export function fetchTrajectory(id) {
  return request(`/api/trajectory/${encodeURIComponent(id)}`);
}

export function fetchRule() {
  return request("/api/trajectory/rule");
}

export function updateRule(patch) {
  return request("/api/trajectory/rule", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
}
