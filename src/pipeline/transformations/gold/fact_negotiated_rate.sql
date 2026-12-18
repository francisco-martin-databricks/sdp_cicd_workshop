-- Gold: negotiated rate fact, one row per rate per publication month
-- Joins to dim_plan (plan_id), dim_billing_code (billing_code), dim_provider (npi)
CREATE OR REFRESH MATERIALIZED VIEW fact_negotiated_rate
COMMENT 'Negotiated rates by plan, billing code and provider, with month-over-month rate change'
AS SELECT
  plan_id,
  billing_code,
  npi,
  publication_month,
  negotiated_type,
  billing_class,
  service_setting,
  negotiated_rate,
  previous_rate,
  negotiated_rate - previous_rate AS rate_change,
  expiration_date,
  expiration_date < publication_month AS is_expired
FROM (
  SELECT
    plan_id,
    billing_code,
    provider_npi AS npi,
    last_updated_on AS publication_month,
    negotiated_type,
    billing_class,
    service_setting,
    negotiated_rate,
    LAG(negotiated_rate) OVER (
      PARTITION BY plan_id, billing_code, provider_npi, negotiated_type, billing_class, service_setting
      ORDER BY last_updated_on
    ) AS previous_rate,
    expiration_date
  FROM silver_negotiated_rates
);
