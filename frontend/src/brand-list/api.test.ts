import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  ApiError,
  BRANDS_URL,
  INDUSTRIES_URL,
  brandQuery,
  fetchBrands,
  fetchIndustries,
  isAbortError,
} from './api';
import { BrandListParams } from './types';

const fetchMock = vi.fn<typeof fetch>();

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

// Returns the URL and init object of the first fetch call, with the URL made absolute.
function firstCall(): { url: URL; init: RequestInit | undefined } {
  const [input, init] = fetchMock.mock.calls[0];
  return { url: new URL(String(input), 'http://localhost'), init };
}

const EMPTY_PAGE = { count: 0, next: null, previous: null, results: [] };

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock);
  fetchMock.mockResolvedValue(jsonResponse(EMPTY_PAGE));
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

describe('brandQuery', () => {
  it('uses the API parameter names and passes values through unchanged', () => {
    const query = brandQuery({
      industries: ['insurance', 'finance'],
      sort: '-review_count',
      page: 3,
    });
    expect(query.get('industry')).toBe('insurance,finance');
    expect(query.get('sort')).toBe('-review_count');
    expect(query.get('page')).toBe('3');
  });

  it('omits industry when no industries are selected', () => {
    const query = brandQuery({ industries: [], sort: 'name', page: 1 });
    expect(query.has('industry')).toBe(false);
    expect(query.get('sort')).toBe('name');
  });
});

describe('fetchBrands', () => {
  it('calls /api/brands/ with the same param names', async () => {
    await fetchBrands({ industries: ['insurance'], sort: '-average_rating', page: 2 });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const { url } = firstCall();
    expect(url.pathname).toBe(BRANDS_URL);
    expect(url.searchParams.get('industry')).toBe('insurance');
    expect(url.searchParams.get('sort')).toBe('-average_rating');
    expect(url.searchParams.get('page')).toBe('2');
  });

  it('sends comma-separated industry slugs unchanged', async () => {
    await fetchBrands({ industries: ['insurance', 'finance'], sort: 'name', page: 1 });
    expect(firstCall().url.searchParams.get('industry')).toBe('insurance,finance');
  });

  it('does not send an industry param when none are selected', async () => {
    await fetchBrands({ industries: [], sort: '-average_rating', page: 1 });
    expect(firstCall().url.searchParams.has('industry')).toBe(false);
  });

  it('returns the parsed paginated envelope', async () => {
    const page = { count: 1, next: null, previous: null, results: [{ slug: 'acme' }] };
    fetchMock.mockResolvedValueOnce(jsonResponse(page));

    const result = await fetchBrands({ industries: [], sort: 'name', page: 1 });
    expect(result).toEqual(page);
  });

  it('forwards the abort signal to fetch', async () => {
    const controller = new AbortController();
    await fetchBrands({ industries: [], sort: 'name', page: 1 }, controller.signal);
    expect(fetchMock.mock.calls[0][1]?.signal).toBe(controller.signal);
  });
});

describe('fetchIndustries', () => {
  it('calls /api/industries/ and returns the list', async () => {
    const industries = [{ slug: 'insurance', name: 'Insurance', brand_count: 2 }];
    fetchMock.mockResolvedValueOnce(jsonResponse(industries));

    const result = await fetchIndustries();

    expect(firstCall().url.pathname).toBe(INDUSTRIES_URL);
    expect(result).toEqual(industries);
  });

  it('forwards the abort signal to fetch', async () => {
    const controller = new AbortController();
    await fetchIndustries(controller.signal);
    expect(fetchMock.mock.calls[0][1]?.signal).toBe(controller.signal);
  });
});

describe('non-2xx responses', () => {
  it.each([400, 404, 500])('throws a typed ApiError for status %i', async (status) => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: 'nope' }, status));

    const error = await fetchBrands({ industries: [], sort: 'name', page: 1 }).catch(
      (e: unknown) => e,
    );

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(status);
    expect((error as ApiError).name).toBe('ApiError');
  });

  it('throws ApiError from fetchIndustries too', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}, 503));

    const error = await fetchIndustries().catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(503);
  });
});

describe('aborts', () => {
  it('rejects with an error that isAbortError recognises, not an ApiError', async () => {
    const controller = new AbortController();
    fetchMock.mockImplementation(
      (_input, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () =>
            reject(new DOMException('The operation was aborted.', 'AbortError')),
          );
        }),
    );

    const pending = fetchBrands({ industries: [], sort: 'name', page: 1 }, controller.signal);
    controller.abort();
    const error = await pending.catch((e: unknown) => e);

    expect(isAbortError(error)).toBe(true);
    expect(error).not.toBeInstanceOf(ApiError);
  });

  it('does not treat a network failure as an abort', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));

    const error = await fetchIndustries().catch((e: unknown) => e);

    expect(isAbortError(error)).toBe(false);
    expect(error).toBeInstanceOf(TypeError);
  });

  it('isAbortError is false for ApiError and non-objects', () => {
    expect(isAbortError(new ApiError(500, BRANDS_URL))).toBe(false);
    expect(isAbortError(undefined)).toBe(false);
    expect(isAbortError('AbortError')).toBe(false);
  });
});
