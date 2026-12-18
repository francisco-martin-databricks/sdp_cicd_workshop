-- Silver (intermediate): one row per negotiated rate, exploded from bronze_rates
CREATE TEMPORARY VIEW rates_exploded
COMMENT 'bronze_rates exploded to one row per negotiated rate, with typed columns'
AS SELECT
  payer_id,
  reporting_entity_name AS payer_name,
  plan_id,
  CAST(last_updated_on AS DATE) AS last_updated_on,
  billing_code_type,
  billing_code,
  r.provider_npi,
  r.tin,
  r.negotiated_type,
  CAST(r.negotiated_rate AS DECIMAL(12,2)) AS negotiated_rate,
  r.billing_class,
  r.service_setting,
  CAST(r.expiration_date AS DATE) AS expiration_date,
  _source_file,
  _ingested_at
FROM STREAM(bronze_rates)
LATERAL VIEW explode(negotiated_rates) AS r;
