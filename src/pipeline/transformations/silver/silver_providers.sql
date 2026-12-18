-- Silver: provider directory with full history (AUTO CDC, SCD Type 2).
-- Each change creates a new version; __START_AT / __END_AT show when it was valid.
CREATE TEMPORARY VIEW provider_changes AS
SELECT
  npi, provider_name, provider_type, specialty, organization_name, tin, city, state, zip,
  operation,
  CAST(sequence_ts AS TIMESTAMP) AS sequence_ts
FROM STREAM(bronze_providers_cdc);

CREATE OR REFRESH STREAMING TABLE silver_providers
COMMENT 'Provider directory history (SCD Type 2). Current rows have __END_AT IS NULL.'
TBLPROPERTIES ('delta.enableRowTracking' = 'true');

CREATE FLOW silver_providers_flow AS AUTO CDC INTO silver_providers
FROM STREAM(provider_changes)
KEYS (npi)
APPLY AS DELETE WHEN operation = 'DELETE'
SEQUENCE BY sequence_ts
COLUMNS * EXCEPT (operation, sequence_ts)
STORED AS SCD TYPE 2;
