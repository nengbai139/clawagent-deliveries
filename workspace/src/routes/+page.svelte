<script lang="ts">
  let { data } = $props();
</script>

<svelte:head>
  <title>Product Catalog</title>
</svelte:head>

<h1>Product Catalog</h1>

<form method="GET">
  <label>
    Category
    <select name="category" value={data.category}>
      <option value="">All</option>
      <option value="electronics">electronics</option>
      <option value="apparel">apparel</option>
      <option value="home">home</option>
      <option value="sports">sports</option>
      <option value="books">books</option>
    </select>
  </label>
  <label>
    Sort
    <select name="sort" value={data.sort}>
      <option value="id">id</option>
      <option value="name">name</option>
      <option value="price_asc">price asc</option>
      <option value="price_desc">price desc</option>
    </select>
  </label>
  <button type="submit">Apply</button>
</form>

<table>
  <thead>
    <tr>
      <th>SKU</th>
      <th>Name</th>
      <th>Category</th>
      <th>Price (cents)</th>
      <th>Orders</th>
      <th>Units</th>
      <th>Revenue (cents)</th>
    </tr>
  </thead>
  <tbody>
    {#each data.items as item (item.id)}
      <tr>
        <td>{item.sku}</td>
        <td><a href={`/products/${item.id}`}>{item.name}</a></td>
        <td>{item.category}</td>
        <td>{item.priceCents}</td>
        <td>{item.orderCount}</td>
        <td>{item.unitsSold}</td>
        <td>{item.revenueCents}</td>
      </tr>
    {/each}
  </tbody>
</table>

<p>Page {data.page} of {Math.max(data.totalPages, 1)} · total {data.total}</p>