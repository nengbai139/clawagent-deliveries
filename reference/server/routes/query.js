export const VALID_STATUS = ['pending', 'paid', 'shipped', 'cancelled'];

function parsePositiveInt(raw, name, errors) {
  if (!/^\d+$/.test(String(raw))) {
    errors.push(`${name} must be an integer >= 1`);
    return null;
  }
  const value = Number(raw);
  if (!Number.isSafeInteger(value) || value < 1) {
    errors.push(`${name} must be an integer >= 1`);
    return null;
  }
  return value;
}

export function parseListQuery(query, { maxPageSize }) {
  const errors = [];
  let page = 1;
  let pageSize = 20;
  let status = null;
  let userId = null;
  let include = null;

  if (query.page !== undefined) {
    const parsed = parsePositiveInt(query.page, 'page', errors);
    if (parsed !== null) page = parsed;
  }
  if (query.pageSize !== undefined) {
    if (!/^\d+$/.test(String(query.pageSize))) {
      errors.push(`pageSize must be an integer between 1 and ${maxPageSize}`);
    } else {
      const parsed = Number(query.pageSize);
      if (!Number.isSafeInteger(parsed) || parsed < 1 || parsed > maxPageSize) {
        errors.push(`pageSize must be an integer between 1 and ${maxPageSize}`);
      } else {
        pageSize = parsed;
      }
    }
  }
  if (query.status !== undefined) {
    if (!VALID_STATUS.includes(query.status)) {
      errors.push(`status must be one of ${VALID_STATUS.join(', ')}`);
    } else {
      status = query.status;
    }
  }
  if (query.userId !== undefined) {
    const parsed = parsePositiveInt(query.userId, 'userId', errors);
    if (parsed !== null) userId = parsed;
  }
  if (query.include !== undefined) {
    if (query.include !== 'items') {
      errors.push('include must be items');
    } else {
      include = 'items';
    }
  }

  if (errors.length > 0) {
    return { ok: false, details: errors };
  }
  return { ok: true, page, pageSize, status, userId, include };
}

export function parseOrderId(raw) {
  if (!/^\d+$/.test(String(raw))) return null;
  const id = Number(raw);
  if (!Number.isSafeInteger(id) || id < 1) return null;
  return id;
}

export function toOrderRow(row) {
  return {
    id: row.id,
    userId: row.user_id,
    userName: row.user_name,
    status: row.status,
    totalCents: row.total_cents,
    itemCount: row.item_count,
    createdAt: row.created_at
  };
}

export function toItem(row) {
  return {
    id: row.id,
    orderId: row.order_id,
    productId: row.product_id,
    sku: row.sku,
    productName: row.product_name,
    quantity: row.quantity,
    unitCents: row.unit_cents,
    lineTotal: row.quantity * row.unit_cents
  };
}
