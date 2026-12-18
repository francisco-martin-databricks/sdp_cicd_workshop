-- Gold: plan dimension, current version of each plan from silver_plans
CREATE OR REFRESH MATERIALIZED VIEW dim_plan
COMMENT 'Plan dimension keyed by plan_id; current SCD2 version only'
AS SELECT
  plan_id,
  plan_name,
  plan_id_type,
  plan_market_type,
  network_name,
  payer_id,
  payer_name,
  __START_AT AS valid_from
FROM silver_plans
WHERE __END_AT IS NULL;
