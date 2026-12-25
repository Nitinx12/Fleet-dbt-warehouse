// Build fixed, parameterised SQL fragments for the batch summary view.

using Fleet.DataPipeline.Api.Models;
using Npgsql;
using NpgsqlTypes;

namespace Fleet.DataPipeline.Api.Data;

internal static class PipelineRunQueryBuilder
{
    internal static QueryFilter BuildFilter(PipelineRunQuery query)
    {
        var clauses = new List<string>();
        var parameters = new List<NpgsqlParameter>();

        if (query.PipelineName is { Length: > 0 } pipelineName)
        {
            clauses.Add("pipeline_name = @pipeline_name");
            parameters.Add(
                QueryFilter.Param("pipeline_name", NpgsqlDbType.Text, Bound(pipelineName, 128))
            );
        }

        if (query.Status is { Length: > 0 } status)
        {
            clauses.Add("status = @status");
            parameters.Add(QueryFilter.Param("status", NpgsqlDbType.Text, Bound(status, 32)));
        }

        return clauses.Count == 0
            ? QueryFilter.Empty
            : new QueryFilter(" WHERE " + string.Join(" AND ", clauses), parameters);
    }

    internal static string BuildOrderBy(string? sort) => sort switch
    {
        null or "started_desc" => "started_at DESC NULLS LAST, batch_id DESC",
        "started_asc" => "started_at ASC NULLS LAST, batch_id DESC",
        "batch_desc" => "batch_id DESC",
        _ => throw new ArgumentException("Unsupported sort value.", nameof(sort)),
    };

    private static string Bound(string value, int maxLength) =>
        value.Length > maxLength
            ? throw new ArgumentException($"Filter value must be at most {maxLength} characters.")
            : value;
}
