-- Bronze: raw provider directory change feed (UPSERT / DELETE events).
CREATE OR REFRESH STREAMING TABLE bronze_providers_cdc
COMMENT 'Raw provider change events as delivered.'
TBLPROPERTIES ('pipelines.reset.allowed' = 'false')
AS SELECT
  *,
  _metadata.file_path AS _source_file,
  current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/providers_cdc/', format => 'json');
