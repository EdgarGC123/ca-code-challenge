// <BrandCard /> (DEC-051, DEC-057, DEC-058, DEC-059). Presentational only: the brand comes in
// as a prop and the card makes no requests. Snippets are plain text from the API (DEC-051),
// and React escapes them, so no HTML is ever injected.

import type { BrandRow } from './types';

const MAX_STARS = 5;

function Stars({ rating }: { rating: number }) {
  // Visual only: the exact value is in the text beside it, so screen readers skip the glyphs.
  const filled = Math.min(MAX_STARS, Math.max(0, Math.round(rating)));
  return (
    <span className="brand-card__stars" aria-hidden="true">
      {'★'.repeat(filled)}
      {'☆'.repeat(MAX_STARS - filled)}
    </span>
  );
}

function reviewCountText(count: number): string {
  return count === 1 ? '1 review' : `${count} reviews`;
}

export function BrandCard({ brand }: { brand: BrandRow }) {
  const { name, slug, industry, average_rating, review_count, short_description, top_review } =
    brand;

  return (
    <article className="brand-card">
      <h3 className="brand-card__title">
        <a className="brand-card__link" href={`/brand/${slug}/`}>
          {name}
        </a>
      </h3>
      <p className="brand-card__badge">{industry.name}</p>
      {average_rating !== null && (
        <p className="brand-card__rating">
          <Stars rating={average_rating} />
          <span className="brand-card__rating-value">
            {`${average_rating.toFixed(1)} out of ${MAX_STARS}`}
          </span>
        </p>
      )}
      <p className="brand-card__reviews">{reviewCountText(review_count)}</p>
      {short_description && <p className="brand-card__description">{short_description}</p>}
      <div className="brand-card__top-review">
        {top_review ? (
          <>
            <p className="brand-card__snippet">{top_review.snippet}</p>
            <p className="brand-card__review-meta">
              <a className="brand-card__review-link" href={`/review/${top_review.slug}/`}>
                {top_review.title}
              </a>{' '}
              <span className="brand-card__reviewer">{top_review.reviewer_name}</span>
            </p>
          </>
        ) : (
          <p className="brand-card__no-reviews">No reviews yet</p>
        )}
      </div>
    </article>
  );
}
