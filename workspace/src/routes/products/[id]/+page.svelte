<script lang="ts">
  let { data } = $props();
  const detail = $derived(data.detail);
</script>

<svelte:head>
  <title>{detail.name}</title>
</svelte:head>

<p><a href="/">← Back to catalog</a></p>
<h1>{detail.name}</h1>
<p>{detail.sku} · {detail.category} · {detail.priceCents} cents · stock {detail.stock}</p>
<p>{detail.description}</p>
<p>
  Orders: {detail.stats.orderCount} · Units: {detail.stats.unitsSold} · Revenue:
  {detail.stats.revenueCents} cents
</p>

<h2>Recent orders</h2>
<ul>
  {#each detail.recentOrders as order (order.id)}
    <li>
      <strong>{order.orderNo}</strong> · {order.customer} · {order.status} · {order.createdAt}
      <ul>
        {#each order.lines as line (line.id)}
          <li>{line.productSku} {line.productName} × {line.quantity} @ {line.unitPriceCents}</li>
        {/each}
      </ul>
    </li>
  {/each}
</ul>