# Unity Catalog catalog, marts schema and the BI SQL warehouse.
resource "databricks_catalog" "marts" {
  name    = var.catalog_name
  comment = "Fleet Databricks marts catalog."
}

resource "databricks_schema" "marts" {
  name         = var.schema_name
  catalog_name = databricks_catalog.marts.name
  comment      = "Synced gold marts; publish_marts.py owns the tables."
}

resource "databricks_sql_endpoint" "marts" {
  name                      = "fleet-${var.environment}-marts-warehouse"
  cluster_size              = var.warehouse_cluster_size
  max_num_clusters          = 1
  auto_stop_mins            = var.warehouse_auto_stop_mins
  enable_serverless_compute = false
}
