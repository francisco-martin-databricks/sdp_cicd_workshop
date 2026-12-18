-- Bronze: billing code reference (CSV with header), ingested incrementally with Auto Loader
CREATE OR REFRESH STREAMING TABLE bronze_billing_codes
COMMENT 'Raw billing code reference files from the landing volume'
TBLPROPERTIES ('pipelines.reset.allowed' = 'false')
AS SELECT
  *,
  _metadata.file_path AS _source_file,
  current_timestamp() AS _ingested_at
FROM STREAM read_files(
  '${landing_path}/reference/billing_codes/',
  format => 'csv',
  header => true
);
