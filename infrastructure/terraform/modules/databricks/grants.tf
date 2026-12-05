# BI readers may open the schema and query every mart in it.
resource "databricks_grants" "marts_bi" {
  schema = databricks_schema.marts.id

  grant {
    principal  = var.bi_group_name
    privileges = ["USE_SCHEMA", "SELECT"]
  }
}
