# Terraform and provider constraints for the Databricks platform layer.
terraform {
  required_version = ">= 1.7.0"

  required_providers {
    databricks = {
      source  = "databricks/databricks"
      version = "= 1.146.0"
    }
  }
}
