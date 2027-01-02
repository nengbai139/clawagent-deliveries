import { error } from '@sveltejs/kit';
import { listProducts } from '$lib/db/queries';
import { parseListParams } from '$lib/db/params';
import { getConfig } from '$lib/db/config';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ url }) => {
  const config = getConfig();
  const parsed = parseListParams(url.searchParams, {
    pageSizeMax: config.pageSizeMax,
    defaultPageSize: config.pageSizeDefault
  });
  if (!parsed.ok) {
    throw error(400, parsed.error);
  }
  const data = await listProducts(parsed.value);
  return { ...data, category: parsed.value.category ?? '', sort: parsed.value.sort };
};