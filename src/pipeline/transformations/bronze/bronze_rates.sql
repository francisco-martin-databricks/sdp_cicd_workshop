-- Bronze: raw negotiated-rate files, ingested incrementally with Auto Loader.
-- Append-only and protected from full refresh, so raw history is never lost.
CREATE OR REFRESH STREAMING TABLE bronze_rates
COMMENT 'Raw in-network negotiated-rate files as delivered (one row per plan + billing code).'
TBLPROPERTIES ('pipelines.reset.allowed' = 'false')
AS SELECT
  *,
  _metadata.file_path AS _source_file,
  current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/rates/', format => 'json');
