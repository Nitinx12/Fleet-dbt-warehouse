# Plan-time assertions with a mocked Databricks provider; no workspace needed.
mock_provider "databricks" {}

variables {
  environment   = "dev"
  catalog_name  = "fleet_marts_dev"
  bi_group_name = "fleet_bi"
}

run "catalog_name_matches_input" {
  command = plan

  assert {
    condition     = output.catalog_name == var.catalog_name
    error_message = "catalog name must equal the catalog_name input"
  }
}

run "schema_created_inside_catalog" {
  command = plan

  assert {
    condition     = output.schema_catalog_name == output.catalog_name
    error_message = "marts schema must be created inside the input catalog"
  }
}

run "warehouse_name_includes_environment" {
  command = plan

  assert {
    condition     = strcontains(output.warehouse_name, var.environment)
    error_message = "warehouse name must include the environment"
  }
}

run "bi_group_grant_has_only_use_schema_and_select" {
  command = plan

  assert {
    condition     = output.bi_grant.principal == var.bi_group_name
    error_message = "grant must target the BI group"
  }

  assert {
    condition     = output.bi_grant.privileges == toset(["USE_SCHEMA", "SELECT"])
    error_message = "grant must carry only USE_SCHEMA and SELECT"
  }
}
