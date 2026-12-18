-- Silver: rows rejected by a DROP rule, with the names of the rules they failed.
-- Uses the inverse of the DROP rules, so silver + quarantine = all exploded rows.
CREATE OR REFRESH STREAMING TABLE silver_rates_quarantine
COMMENT 'Negotiated-rate rows that failed a DROP rule, with the failed rule names.'
AS SELECT * FROM (
  SELECT
    *,
    filter(array(
      CASE WHEN NOT (negotiated_rate IS NOT NULL AND negotiated_rate > 0) THEN 'valid_rate' END,
      CASE WHEN NOT (provider_npi IS NOT NULL AND provider_npi RLIKE '^[0-9]{10}$') THEN 'valid_npi' END,
      CASE WHEN NOT (
        (billing_code_type = 'CPT' AND billing_code RLIKE '^[0-9]{5}$')
        OR (billing_code_type = 'HCPCS' AND billing_code RLIKE '^[A-Z][0-9]{4}$')
      ) THEN 'valid_billing_code' END,
      CASE WHEN NOT (negotiated_rate < 100000) THEN 'plausible_rate' END
    ), rule -> rule IS NOT NULL) AS failed_rules
  FROM STREAM(rates_exploded)
)
WHERE size(failed_rules) > 0;
