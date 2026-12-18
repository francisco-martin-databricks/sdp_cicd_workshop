-- Silver: reporting plans as SCD Type 2

-- Typed plan records read from bronze
CREATE TEMPORARY VIEW plans_changes
COMMENT 'Typed reporting-plan records from bronze_plans'
AS SELECT
  plan_id,
  plan_name,
  plan_id_type,
  plan_market_type,
  network_name,
  payer_id,
  reporting_entity_name AS payer_name,
  CAST(last_updated_on AS DATE) AS last_updated_on
FROM STREAM(bronze_plans);

-- Target table (schema inferred from the flow)
CREATE OR REFRESH STREAMING TABLE silver_plans
COMMENT 'Reporting plans with full change history (SCD Type 2)'
TBLPROPERTIES ('delta.enableRowTracking' = 'true');

CREATE FLOW silver_plans_cdc_flow AS AUTO CDC INTO silver_plans
FROM STREAM(plans_changes)
KEYS (plan_id)
SEQUENCE BY last_updated_on
COLUMNS * EXCEPT (last_updated_on)
STORED AS SCD TYPE 2;
