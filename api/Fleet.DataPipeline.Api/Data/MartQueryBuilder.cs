// Build fixed, parameterised SQL fragments for the truck cost mart.

using Fleet.DataPipeline.Api.Models;
using Npgsql;
using NpgsqlTypes;

namespace Fleet.DataPipeline.Api.Data;

internal static class MartQueryBuilder
{
    internal static QueryFilter BuildFilter(TruckCostQuery query)
    {
        var clauses = new List<string>();
        var parameters = new List<NpgsqlParameter>();

        if (query.MonthKey is { } monthKey)
        {
            clauses.Add("month_key = @month_key");
            parameters.Add(QueryFilter.Param("month_key", NpgsqlDbType.Integer, monthKey));
        }

        if (query.TruckKey is { Length: > 0 } truckKey)
        {
            clauses.Add("truck_key = @truck_key");
            parameters.Add(QueryFilter.Param("truck_key", NpgsqlDbType.Text, Bound(truckKey, 128)));
        }

        if (query.TruckId is { Length: > 0 } truckId)
        {
            clauses.Add("truck_id = @truck_id");
            parameters.Add(QueryFilter.Param("truck_id", NpgsqlDbType.Text, Bound(truckId, 128)));
        }

        if (query.MonthStartDateFrom is { } fromDate)
        {
            clauses.Add("month_start_date >= @month_start_date_from");
            parameters.Add(
                QueryFilter.Param("month_start_date_from", NpgsqlDbType.Date, fromDate.ToDateTime(TimeOnly.MinValue))
            );
        }

        return clauses.Count == 0
            ? QueryFilter.Empty
            : new QueryFilter(" WHERE " + string.Join(" AND ", clauses), parameters);
    }

    internal static string BuildOrderBy(string? sort) => sort switch
    {
        null or "month_desc" => "month_key DESC, truck_key ASC",
        "cost_desc" => "total_operating_cost DESC NULLS LAST, month_key DESC, truck_key ASC",
        "truck_asc" => "truck_key ASC, month_key DESC",
        _ => throw new ArgumentException("Unsupported sort value.", nameof(sort)),
    };

    private static string Bound(string value, int maxLength) =>
        value.Length > maxLength
            ? throw new ArgumentException($"Filter value must be at most {maxLength} characters.")
            : value;
}
