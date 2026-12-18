-- Silver: reporting plans with full history (AUTO CDC, SCD Type 2).
-- Payers republish every plan each month; only real changes create a new version.
CREATE TEMPORARY VIEW plan_changes AS
SELECT
  plan_id, plan_name, plan_id_type, plan_market_type, network_name,
  payer_id,
  reporting_entity_name AS payer_name,
  CAST(last_updated_on AS DATE) AS last_updated_on
FROM STREAM(bronze_plans);

CREATE OR REFRESH STREAMING TABLE silver_plans
COMMENT 'Reporting plan history (SCD Type 2). Current rows have __END_AT IS NULL.'
TBLPROPERTIES ('delta.enableRowTracking' = 'true');

CREATE FLOW silver_plans_flow AS AUTO CDC INTO silver_plans
FROM STREAM(plan_changes)
KEYS (plan_id)
SEQUENCE BY last_updated_on
COLUMNS * EXCEPT (last_updated_on)
STORED AS SCD TYPE 2;
