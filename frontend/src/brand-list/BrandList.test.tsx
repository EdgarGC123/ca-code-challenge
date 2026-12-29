// @vitest-environment jsdom
// Behavioural tests for <BrandList /> (DEC-055, DEC-057, DEC-058). Fetch is mocked (see
// testHelpers.ts). Each test drives the UI the way a user would and checks the address bar
// and the requests that were sent.
import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { BrandList } from './BrandList';
import type { BrandRow } from './types';
import {
  brand,
  brandUrls,
  deferred,
  industries,
  isIndustriesUrl,
  jsonResponse,
  lastBrandUrl,
  mockFetch,
  page,
} from './testHelpers';

const SKELETON_SELECTOR = '.brand-card--skeleton';

function skeletonCount(): number {
  return document.querySelectorAll(SKELETON_SELECTOR).length;
}

function listBusy(): string | null {
  return document.querySelector('.brand-list__items')?.getAttribute('aria-busy') ?? null;
}

function banksCheckbox(): Promise<HTMLInputElement> {
  return screen.findByRole('checkbox', { name: 'Banks (2)' }) as Promise<HTMLInputElement>;
}

beforeEach(() => {
  window.history.replaceState(null, '', '/');
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('BrandList', () => {
  it('shows skeleton cards on first load, then the cards', async () => {
    const pending = deferred<Response>();
    mockFetch((url) =>
      isIndustriesUrl(url) ? Promise.resolve(jsonResponse(industries)) : pending.promise,
    );
    const { container } = render(<BrandList />);

    expect(container.querySelector('.brand-list--loading')).not.toBeNull();
    expect(skeletonCount()).toBe(6);
    expect(listBusy()).toBe('true');
    expect(screen.queryByRole('link')).toBeNull();

    pending.resolve(jsonResponse(page([brand('a')])));
    expect(await screen.findByRole('link', { name: 'Brand a' })).toBeTruthy();
    expect(skeletonCount()).toBe(0);
    expect(container.querySelector('.brand-list--loading')).toBeNull();
  });

  it('renders a card per brand, linked to its page, and announces the count', async () => {
    mockFetch((url) =>
      Promise.resolve(
        isIndustriesUrl(url) ? jsonResponse(industries) : jsonResponse(page([brand('a'), brand('b')])),
      ),
    );
    render(<BrandList />);

    const link = await screen.findByRole('link', { name: 'Brand a' });
    expect(link.getAttribute('href')).toBe('/brand/a/');
    expect(screen.getByRole('link', { name: 'Brand b' })).toBeTruthy();
    expect(screen.getByRole('status').textContent).toBe('2 brands found');
  });

  it('renders the full card (industry, rating, review count, top review) inside a list item', async () => {
    const rich: BrandRow = {
      name: 'Acme Insurance',
      slug: 'acme',
      industry: { slug: 'insurance', name: 'Insurance' },
      average_rating: 4.2,
      review_count: 7,
      short_description: 'Home and auto cover.',
      top_review: {
        title: 'Fast claims',
        rating: 5,
        reviewer_name: 'Sam',
        slug: 'fast-claims',
        snippet: 'Paid in two days.',
      },
    };
    mockFetch((url) =>
      Promise.resolve(
        isIndustriesUrl(url) ? jsonResponse(industries) : jsonResponse(page([rich])),
      ),
    );
    const { container } = render(<BrandList />);

    const link = await screen.findByRole('link', { name: 'Acme Insurance' });
    expect(link.getAttribute('href')).toBe('/brand/acme/');
    const card = link.closest('article') as HTMLElement;
    expect(card).not.toBeNull();
    expect(card.closest('ul.brand-list__items > li')).not.toBeNull();
    expect(within(card).getByRole('heading', { level: 3, name: 'Acme Insurance' })).toBeTruthy();
    expect(within(card).getByText('Insurance')).toBeTruthy();
    expect(within(card).getByText('4.2 out of 5')).toBeTruthy();
    expect(within(card).getByText('7 reviews')).toBeTruthy();
    expect(within(card).getByText('Fast claims')).toBeTruthy();
    expect(within(card).getByRole('link', { name: 'Fast claims' }).getAttribute('href')).toBe(
      '/review/fast-claims/',
    );
    expect(container.querySelector('li.brand-card')).toBeNull();
  });

  it('reads the initial state from the URL and sends it to the API', async () => {
    window.history.replaceState(null, '', '/?industry=banks&sort=name');
    const spy = mockFetch((url) =>
      Promise.resolve(
        isIndustriesUrl(url) ? jsonResponse(industries) : jsonResponse(page([brand('a')])),
      ),
    );
    render(<BrandList />);

    expect(await screen.findByRole('link', { name: 'Brand a' })).toBeTruthy();
    expect((await banksCheckbox()).checked).toBe(true);
    expect(lastBrandUrl(spy)).toBe('/api/brands/?industry=banks&sort=name&page=1');
  });

  it('empty state: Clear filters removes the industry from the URL and refetches', async () => {
    window.history.replaceState(null, '', '/?industry=nope&sort=name&page=2');
    const spy = mockFetch((url) =>
      Promise.resolve(isIndustriesUrl(url) ? jsonResponse(industries) : jsonResponse(page([]))),
    );
    render(<BrandList />);

    const empty = await screen.findByText('No brands match these filters', {
      selector: '.brand-list__empty p',
    });
    expect(empty).toBeTruthy();
    expect(screen.getByRole('status').textContent).toBe('No brands match these filters');

    await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }));

    expect(window.location.search).toBe('?sort=name');
    await waitFor(() => expect(lastBrandUrl(spy)).toBe('/api/brands/?sort=name&page=1'));
  });

  it('error state: Try again refetches and shows the cards', async () => {
    let fail = true;
    const spy = mockFetch((url) => {
      if (isIndustriesUrl(url)) return Promise.resolve(jsonResponse(industries));
      return Promise.resolve(fail ? jsonResponse({}, 500) : jsonResponse(page([brand('a')])));
    });
    render(<BrandList />);

    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText("We couldn't load brands")).toBeTruthy();
    const requestsBefore = brandUrls(spy).length;

    fail = false;
    await userEvent.click(within(alert).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByRole('link', { name: 'Brand a' })).toBeTruthy();
    expect(brandUrls(spy).length).toBe(requestsBefore + 1);
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('an industries failure leaves the brand list working; its own Try again recovers', async () => {
    let failIndustries = true;
    mockFetch((url) => {
      if (isIndustriesUrl(url)) {
        return Promise.resolve(failIndustries ? jsonResponse({}, 500) : jsonResponse(industries));
      }
      return Promise.resolve(jsonResponse(page([brand('a')])));
    });
    render(<BrandList />);

    expect(await screen.findByRole('link', { name: 'Brand a' })).toBeTruthy();
    expect(screen.getByText("We couldn't load the industry filter.")).toBeTruthy();
    expect(screen.queryByText("We couldn't load brands")).toBeNull();

    failIndustries = false;
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));

    expect(await banksCheckbox()).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Brand a' })).toBeTruthy();
  });

  it('keyboard toggle of an industry updates the URL, resets the page and fetches the same params', async () => {
    window.history.replaceState(null, '', '/?sort=name&page=3');
    const spy = mockFetch((url) =>
      Promise.resolve(
        isIndustriesUrl(url)
          ? jsonResponse(industries)
          : jsonResponse(page([brand('a')], '/api/brands/?page=4', '/api/brands/?page=2')),
      ),
    );
    render(<BrandList />);
    await screen.findByRole('link', { name: 'Brand a' });
    expect(screen.getByRole('navigation', { name: 'Brand pages' })).toBeTruthy();

    const banks = await banksCheckbox();
    await userEvent.tab();
    expect(document.activeElement).toBe(banks);
    await userEvent.keyboard('[Space]');

    expect(banks.checked).toBe(true);
    expect(window.location.search).toBe('?industry=banks&sort=name');
    await waitFor(() => expect(lastBrandUrl(spy)).toBe('/api/brands/?industry=banks&sort=name&page=1'));
  });

  it('a superseded request is aborted, and its late response is neither shown nor an error', async () => {
    const stale = deferred<Response>();
    let staleSignal: AbortSignal | undefined;
    let brandCalls = 0;
    mockFetch((url, signal) => {
      if (isIndustriesUrl(url)) return Promise.resolve(jsonResponse(industries));
      brandCalls += 1;
      if (brandCalls === 1) {
        staleSignal = signal;
        return stale.promise;
      }
      return Promise.resolve(jsonResponse(page([brand('fresh')])));
    });
    render(<BrandList />);

    await userEvent.click(await banksCheckbox());

    expect(await screen.findByRole('link', { name: 'Brand fresh' })).toBeTruthy();
    expect(staleSignal?.aborted).toBe(true);

    await act(async () => {
      stale.resolve(jsonResponse(page([brand('stale')])));
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(screen.queryByRole('link', { name: 'Brand stale' })).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByRole('link', { name: 'Brand fresh' })).toBeTruthy();
  });

  it('marks the list aria-busy while refreshing and keeps the old cards visible', async () => {
    const refresh = deferred<Response>();
    let brandCalls = 0;
    mockFetch((url) => {
      if (isIndustriesUrl(url)) return Promise.resolve(jsonResponse(industries));
      brandCalls += 1;
      return brandCalls === 1 ? Promise.resolve(jsonResponse(page([brand('a')]))) : refresh.promise;
    });
    render(<BrandList />);
    await screen.findByRole('link', { name: 'Brand a' });
    expect(listBusy()).toBe('false');

    await userEvent.click(await banksCheckbox());

    expect(listBusy()).toBe('true');
    expect(document.querySelector('.brand-list--refreshing')).not.toBeNull();
    expect(screen.getByRole('link', { name: 'Brand a' })).toBeTruthy();

    refresh.resolve(jsonResponse(page([brand('b')])));

    expect(await screen.findByRole('link', { name: 'Brand b' })).toBeTruthy();
    expect(listBusy()).toBe('false');
    expect(screen.queryByRole('link', { name: 'Brand a' })).toBeNull();
  });

  it('popstate (Back) restores the filter state from the URL', async () => {
    const spy = mockFetch((url) =>
      Promise.resolve(
        isIndustriesUrl(url) ? jsonResponse(industries) : jsonResponse(page([brand('a')])),
      ),
    );
    render(<BrandList />);

    const banks = await banksCheckbox();
    await userEvent.click(banks);
    expect(window.location.search).toBe('?industry=banks');
    await waitFor(() => expect(lastBrandUrl(spy)).toBe('/api/brands/?industry=banks&sort=-average_rating&page=1'));

    // Back: the browser moves the URL to the earlier entry and fires popstate.
    act(() => {
      window.history.replaceState(null, '', '/');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });

    await waitFor(() => expect(banks.checked).toBe(false));
    await waitFor(() => expect(lastBrandUrl(spy)).toBe('/api/brands/?sort=-average_rating&page=1'));
  });
});
