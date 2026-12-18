-- Silver: validated negotiated rates (append-only, every monthly publication is kept).
-- DROP rules remove unusable rows; the WARN rule only counts "zombie" (expired) rates.
CREATE OR REFRESH STREAMING TABLE silver_negotiated_rates (
  CONSTRAINT valid_rate EXPECT (negotiated_rate IS NOT NULL AND negotiated_rate > 0) ON VIOLATION DROP ROW,
  CONSTRAINT valid_npi EXPECT (provider_npi IS NOT NULL AND provider_npi RLIKE '^[0-9]{10}$') ON VIOLATION DROP ROW,
  CONSTRAINT valid_billing_code EXPECT (
    (billing_code_type = 'CPT' AND billing_code RLIKE '^[0-9]{5}$')
    OR (billing_code_type = 'HCPCS' AND billing_code RLIKE '^[A-Z][0-9]{4}$')
  ) ON VIOLATION DROP ROW,
  CONSTRAINT plausible_rate EXPECT (negotiated_rate < 100000) ON VIOLATION DROP ROW,
  CONSTRAINT not_expired EXPECT (expiration_date >= last_updated_on)
)
COMMENT 'Validated negotiated rates: one row per plan, billing code, provider and monthly publication.'
TBLPROPERTIES ('delta.enableRowTracking' = 'true')
AS SELECT * FROM STREAM(rates_exploded);
