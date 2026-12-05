output "catalog_name" {
  description = "Name of the Unity Catalog catalog managed here."
  value       = module.databricks.catalog_name
}

output "schema_full_name" {
  description = "Full name of the marts schema in catalog.schema form."
  value       = module.databricks.schema_full_name
}

output "schema_catalog_name" {
  description = "Catalog that contains the marts schema."
  value       = module.databricks.schema_catalog_name
}

output "warehouse_id" {
  description = "ID of the BI SQL warehouse."
  value       = module.databricks.warehouse_id
}

output "warehouse_name" {
  description = "Name of the BI SQL warehouse."
  value       = module.databricks.warehouse_name
}

output "bi_group_name" {
  description = "Group holding USE_SCHEMA and SELECT on the marts schema; null when no grant is created."
  value       = module.databricks.bi_group_name
}

output "bi_grant" {
  description = "Principal and privileges granted on the marts schema; null when no grant is created."
  value       = module.databricks.bi_grant
}
