// Test helpers for the <BrandList /> behavioural tests (DEC-058). Test-only: nothing here is
// imported by the app. The fetch mock honours AbortSignal the way a browser does, so an
// aborted request rejects with an AbortError and the component's supersede logic runs for real.

import { vi } from 'vitest';

import type { BrandRow, Industry, Paginated } from './types';

export const industries: Industry[] = [{ slug: 'banks', name: 'Banks', brand_count: 2 }];

export function brand(slug: string): BrandRow {
  return {
    name: `Brand ${slug}`,
    slug,
    industry: { slug: 'banks', name: 'Banks' },
    average_rating: 4,
    review_count: 3,
    short_description: '',
    top_review: null,
  };
}

export function page(
  results: BrandRow[],
  next: string | null = null,
  previous: string | null = null,
): Paginated<BrandRow> {
  return { count: results.length, next, previous, results };
}

export function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  } as Response;
}

// A promise the test settles by hand, to hold a request open for as long as it needs.
export function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

export type FetchHandler = (url: string, signal: AbortSignal | undefined) => Promise<Response>;

// Stubs global fetch. A request whose signal aborts rejects with a DOMException named
// AbortError, as fetch does in a browser, even if the handler's own promise is still pending.
export function mockFetch(handler: FetchHandler) {
  const spy = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const signal = init?.signal ?? undefined;
    return new Promise<Response>((resolve, reject) => {
      const onAbort = () =>
        reject(new DOMException('The operation was aborted.', 'AbortError'));
      if (signal?.aborted) {
        onAbort();
        return;
      }
      signal?.addEventListener('abort', onAbort, { once: true });
      handler(String(input), signal).then(resolve, reject);
    });
  });
  vi.stubGlobal('fetch', spy);
  return spy;
}

export const isIndustriesUrl = (url: string) => url.startsWith('/api/industries/');
export const isBrandsUrl = (url: string) => url.startsWith('/api/brands/');

// Every brands request URL the spy has seen, in order.
export function brandUrls(spy: { mock: { calls: unknown[][] } }): string[] {
  return spy.mock.calls.map(([input]) => String(input)).filter(isBrandsUrl);
}

export function lastBrandUrl(spy: { mock: { calls: unknown[][] } }): string | undefined {
  const urls = brandUrls(spy);
  return urls[urls.length - 1];
}
