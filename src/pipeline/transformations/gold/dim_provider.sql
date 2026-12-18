-- Gold: provider dimension, one row per npi (latest version from silver_providers)
CREATE OR REFRESH MATERIALIZED VIEW dim_provider
COMMENT 'Provider dimension keyed by npi; latest SCD2 version, is_active = false for deleted providers'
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
