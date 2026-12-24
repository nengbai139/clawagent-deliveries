import React from 'react';

export default function LegacyBadge({ history = [] }) {
  const legacy = history.find((row) => row.field === 'member_role');
  if (!legacy) return null;
  return (
    <div role="status" data-testid="legacy-badge">
      Legacy：单值会籍已保留（原值 {legacy.new_value}）
    </div>
  );
}
