import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { listProducts } from '$lib/db/queries';
import { parseListParams } from '$lib/db/params';
import { getConfig } from '$lib/db/config';

export const GET: RequestHandler = async ({ url }) => {
  const config = getConfig();
  const parsed = parseListParams(url.searchParams, {
    pageSizeMax: config.pageSizeMax,
    defaultPageSize: config.pageSizeDefault
  });
  if (!parsed.ok) {
    return json({ error: parsed.error }, { status: 400 });
  }

  const result = await listProducts(parsed.value);
  return json(result);
};