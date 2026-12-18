-- Silver: rates that fail at least one drop rule of silver_negotiated_rates
-- A rule whose condition evaluates to NULL counts as failed (COALESCE(..., false)).
CREATE OR REFRESH STREAMING TABLE silver_rates_quarantine
COMMENT 'Negotiated rates failing valid_rate, valid_npi or valid_billing_code, with the failed rule names'
AS SELECT *
FROM (
  SELECT
    *,
    filter(
      array(
        CASE WHEN NOT COALESCE(negotiated_rate IS NOT NULL AND negotiated_rate > 0, false)
             THEN 'valid_rate' END,
        CASE WHEN NOT COALESCE(provider_npi IS NOT NULL AND provider_npi RLIKE '^[0-9]{10}$', false)
             THEN 'valid_npi' END,
        CASE WHEN NOT COALESCE(
               (billing_code_type = 'CPT' AND billing_code RLIKE '^[0-9]{5}$')
               OR (billing_code_type = 'HCPCS' AND billing_code RLIKE '^[A-Z][0-9]{4}$'), false)
             THEN 'valid_billing_code' END
      ),
      x -> x IS NOT NULL
    ) AS failed_rules
  FROM STREAM(rates_exploded)
)
WHERE size(failed_rules) > 0;
