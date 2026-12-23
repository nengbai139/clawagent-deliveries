import React, { useCallback, useEffect, useState } from 'react';
import { loadOrdersPage } from '../data/loadOrders.js';

export default function Orders() {
  const [page, setPage] = useState(1);
  const [state, setState] = useState({ loading: true, error: null, result: null });

  const load = useCallback(async (targetPage) => {
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const result = await loadOrdersPage(fetch, { page: targetPage, pageSize: 20 });
      setState({ loading: false, error: null, result });
    } catch (err) {
      setState({ loading: false, error: String(err.message || err), result: null });
    }
  }, []);

  useEffect(() => {
    load(page);
  }, [page, load]);

  if (state.loading) return <p>加载中…</p>;
  if (state.error) return <p className="error">加载失败：{state.error}</p>;
  if (!state.result) return null;

  const { data, page: currentPage, totalPages, total } = state.result;

  return (
    <section>
      <p data-testid="summary">
        共 {total} 条订单 · 第 {currentPage} / {totalPages} 页
      </p>
      <table>
        <thead>
          <tr>
            <th>订单号</th>
            <th>用户</th>
            <th>状态</th>
            <th>金额（分）</th>
            <th>商品数</th>
            <th>商品</th>
            <th>创建时间</th>
          </tr>
        </thead>
        <tbody>
          {data.map((order) => (
            <tr key={order.id} data-order-id={order.id}>
              <td>{order.id}</td>
              <td>{order.userName}</td>
              <td>{order.status}</td>
              <td>{order.totalCents}</td>
              <td>{order.itemCount}</td>
              <td>{(order.items || []).map((it) => `${it.sku}×${it.quantity}`).join(', ')}</td>
              <td>{order.createdAt}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="pager">
        <button type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
          上一页
        </button>
        <button type="button" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
          下一页
        </button>
      </div>
    </section>
  );
}
