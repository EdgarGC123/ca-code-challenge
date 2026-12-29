// <BrandCardSkeleton /> (DEC-058): placeholder shown on first load. It is hidden from
// assistive technology; the list's aria-busy and the live region announce the loading state.

export function BrandCardSkeleton() {
  return (
    <div className="brand-card brand-card--skeleton" aria-hidden="true">
      <span className="brand-card__placeholder brand-card__placeholder--title" />
      <span className="brand-card__placeholder brand-card__placeholder--line" />
      <span className="brand-card__placeholder brand-card__placeholder--block" />
    </div>
  );
}
