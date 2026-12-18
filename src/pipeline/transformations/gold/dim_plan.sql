-- Gold dimension: one row per reporting plan (current version), keyed by plan_id.
CREATE OR REFRESH MATERIALIZED VIEW dim_plan
COMMENT 'Plan dimension (key: plan_id). Current attributes from silver_plans.'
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
