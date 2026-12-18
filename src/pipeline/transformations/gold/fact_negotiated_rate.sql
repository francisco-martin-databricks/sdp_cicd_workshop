-- Gold fact: one row per published rate (plan x billing code x provider x setting x month).
-- Foreign keys: plan_id -> dim_plan, billing_code -> dim_billing_code, npi -> dim_provider.
CREATE OR REFRESH MATERIALIZED VIEW fact_negotiated_rate
COMMENT 'Negotiated rate fact. Grain: plan, billing code, provider, negotiated type, billing class, setting, publication month.'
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
    lag(negotiated_rate) OVER (
      PARTITION BY plan_id, billing_code, provider_npi, negotiated_type, billing_class, service_setting
      ORDER BY last_updated_on
    ) AS previous_rate,
    expiration_date
  FROM silver_negotiated_rates
);
