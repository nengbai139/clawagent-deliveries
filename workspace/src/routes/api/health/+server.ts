import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { getDb } from '$lib/db/queries';

export const GET: RequestHandler = async () => {
  const db = await getDb();
  const row = db.get<{ ok: number }>('SELECT 1 AS ok');
  return json({ status: row?.ok === 1 ? 'ok' : 'degraded', driver: db.driver });
};