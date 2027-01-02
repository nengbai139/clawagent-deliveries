import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { getProductById } from '$lib/db/queries';
import { getConfig } from '$lib/db/config';

export const GET: RequestHandler = async ({ params, url }) => {
  if (!/^\d+$/.test(params.id)) {
    return json({ error: 'invalid_id' }, { status: 400 });
  }
  const id = Number(params.id);
  if (!Number.isSafeInteger(id) || id < 1) {
    return json({ error: 'invalid_id' }, { status: 400 });
  }

  const config = getConfig();
  const recentRaw = url.searchParams.get('recent');
  const recent = recentRaw === null ? config.recentOrdersDefault : Number(recentRaw);
  if (
    !Number.isInteger(recent) ||
    recent < 1 ||
    recent > config.recentOrdersMax
  ) {
    return json({ error: 'invalid_recent' }, { status: 400 });
  }

  const detail = await getProductById(id, recent);
  if (!detail) {
    return json({ error: 'not_found' }, { status: 404 });
  }
  return json(detail);
};