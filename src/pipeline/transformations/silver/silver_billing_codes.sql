-- Silver: billing code reference as SCD Type 2

-- Typed billing code records read from bronze
CREATE TEMPORARY VIEW billing_codes_changes
COMMENT 'Typed billing code records from bronze_billing_codes'
AS SELECT
  billing_code,
  billing_code_type,
  description,
  category,
  CAST(typical_min_rate AS DECIMAL(12,2)) AS typical_min_rate,
  CAST(typical_max_rate AS DECIMAL(12,2)) AS typical_max_rate,
  CAST(effective_date AS DATE) AS effective_date
FROM STREAM(bronze_billing_codes);

-- Target table (schema inferred from the flow)
CREATE OR REFRESH STREAMING TABLE silver_billing_codes
COMMENT 'Billing code reference with full change history (SCD Type 2)'
TBLPROPERTIES ('delta.enableRowTracking' = 'true');

CREATE FLOW silver_billing_codes_cdc_flow AS AUTO CDC INTO silver_billing_codes
FROM STREAM(billing_codes_changes)
KEYS (billing_code)
SEQUENCE BY effective_date
COLUMNS * EXCEPT (effective_date)
STORED AS SCD TYPE 2;
