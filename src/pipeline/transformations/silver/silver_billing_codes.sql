-- Silver: billing code reference with full history (AUTO CDC, SCD Type 2).
CREATE TEMPORARY VIEW billing_code_changes AS
SELECT
  billing_code, billing_code_type, description, category,
  CAST(typical_min_rate AS DECIMAL(12, 2)) AS typical_min_rate,
  CAST(typical_max_rate AS DECIMAL(12, 2)) AS typical_max_rate,
  CAST(effective_date AS DATE) AS effective_date
FROM STREAM(bronze_billing_codes);

CREATE OR REFRESH STREAMING TABLE silver_billing_codes
COMMENT 'Billing code reference history (SCD Type 2). Current rows have __END_AT IS NULL.'
TBLPROPERTIES ('delta.enableRowTracking' = 'true');

CREATE FLOW silver_billing_codes_flow AS AUTO CDC INTO silver_billing_codes
FROM STREAM(billing_code_changes)
KEYS (billing_code)
SEQUENCE BY effective_date
COLUMNS * EXCEPT (effective_date)
STORED AS SCD TYPE 2;
