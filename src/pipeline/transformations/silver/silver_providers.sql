-- Silver: provider directory as SCD Type 2, built from the provider CDC feed

-- Typed change events read from bronze
CREATE TEMPORARY VIEW providers_changes
COMMENT 'Typed provider change events from bronze_providers_cdc'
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
  operation,
  CAST(sequence_ts AS TIMESTAMP) AS sequence_ts
FROM STREAM(bronze_providers_cdc);

-- Target table (schema inferred from the flow)
CREATE OR REFRESH STREAMING TABLE silver_providers
COMMENT 'Provider directory with full change history (SCD Type 2)'
TBLPROPERTIES ('delta.enableRowTracking' = 'true');

CREATE FLOW silver_providers_cdc_flow AS AUTO CDC INTO silver_providers
FROM STREAM(providers_changes)
KEYS (npi)
APPLY AS DELETE WHEN operation = 'DELETE'
SEQUENCE BY sequence_ts
COLUMNS * EXCEPT (operation, sequence_ts)
STORED AS SCD TYPE 2;
