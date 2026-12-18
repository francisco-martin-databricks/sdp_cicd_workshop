-- Gold: billing code dimension, current version of each code from silver_billing_codes
CREATE OR REFRESH MATERIALIZED VIEW dim_billing_code
COMMENT 'Billing code dimension keyed by billing_code; current SCD2 version only'
AS SELECT
  billing_code,
  billing_code_type,
  description,
  category,
  typical_min_rate,
  typical_max_rate,
  __START_AT AS valid_from
FROM silver_billing_codes
WHERE __END_AT IS NULL;
