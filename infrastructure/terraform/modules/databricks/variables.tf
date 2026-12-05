# Inputs for the single-environment Databricks module.
variable "environment" {
  type        = string
  description = "Deployment environment embedded in the warehouse name."
}

variable "catalog_name" {
  type        = string
  description = "Unity Catalog catalog that receives the synced gold marts."
}

variable "schema_name" {
  type        = string
  description = "Schema created inside the catalog for the BI marts."
}

variable "bi_group_name" {
  type        = string
  description = "Existing Databricks group granted USE_SCHEMA and SELECT on the schema; null disables the grant."
  default     = null
}

variable "warehouse_cluster_size" {
  type        = string
  description = "SQL warehouse cluster size accepted by databricks_sql_endpoint."
}

variable "warehouse_auto_stop_mins" {
  type        = number
  description = "Idle minutes before the SQL warehouse stops; 0 disables auto-stop."
}
