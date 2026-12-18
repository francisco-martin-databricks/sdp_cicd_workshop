-- Bronze: raw billing code reference files (CSV with header).
CREATE OR REFRESH STREAMING TABLE bronze_billing_codes
COMMENT 'Raw billing code reference files as delivered.'
TBLPROPERTIES ('pipelines.reset.allowed' = 'false')
AS SELECT
  *,
  _metadata.file_path AS _source_file,
  current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/reference/billing_codes/', format => 'csv', header => true);
