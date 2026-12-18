-- Gold dimension: one row per billing code (current version), keyed by billing_code.
CREATE OR REFRESH MATERIALIZED VIEW dim_billing_code
COMMENT 'Billing code dimension (key: billing_code). Current attributes from silver_billing_codes.'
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
