-- Helper view: one row per negotiated rate, with clean types.
-- Shared by silver_negotiated_rates and silver_rates_quarantine.
CREATE TEMPORARY VIEW rates_exploded AS
SELECT
  payer_id,
  reporting_entity_name AS payer_name,
  plan_id,
  CAST(last_updated_on AS DATE) AS last_updated_on,
  billing_code_type,
  billing_code,
  rate.provider_npi,
  rate.tin,
  rate.negotiated_type,
  CAST(rate.negotiated_rate AS DECIMAL(12, 2)) AS negotiated_rate,
  rate.billing_class,
  rate.service_setting,
  CAST(rate.expiration_date AS DATE) AS expiration_date,
  _source_file,
  _ingested_at
FROM (
  SELECT *, explode(negotiated_rates) AS rate
  FROM STREAM(bronze_rates)
);
