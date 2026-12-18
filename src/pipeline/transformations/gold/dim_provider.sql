-- Gold dimension: one row per provider (latest version), keyed by NPI.
-- Providers removed from the directory are kept with is_active = false so older facts still join.
CREATE OR REFRESH MATERIALIZED VIEW dim_provider
COMMENT 'Provider dimension (key: npi). Latest attributes from silver_providers.'
AS SELECT
  npi,
  provider_name,
  provider_type,
  specialty,
  organization_name,
  tin,
  city,
  state,
  zip,
  __END_AT IS NULL AS is_active,
  __START_AT AS valid_from
FROM silver_providers
QUALIFY row_number() OVER (PARTITION BY npi ORDER BY __START_AT DESC) = 1;
