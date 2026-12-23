/**
 * Shown on the owner's and the stylist's screens while the salon is suspended: hidden from customers and not bookable.
 * Each reader is given advice they can act on: the owner is pointed to support, a stylist to the salon owner.
 */
export function SuspendedBanner({audience = 'owner'}: {audience?: 'owner' | 'stylist'}) {
  return (
    <div role="alert" className="mb-5 rounded-xl border border-amber-600 bg-amber-50 p-4">
      <strong>This salon is suspended.</strong>{' '}
      {audience === 'stylist'
        ? 'Bookings are paused. The salon is hidden from customers and cannot be booked until it is reinstated. Please contact the salon owner for details.'
        : 'It is hidden from customers and cannot be booked until the platform team reinstates it. Contact support if you did not expect this.'}
    </div>
  );
}
