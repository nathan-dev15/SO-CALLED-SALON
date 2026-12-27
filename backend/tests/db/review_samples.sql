-- Sample reviews for LOCAL testing of the moderation screen only. Never run against a shared,
-- UAT or production database. Run it yourself as a database administrator; it needs at least one
-- salon and one active account. Running it again adds nothing.
INSERT INTO salon.reviews (tenant_id, customer_user_id, rating, body, status, created_at)
SELECT salons.id, customers.id, sample.rating, sample.body, sample.status,
       now() - sample.age
FROM (VALUES
        (1, 5, 'SAMPLE: Friendly stylist and the haircut was exactly what I asked for.',
            'visible', interval '1 day'),
        (2, 4, 'SAMPLE: Good service. I waited about ten minutes past my slot.',
            'visible', interval '3 days'),
        (3, 2, 'SAMPLE: The salon was crowded and the facial felt rushed.',
            'visible', interval '6 days'),
        (4, 1, 'SAMPLE: This text stands in for an abusive review that was hidden.',
            'hidden', interval '10 days'),
        (5, 5, '', 'visible', interval '15 days')
     ) AS sample (n, rating, body, status, age)
CROSS JOIN LATERAL (
    SELECT id FROM salon.tenants
    ORDER BY created_at, id
    OFFSET (sample.n - 1) % GREATEST((SELECT count(*) FROM salon.tenants), 1)
    LIMIT 1
) AS salons
CROSS JOIN LATERAL (
    SELECT u.id FROM identity.users AS u
    WHERE u.status = 'active'
      AND NOT EXISTS (SELECT 1 FROM salon.memberships AS m WHERE m.user_id = u.id)
      AND NOT EXISTS (SELECT 1 FROM identity.platform_admins AS a WHERE a.user_id = u.id)
    ORDER BY u.created_at, u.id
    LIMIT 1
) AS customers
WHERE NOT EXISTS (SELECT 1 FROM salon.reviews WHERE body LIKE 'SAMPLE:%');
