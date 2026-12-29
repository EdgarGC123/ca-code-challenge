// Island entry for <BrandList /> (DEC-044, DEC-054, DEC-061). Built to dist/brand-list.js and
// loaded only on the homepage. Django renders the page and the empty mount point, so the rest of
// the page works without JS. This entry mounts the island only if that element is present.

import { createRoot } from 'react-dom/client';

import { BrandList } from './BrandList';

const container = document.getElementById('brand-list');

if (container) {
  createRoot(container).render(<BrandList />);
}
