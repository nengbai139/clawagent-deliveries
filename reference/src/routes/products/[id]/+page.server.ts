import { error } from '@sveltejs/kit';
import { getProductById } from '$lib/db/queries';
import { getConfig } from '$lib/db/config';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ params }) => {
  if (!/^\d+$/.test(params.id)) throw error(400, 'invalid_id');
  const id = Number(params.id);
  if (!Number.isSafeInteger(id) || id < 1) throw error(400, 'invalid_id');

  const detail = await getProductById(id, getConfig().recentOrdersDefault);
  if (!detail) throw error(404, 'not_found');
  return { detail };
};