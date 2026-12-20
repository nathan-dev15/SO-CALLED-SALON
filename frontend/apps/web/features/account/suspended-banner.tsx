/** Shown on the owner's screens while the salon is suspended: hidden from customers and not bookable. */
export function SuspendedBanner() {
  return (
    <div role="alert" className="mb-5 rounded-xl border border-amber-600 bg-amber-50 p-4">
      <strong>This salon is suspended.</strong> It is hidden from customers and cannot be booked until the platform team reinstates it.
      Contact support if you did not expect this.
    </div>
  );
}
