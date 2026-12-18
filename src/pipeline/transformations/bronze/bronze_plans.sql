-- Bronze: reporting plans (JSON), ingested incrementally with Auto Loader
CREATE OR REFRESH STREAMING TABLE bronze_plans
COMMENT 'Raw reporting-plan files from the landing volume'
TBLPROPERTIES ('pipelines.reset.allowed' = 'false')
AS SELECT
  *,
  _metadata.file_path AS _source_file,
  current_timestamp() AS _ingested_at
FROM STREAM read_files(
  '${landing_path}/plans/',
  format => 'json'
);
