# Provider requirement the module declares for itself; the root pins the version.
terraform {
  required_providers {
    databricks = {
      source  = "databricks/databricks"
      version = ">= 1.146.0"
    }
  }
}
