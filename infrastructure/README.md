# Infrastructure (Terraform)

**Purpose:** provision the Databricks platform objects the marts need, and nothing else.

**Audience:** operators connecting Terraform to a Databricks workspace.

[Back to README](../README.md)

Terraform owns the platform layer in `terraform/`: one Unity Catalog catalog, one
`marts` schema inside it, one SQL warehouse for BI, and optional schema grants
that let a BI group read. Everything inside the schemas stays with dbt and
`scripts/publish_marts.py`.

## What Terraform owns

| Object | Resource | Name |
|---|---|---|
| Unity Catalog catalog | `databricks_catalog` | `catalog_name` from the environment tfvars |
| Marts schema | `databricks_schema` | `marts_schema_name` (default `marts`) |
| SQL warehouse | `databricks_sql_endpoint` | `fleet-<environment>-marts-warehouse` |
| Schema grants | `databricks_grants` | optional; `USE_SCHEMA` and `SELECT` for `bi_group_name` when set |

## What Terraform does not own

- **Tables, views and data.** `scripts/publish_marts.py` writes the marts into the
  schema; dbt owns every model in Postgres and never runs here.
- **`control` and `audit` objects.** They live in Postgres and are created by
  `sql/scripts/*` through `make db-init` / `make db-init-audit`.
- **The BI group.** `bi_group_name` is optional (default `null`); when set it must
  already exist in the workspace, Terraform only grants to it, and no group is
  created. Unset means no grant. `databricks_grants` is authoritative for the
  schema, so once a real group is set, grants managed outside Terraform on that
  schema are overwritten.
- **Kafka, Postgres, networking and storage.** Out of scope for this layer.

## Requirements

- Terraform `>= 1.7.0` (see `terraform/versions.tf`); the Databricks provider is
  pinned there and locked in `terraform/.terraform.lock.hcl`.
- `DATABRICKS_HOST` and `DATABRICKS_TOKEN` in the environment (or in `.env`, which
  the Makefile includes). The provider reads only these two variables — never put
  a host, token or workspace id in a `.tfvars` file.
- A token that may create a catalog, a schema and a SQL warehouse, and (if
  `bi_group_name` is set) grant privileges on the schema.

## Layout

```text
infrastructure/terraform/
├── versions.tf / providers.tf      # Terraform and provider constraints, env-only auth
├── variables.tf / main.tf / outputs.tf
├── terraform.tfvars.example        # example values, copy per environment
├── environments/dev.tfvars         # dev values (names only, no credentials)
├── modules/databricks/             # catalog, schema, warehouse, grants
└── tests/                          # terraform test runs with a mocked provider
```

## Commands

Every command is a Make target; `make help` is the authoritative list.

| Target | What it does |
|---|---|
| `make tf-init` | `terraform init` in `infrastructure/terraform` (local state) |
| `make tf-fmt` | `terraform fmt -check -recursive` |
| `make tf-validate` | `init -backend=false`, `fmt -check`, `validate` and `terraform test`; needs no credentials |
| `make tf-plan ENV=dev` | writes `infrastructure/terraform/dev.tfplan`; needs `DATABRICKS_HOST` and `DATABRICKS_TOKEN` |
| `make tf-apply ENV=dev` | applies the saved plan; refuses to run without `CONFIRM=yes` |
| `make tf-destroy ENV=dev` | destroys the ENV resources; refuses to run without `CONFIRM=yes` |
| `make tf-output` | prints the Terraform outputs |

`ENV` selects `environments/<env>.tfvars` and the plan file name; only
`environments/dev.tfvars` is tracked. `plan` and `apply` need a real workspace;
`validate` does not.

## Tests

`terraform test` runs `tests/databricks.tftest.hcl` against a `mock_provider`, so
it needs no workspace. It asserts that the catalog name equals the input, the
schema sits inside that catalog, the warehouse name includes the environment, that
the optional grant targets `bi_group_name` with exactly `USE_SCHEMA` and `SELECT`,
and that no grant is created when `bi_group_name` is unset. `make tf-validate`
runs it.

## State

State is **local only**: `infrastructure/terraform/terraform.tfstate` (gitignored,
never commit it). No remote backend is configured, so state cannot be shared — do
not run `tf-plan`/`tf-apply` from two machines at once, and expect to rebuild state
with `terraform import` if the file is lost. A remote backend is a deliberate
follow-up, not an oversight.
