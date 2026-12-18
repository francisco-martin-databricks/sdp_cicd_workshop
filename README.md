# SDP + CI/CD workshop

Build a **Lakeflow Spark Declarative Pipeline (SDP)** with **Genie Code**, then promote it from **Dev to Prod** with **Declarative Automation Bundles** (formerly Databricks Asset Bundles), from your terminal or from GitHub Actions.

The data is synthetic and follows the public CMS *Transparency in Coverage* file format: payer negotiated rates, reporting plans, a provider directory change feed and a billing code reference.

## What you build

```
sdp_cicd_workshop_data_generator (job)
          │  writes one month of files per run
          ▼
 UC volume landing/   rates/  plans/  providers_cdc/  reference/billing_codes/
          │  Auto Loader
          ▼
 Bronze   4 streaming tables: append-only, protected from full refresh
 Silver   validated rates + quarantine table (expectations)
          providers, plans, billing codes with full history (AUTO CDC, SCD Type 2)
 Gold     star schema: dim_provider, dim_plan, dim_billing_code, fact_negotiated_rate
          (materialized views with incremental refresh)
```

## Start here

Follow **[INSTRUCTIONS.md](INSTRUCTIONS.md)**. It takes about 45 minutes.

## Repository layout

| Path | What it is |
|---|---|
| `INSTRUCTIONS.md` | Step-by-step guide with the Genie Code prompts |
| `resources/data_generator.job.yml` | Job that writes one month of synthetic files per run |
| `src/data_generator/generate_data.py` | The generator (standard library + PySpark only) |
| `databricks.yml`, `resources/pipeline.yml` | Bundle and pipeline config, created in Step 1 |
| `src/pipeline/transformations/` | Pipeline SQL, created with Genie Code in Steps 3–6 |

## Branches

| Branch | Contents |
|---|---|
| `main` | Starting point: data generator and instructions |
| `solution` | Finished bundle and pipeline (the expected result of Steps 1–6) |
| `solution-prod-change` | `solution` plus the data quality rule promoted in Step 8 |

## About the data

Everything is generated. Payer, plan, provider and organization names are invented. NPIs start with `9` and TINs with `00-`, so they never match real identifiers. Billing code descriptions are generic wording written for this project.
