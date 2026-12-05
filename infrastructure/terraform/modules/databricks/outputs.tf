output "catalog_name" {
  description = "Name of the Unity Catalog catalog."
  value       = databricks_catalog.marts.name
}

output "schema_full_name" {
  description = "Full name of the marts schema in catalog.schema form."
  value       = databricks_schema.marts.id
}

output "schema_catalog_name" {
  description = "Catalog that contains the marts schema."
  value       = databricks_schema.marts.catalog_name
}

output "warehouse_id" {
  description = "ID of the BI SQL warehouse."
  value       = databricks_sql_endpoint.marts.id
}

output "warehouse_name" {
  description = "Name of the BI SQL warehouse."
  value       = databricks_sql_endpoint.marts.name
}

output "bi_group_name" {
  description = "Group holding USE_SCHEMA and SELECT on the marts schema; null when no grant is created."
  value       = var.bi_group_name
}

output "bi_grant" {
  description = "Principal and privileges granted on the marts schema; null when no grant is created."
  value       = try(one(databricks_grants.marts_bi[0].grant), null)
}
