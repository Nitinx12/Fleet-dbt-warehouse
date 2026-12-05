# BI readers may open the schema and query every mart in it.
resource "databricks_grants" "marts_bi" {
  count = var.bi_group_name == null ? 0 : 1

  schema = databricks_schema.marts.id

  grant {
    principal  = var.bi_group_name
    privileges = ["USE_SCHEMA", "SELECT"]
  }
}
