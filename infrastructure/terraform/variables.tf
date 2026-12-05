# Inputs that differ per environment; see terraform.tfvars.example.
variable "environment" {
  type        = string
  description = "Deployment environment (dev, ci or prod) embedded in the warehouse name."

  validation {
    condition     = contains(["dev", "ci", "prod"], var.environment)
    error_message = "environment must be one of: dev, ci, prod."
  }
}

variable "catalog_name" {
  type        = string
  description = "Unity Catalog catalog that receives the synced gold marts."
}

variable "marts_schema_name" {
  type        = string
  description = "Schema created inside catalog_name for the BI marts."
  default     = "marts"
}

variable "bi_group_name" {
  type        = string
  description = "Existing Databricks group or service principal granted USE_SCHEMA and SELECT on the marts schema; null disables the grant."
  default     = null

  validation {
    condition     = var.bi_group_name == null || trimspace(coalesce(var.bi_group_name, "")) != ""
    error_message = "bi_group_name must be null or a non-empty, non-whitespace existing Databricks group or service principal."
  }
}

variable "warehouse_cluster_size" {
  type        = string
  description = "SQL warehouse cluster size accepted by databricks_sql_endpoint."
  default     = "2X-Small"

  validation {
    condition = contains([
      "2X-Small",
      "X-Small",
      "Small",
      "Medium",
      "Large",
      "X-Large",
      "2X-Large",
      "3X-Large",
      "4X-Large",
      "5X-Large",
    ], var.warehouse_cluster_size)
    error_message = "warehouse_cluster_size must be a databricks_sql_endpoint cluster size."
  }
}

variable "warehouse_auto_stop_mins" {
  type        = number
  description = "Idle minutes before the SQL warehouse stops; 0 disables auto-stop."
  default     = 10

  validation {
    condition     = var.warehouse_auto_stop_mins >= 0
    error_message = "warehouse_auto_stop_mins must be zero or greater."
  }
}
