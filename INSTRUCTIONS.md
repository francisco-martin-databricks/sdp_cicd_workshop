# Instructions

You will build a pipeline with Genie Code, run it in **Dev**, then promote it to **Prod**.
Each step has a prompt to paste into Genie Code and a quick check.

If Genie Code's output ever differs from what you expect, compare it with the `solution` branch.

## Before you start

- A Databricks workspace with serverless compute, Unity Catalog and Genie Code enabled.
- A catalog where you can create schemas (`USE CATALOG` + `CREATE SCHEMA`).
- Your own copy of this repository (fork or import), cloned into a workspace **Git folder**
  (Workspace → Create → Git folder).
- Optional, for the terminal path: the [Databricks CLI](https://docs.databricks.com/aws/en/dev-tools/cli/install) (v1.0 or later).

---

## Step 1. Set up the bundle

The bundle (`databricks.yml`) is the base of everything: it defines the Dev and Prod environments and deploys the job and the pipeline.

1. Open your Git folder and open the **Genie Code** panel (Agent mode).
2. Paste this prompt and answer Genie Code's questions:

```text
Set up a Declarative Automation Bundle at the root of this folder.

Before you write any file, ask me for:
1. the Unity Catalog catalog to use
2. the schema for the dev target
3. the schema for the prod target
Wait for my answers.

Then create:
- databricks.yml with:
  - bundle name: sdp_cicd_workshop
  - include: resources/*.yml
  - variables: catalog, schema, and volume (default: landing)
  - target dev: mode development, default target, with my catalog and dev schema
  - target prod: mode production, workspace root_path
    /Workspace/Users/${workspace.current_user.userName}/.bundle/${bundle.name}/${bundle.target},
    with my catalog and prod schema
- resources/pipeline.yml with a pipeline named sdp_cicd_workshop_price_transparency_pipeline
  (use the same name for the resource key):
  - serverless, triggered (not continuous), catalog ${var.catalog}, schema ${var.schema}
  - root_path ../src/pipeline
  - libraries: glob ../src/pipeline/transformations/**
  - configuration: landing_path = /Volumes/${var.catalog}/${var.schema}/${var.volume}

Do not change resources/data_generator.job.yml.
```

3. **Deploy to Dev**: open `databricks.yml` → **Deployments** icon → target **dev** → **Deploy**.
   Deploy Dev from the workspace (not the terminal) so the pipeline editor edits the files in your Git folder.
4. **Generate the first month of data**: in **Bundle resources**, click ▶ next to `sdp_cicd_workshop_data_generator`.

**Check:** the volume `<catalog>.<dev schema>.landing` has the folders `rates`, `plans`, `providers_cdc` and `reference/billing_codes`.
The run output lists the bad records it injected (`injected_issues`). You compare them in Step 7.

---

## Step 2. Look at the raw data

Run this in the SQL editor (replace the catalog and schema):

```sql
SELECT * FROM read_files('/Volumes/<catalog>/<dev schema>/landing/rates/', format => 'json') LIMIT 5;
```

Each row is one plan + billing code, with a nested `negotiated_rates` array (one entry per provider).

---

## Step 3. Bronze: ingest the files

Open the pipeline **[dev &lt;your name&gt;] sdp_cicd_workshop_price_transparency_pipeline** (Jobs & Pipelines). It opens in the Lakeflow Pipelines Editor. Open Genie Code and paste:

```text
In transformations/bronze, create four SQL streaming tables, one file each, that ingest
files incrementally with Auto Loader (STREAM read_files) using the landing_path parameter:
- bronze_rates from ${landing_path}/rates/ (JSON)
- bronze_plans from ${landing_path}/plans/ (JSON)
- bronze_providers_cdc from ${landing_path}/providers_cdc/ (JSON)
- bronze_billing_codes from ${landing_path}/reference/billing_codes/ (CSV with header)
Keep all source columns, and add _source_file from _metadata.file_path and _ingested_at
as current_timestamp().
Set TBLPROPERTIES ('pipelines.reset.allowed' = 'false') on every table.
```

**Check:** four files in `transformations/bronze`. A **Dry run** succeeds.

Why `pipelines.reset.allowed = false`? Bronze is your raw history. If someone runs a full refresh, these tables are not wiped, even if the source files are gone.

---

## Step 4. Silver: validate the rates

Expectations keep bad rows out of silver; the quarantine table keeps them for review.

```text
In transformations/silver, create:

1. A temporary view rates_exploded that reads STREAM(bronze_rates) and explodes
   negotiated_rates into one row per rate. Columns: payer_id, reporting_entity_name AS payer_name,
   plan_id, last_updated_on as DATE, billing_code_type, billing_code, and from each rate:
   provider_npi, tin, negotiated_type, negotiated_rate as DECIMAL(12,2), billing_class,
   service_setting, expiration_date as DATE. Keep _source_file and _ingested_at.

2. A streaming table silver_negotiated_rates from STREAM(rates_exploded) with
   TBLPROPERTIES ('delta.enableRowTracking' = 'true') and these expectations:
   - valid_rate: negotiated_rate IS NOT NULL AND negotiated_rate > 0 (drop row)
   - valid_npi: provider_npi IS NOT NULL AND provider_npi RLIKE '^[0-9]{10}$' (drop row)
   - valid_billing_code: (billing_code_type = 'CPT' AND billing_code RLIKE '^[0-9]{5}$')
     OR (billing_code_type = 'HCPCS' AND billing_code RLIKE '^[A-Z][0-9]{4}$') (drop row)
   - not_expired: expiration_date >= last_updated_on (warn only)

3. A streaming table silver_rates_quarantine from STREAM(rates_exploded) that keeps only the
   rows failing at least one of the three drop rules, with a failed_rules array column that
   names the rules each row failed.

One file per dataset.
```

**Check:** three new files. The three drop rules appear in both tables.

---

## Step 5. Silver: keep history with AUTO CDC (SCD Type 2)

AUTO CDC applies inserts, updates and deletes in order, and keeps every version of each record.

```text
In transformations/silver, create three SCD Type 2 tables with AUTO CDC, one file each.
In each file: a temporary view that reads the bronze table with STREAM() and selects and
casts the columns, an empty streaming table with
TBLPROPERTIES ('delta.enableRowTracking' = 'true'), and a
CREATE FLOW ... AS AUTO CDC INTO ... STORED AS SCD TYPE 2.

- silver_providers from bronze_providers_cdc
  columns: npi, provider_name, provider_type, specialty, organization_name, tin, city, state,
  zip, operation, sequence_ts cast to TIMESTAMP
  keys npi, sequence by sequence_ts, apply as delete when operation = 'DELETE',
  exclude operation and sequence_ts from the target columns
- silver_plans from bronze_plans
  columns: plan_id, plan_name, plan_id_type, plan_market_type, network_name, payer_id,
  reporting_entity_name AS payer_name, last_updated_on cast to DATE
  keys plan_id, sequence by last_updated_on, exclude last_updated_on from the target columns
- silver_billing_codes from bronze_billing_codes
  columns: billing_code, billing_code_type, description, category, typical_min_rate and
  typical_max_rate as DECIMAL(12,2), effective_date cast to DATE
  keys billing_code, sequence by effective_date, exclude effective_date from the target columns
```

**Check:** each file has a view, a table and a flow. History tables get `__START_AT` and `__END_AT` columns.

---

## Step 6. Gold: the star schema

Three dimensions and one fact, as materialized views. On serverless they refresh incrementally: only changed rows are processed.

```text
In transformations/gold, create a star schema as SQL materialized views, one file each.
Use natural keys (no identity columns).

- dim_provider: one row per npi with the latest version from silver_providers
  (QUALIFY row_number() OVER (PARTITION BY npi ORDER BY __START_AT DESC) = 1),
  all provider columns, is_active = (__END_AT IS NULL), valid_from = __START_AT
- dim_plan: current rows of silver_plans (__END_AT IS NULL), all plan columns,
  valid_from = __START_AT
- dim_billing_code: current rows of silver_billing_codes (__END_AT IS NULL), all code columns,
  valid_from = __START_AT
- fact_negotiated_rate from silver_negotiated_rates with: plan_id, billing_code,
  provider_npi AS npi, last_updated_on AS publication_month, negotiated_type, billing_class,
  service_setting, negotiated_rate, previous_rate (LAG of negotiated_rate partitioned by plan_id,
  billing_code, provider_npi, negotiated_type, billing_class, service_setting, ordered by
  last_updated_on), rate_change = negotiated_rate - previous_rate, expiration_date,
  is_expired = expiration_date < publication_month
```

**Check:** four files in `transformations/gold`.

---

## Step 7. Run it and see the patterns

Run the SQL below in the SQL editor with your dev catalog and schema selected.

1. Click **Run pipeline**. The graph shows bronze → silver → gold.
2. **Data quality:** select `silver_negotiated_rates` in the graph to see rows dropped and warned per rule, or run:

```sql
SELECT e.name AS rule, sum(e.failed_records) AS failed_records
FROM (
  SELECT explode(from_json(details:flow_progress:data_quality:expectations,
                           'array<struct<name:string, failed_records:bigint>>')) AS e
  FROM event_log(TABLE(silver_negotiated_rates))
  WHERE event_type = 'flow_progress'
)
GROUP BY e.name;
```

   The counts match the `injected_issues` in the `sdp_cicd_workshop_data_generator` output. Rejected rows are in `silver_rates_quarantine`.

3. **Incremental ingestion:** run `sdp_cicd_workshop_data_generator` again (each run writes the next month), then **Run pipeline**. Bronze reads only the new files.
4. **History (SCD Type 2):** every version of the providers that changed:

```sql
SELECT npi, specialty, organization_name, state, __START_AT, __END_AT
FROM silver_providers
WHERE npi IN (SELECT npi FROM silver_providers GROUP BY npi HAVING count(*) > 1)
ORDER BY npi, __START_AT;
```

5. **Incremental refresh of gold:** on the second run, the materialized views process only the changes (`INCREMENTALIZATION_STATUS_INCREMENTAL`). The first run is always a full computation.

```sql
SELECT timestamp, origin.flow_name AS table_name,
       details:planning_information:incrementalization_status AS refresh
FROM event_log(TABLE(fact_negotiated_rate))
WHERE event_type = 'planning_information'
ORDER BY timestamp DESC;
```

6. **Full-refresh protection:** click **Run pipeline with full table refresh**. Silver and gold are rebuilt from bronze; bronze keeps its rows and does not re-read the files.
7. **Use the star schema:** median rate by billing code and payer:

```sql
SELECT c.category, c.description, p.payer_name,
       percentile_approx(f.negotiated_rate, 0.5) AS median_rate,
       count(DISTINCT f.npi) AS providers
FROM fact_negotiated_rate f
JOIN dim_billing_code c USING (billing_code)
JOIN dim_plan p USING (plan_id)
WHERE f.publication_month = (SELECT max(publication_month) FROM fact_negotiated_rate)
GROUP BY ALL
ORDER BY c.category, c.description, p.payer_name;
```

8. **Spot the problem:** the highest rates are placeholder values that no rule catches yet:

```sql
SELECT * FROM fact_negotiated_rate ORDER BY negotiated_rate DESC LIMIT 10;
```

---

## Step 8. Make a change and promote it from Dev to Prod

### 8.1 Make the change in Dev

1. Save your work so far: Git folder → **Git…** → **Commit & Push** to `main`.
2. Create a branch: **Git…** → **Create branch** → `feature/plausible-rate`.
3. In the pipeline editor, paste:

```text
Add a drop row expectation plausible_rate: negotiated_rate < 100000 to
silver_negotiated_rates, and add the same rule to the failed_rules logic of
silver_rates_quarantine. Do not change anything else.
```

4. New rules apply to new data only. Rebuild the two tables from bronze, which still has all the data: in the graph, open the ⋮ menu of `silver_negotiated_rates` and `silver_rates_quarantine` → **Select table for refresh**, then click **Run with full refresh**. Then click **Run pipeline** so gold picks up the change.

**Check:** `SELECT max(negotiated_rate) FROM fact_negotiated_rate` is below 100,000, and `silver_rates_quarantine` has rows with `plausible_rate` in `failed_rules`.

5. Commit and push the branch (**Git…** → **Commit & Push**), open a pull request, review it and merge it into `main`.

### 8.2 Deploy to Prod from your terminal

```bash
git checkout main && git pull
databricks bundle validate -t prod
databricks bundle deploy -t prod
databricks bundle run sdp_cicd_workshop_data_generator -t prod        # writes the next month of data
databricks bundle run sdp_cicd_workshop_price_transparency_pipeline -t prod
```

If Prod already ran before the new rule, rebuild the two silver tables once, then refresh gold:

```bash
databricks bundle run sdp_cicd_workshop_price_transparency_pipeline -t prod \
  --full-refresh "silver_negotiated_rates silver_rates_quarantine"
databricks bundle run sdp_cicd_workshop_price_transparency_pipeline -t prod
```

**Dev vs Prod in one line:** `dev` deploys a personal copy (`[dev <you>]` prefix, your schema). `prod` deploys one shared copy to the prod schema, and nobody can edit it in the UI.

### 8.3 Deploy to Prod from GitHub Actions

Recommended: deploy Prod as a **service principal**, not as a person.

1. **Create a service principal** and an **OAuth secret** for it.
   [Docs](https://docs.databricks.com/aws/en/admin/users-groups/manage-service-principals) ·
   [OAuth for service principals](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-m2m)
2. **Grant it access** to the catalog (`USE CATALOG`, `CREATE SCHEMA`) and to the prod schema.
3. **Run Prod as the service principal.** In `databricks.yml`, under the `prod` target:

```yaml
    run_as:
      service_principal_name: <service-principal-application-id>
```

4. **Add GitHub secrets** (repo → Settings → Secrets and variables → Actions):
   `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID`, `DATABRICKS_CLIENT_SECRET`.
5. **Add the workflow** `.github/workflows/deploy.yml`: validate on every pull request, deploy and run Prod on every merge to `main`.

```yaml
name: bundle-deploy
on:
  pull_request:
    branches: [main]
  push:
    branches: [main]

env:
  DATABRICKS_HOST: ${{ secrets.DATABRICKS_HOST }}
  DATABRICKS_CLIENT_ID: ${{ secrets.DATABRICKS_CLIENT_ID }}
  DATABRICKS_CLIENT_SECRET: ${{ secrets.DATABRICKS_CLIENT_SECRET }}

jobs:
  validate:
    if: github.event_name == 'pull_request'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: databricks/setup-cli@main
      - run: databricks bundle validate -t prod

  deploy-prod:
    if: github.event_name == 'push'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: databricks/setup-cli@main
      - run: databricks bundle deploy -t prod
      - run: databricks bundle run sdp_cicd_workshop_price_transparency_pipeline -t prod
```

6. **Protect `main`**: require a pull request, one approval and a passing `validate` check.
   [GitHub docs](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)

More: [CI/CD with GitHub Actions](https://docs.databricks.com/aws/en/dev-tools/ci-cd/github) ·
[Workload identity federation](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-federation) (no stored secret, an alternative to step 1).

---

## Clean up

```bash
databricks bundle destroy -t dev
databricks bundle destroy -t prod
```

Then drop the dev and prod schemas if you no longer need the data. To start over, do the same and go back to Step 1.3.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Genie Code's code differs from the steps | Compare with the `solution` branch, or ask Genie Code to fix the difference |
| `Cannot create streaming table from batch query` | Read files with `STREAM read_files(...)` |
| A new rule doesn't affect old rows | Full refresh the silver tables (Step 8.1) |
| Full refresh doesn't empty bronze | Expected: `pipelines.reset.allowed = false` protects it |
| `PERMISSION_DENIED` on deploy | You need `USE CATALOG` and `CREATE SCHEMA` on the catalog |
