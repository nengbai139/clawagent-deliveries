import type { ListParams, ProductSort } from '../types';

const ALLOWED_SORTS: ProductSort[] = ['id', 'name', 'price_asc', 'price_desc'];

export type ParseResult =
  | { ok: true; value: ListParams }
  | { ok: false; error: string };

export function parseListParams(
  searchParams: URLSearchParams,
  options: { pageSizeMax: number; defaultPageSize: number }
): ParseResult {
  const pageRaw = searchParams.get('page');
  const page = pageRaw === null ? 1 : Number(pageRaw);
  if (!Number.isInteger(page) || page < 1) {
    return { ok: false, error: 'invalid_page' };
  }

  const pageSizeRaw = searchParams.get('pageSize');
  const pageSize =
    pageSizeRaw === null ? options.defaultPageSize : Number(pageSizeRaw);
  if (
    !Number.isInteger(pageSize) ||
    pageSize < 1 ||
    pageSize > options.pageSizeMax
  ) {
    return { ok: false, error: 'invalid_page_size' };
  }

  const sortRaw = searchParams.get('sort');
  const sort = (sortRaw === null ? 'id' : sortRaw) as ProductSort;
  if (!ALLOWED_SORTS.includes(sort)) {
    return { ok: false, error: 'invalid_sort' };
  }

  const categoryRaw = searchParams.get('category');
  let category: string | undefined;
  if (categoryRaw !== null && categoryRaw !== '') {
    if (categoryRaw.length > 64) {
      return { ok: false, error: 'invalid_category' };
    }
    category = categoryRaw;
  }

  return { ok: true, value: { page, pageSize, category, sort } };
}