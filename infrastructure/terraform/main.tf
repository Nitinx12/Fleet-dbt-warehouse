# Databricks platform objects: catalog, marts schema, SQL warehouse, BI grants.
module "databricks" {
  source = "./modules/databricks"

  environment              = var.environment
  catalog_name             = var.catalog_name
  schema_name              = var.marts_schema_name
  bi_group_name            = var.bi_group_name
  warehouse_cluster_size   = var.warehouse_cluster_size
  warehouse_auto_stop_mins = var.warehouse_auto_stop_mins
}
