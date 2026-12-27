-- Sample offers for LOCAL TESTING ONLY. Not a migration, and no test reads this file.
-- Run by hand as the database administrator (row security would refuse the salon rows otherwise).
-- Running it twice adds nothing: an offer of the same name and owner is skipped.

BEGIN;

-- Platform-funded campaigns (no tenant).
INSERT INTO marketing.offers
    (name, eligibility, discount_type, amount_off, percent_off, status, starts_on, ends_on)
SELECT v.name, v.eligibility, v.discount_type, v.amount_off, v.percent_off, v.status,
       DATE '2026-12-26', DATE '2027-01-25'
FROM (VALUES
    ('Launch waiver', 'All marketplace bookings', 'percent',
     NULL::numeric, 100::numeric, 'active'),
    ('Pongal offer', 'Chennai', 'amount', 10::numeric, NULL::numeric, 'draft')
) AS v (name, eligibility, discount_type, amount_off, percent_off, status)
WHERE NOT EXISTS (
    SELECT 1 FROM marketing.offers o WHERE o.tenant_id IS NULL AND o.name = v.name
);

-- One salon offer for each of up to three existing salons, with one of its services if it has any.
WITH salons AS (
    SELECT id, row_number() OVER (ORDER BY created_at, id) AS position
    FROM salon.tenants
    WHERE approved_at IS NOT NULL AND closed_at IS NULL
    ORDER BY created_at, id
    LIMIT 3
),
samples (position, name, price) AS (
    VALUES (1, 'Fresh Cut Special', 160::numeric),
           (2, 'Signature Style Deal', 299::numeric),
           (3, 'Finish & Glow', 375::numeric)
),
added AS (
    INSERT INTO marketing.offers
        (tenant_id, name, discount_type, fixed_price, status, starts_on, ends_on)
    SELECT salons.id, samples.name, 'fixed_price', samples.price, 'active',
           DATE '2026-12-26', DATE '2027-01-25'
    FROM salons
    JOIN samples USING (position)
    WHERE NOT EXISTS (
        SELECT 1 FROM marketing.offers o
        WHERE o.tenant_id = salons.id AND o.name = samples.name
    )
    RETURNING id, tenant_id
)
INSERT INTO marketing.offer_services (tenant_id, offer_id, service_id)
SELECT added.tenant_id, added.id, service.id
FROM added
CROSS JOIN LATERAL (
    SELECT s.id FROM salon.services s
    WHERE s.tenant_id = added.tenant_id AND s.active
    ORDER BY s.created_at, s.id
    LIMIT 1
) AS service;

COMMIT;
