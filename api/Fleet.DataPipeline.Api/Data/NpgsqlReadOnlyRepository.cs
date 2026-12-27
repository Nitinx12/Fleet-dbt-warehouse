// Parameterised read-only queries over the marts schema and audit view.

using System.Data.Common;
using Fleet.DataPipeline.Api.Configuration;
using Fleet.DataPipeline.Api.Models;
using Npgsql;
using NpgsqlTypes;

namespace Fleet.DataPipeline.Api.Data;

public sealed class NpgsqlReadOnlyRepository(
    IDbConnectionFactory connectionFactory,
    DatabaseOptions options) : IPipelineReadRepository
{
    internal const string BeginReadOnlySql =
        "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY";

    private const string MartTable = "mart_truck_cost_monthly";

    private string MartTableName => $"\"{options.MartsSchema}\".\"{MartTable}\"";

    private const string MartColumns = """
        mart_key, month_key, month_start_date, year_number, quarter_number, month_number,
        month_name, year_month, truck_id, unit_number, truck_make, truck_model_year,
        truck_fuel_type, truck_tank_capacity_gallons, truck_status, truck_is_available,
        truck_age_band, truck_home_terminal, trips_count, distance_miles, duration_hours,
        mpg_miles, mpg_gallons, fuel_purchases_count, fuel_gallons, fuel_cost,
        maintenance_orders, labour_hours, labour_cost, parts_cost, maintenance_cost,
        downtime_hours, max_odometer_reading, incidents_count, damage_cost, claim_amount,
        total_operating_cost, operating_cost_per_mile, fuel_cost_per_mile,
        maintenance_cost_per_mile, fleet_mpg, avg_fuel_price_per_gallon,
        source_gold_loaded_at, mart_loaded_at
        """;

    private const string RunColumns = """
        batch_id, pipeline_name, airflow_dag_id, airflow_run_id, logical_date,
        status, attempt_number, started_at, finished_at, duration_seconds,
        tasks_total, tasks_failed, dbt_nodes_total, dbt_nodes_failed,
        dq_checks_total, dq_checks_failed, dq_failing_rows, recon_mismatches, errors_open
        """;

    public async Task<bool> CheckHealthAsync(CancellationToken cancellationToken)
    {
        await using var connection = connectionFactory.CreateConnection();
        await connection.OpenAsync(cancellationToken);
        await using var transaction = await BeginReadOnlyAsync(connection, cancellationToken);
        await using var command = new NpgsqlCommand("SELECT 1", connection, transaction) { CommandTimeout = options.CommandTimeoutSeconds };
        var result = await command.ExecuteScalarAsync(cancellationToken);
        return result is not null && Convert.ToInt64(result) == 1;
    }

    public async Task<bool> CheckReadinessAsync(CancellationToken cancellationToken)
    {
        await using var connection = connectionFactory.CreateConnection();
        await connection.OpenAsync(cancellationToken);
        await using var transaction = await BeginReadOnlyAsync(connection, cancellationToken);
        foreach (var probe in new[] { $"SELECT 1 FROM {MartTableName} LIMIT 1", "SELECT 1 FROM audit.v_batch_summary LIMIT 1" })
        {
            await using var command = new NpgsqlCommand(probe, connection, transaction)
            {
                CommandTimeout = options.CommandTimeoutSeconds,
            };
            await command.ExecuteScalarAsync(cancellationToken);
        }

        return true;
    }

    public async Task<DateTimeOffset?> GetLastSuccessfulRunAtAsync(
        string pipelineName,
        CancellationToken cancellationToken)
    {
        await using var connection = connectionFactory.CreateConnection();
        await connection.OpenAsync(cancellationToken);
        await using var transaction = await BeginReadOnlyAsync(connection, cancellationToken);
        await using var command = new NpgsqlCommand(
            """
            SELECT MAX(COALESCE(finished_at, started_at))
            FROM audit.v_batch_summary
            WHERE pipeline_name = @pipeline_name AND status = 'SUCCEEDED'
            """,
            connection,
            transaction)
        {
            CommandTimeout = options.CommandTimeoutSeconds,
        };
        command.Parameters.Add(QueryFilter.Param("pipeline_name", NpgsqlDbType.Text, pipelineName));
        var result = await command.ExecuteScalarAsync(cancellationToken);
        return result switch
        {
            null or DBNull => null,
            DateTimeOffset value => value,
            _ => new DateTimeOffset(Convert.ToDateTime(result), TimeSpan.Zero),
        };
    }

    public async Task<PagedResult<TruckCostMonthly>> GetTruckCostMonthlyAsync(
        TruckCostQuery query,
        CancellationToken cancellationToken)
    {
        var offset = Pagination.Offset(query.Page, query.PageSize);
        var orderBy = MartQueryBuilder.BuildOrderBy(query.Sort);

        await using var connection = connectionFactory.CreateConnection();
        await connection.OpenAsync(cancellationToken);
        await using var transaction = await BeginReadOnlyAsync(connection, cancellationToken);

        var totalCount = await CountAsync(connection, transaction, MartTableName, MartQueryBuilder.BuildFilter(query), cancellationToken);
        var filter = MartQueryBuilder.BuildFilter(query);

        var sql = $"""
            SELECT {MartColumns}
            FROM {MartTableName}{filter.WhereSql}
            ORDER BY {orderBy}
            LIMIT @limit OFFSET @offset
            """;

        await using var command = new NpgsqlCommand(sql, connection, transaction) { CommandTimeout = options.CommandTimeoutSeconds };
        AddParameters(command.Parameters, filter.Parameters);
        command.Parameters.Add(QueryFilter.Param("limit", NpgsqlDbType.Integer, query.PageSize));
        command.Parameters.Add(QueryFilter.Param("offset", NpgsqlDbType.Integer, offset));

        var items = new List<TruckCostMonthly>();
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        while (await reader.ReadAsync(cancellationToken))
        {
            items.Add(ReadTruckCost(reader));
        }

        return new PagedResult<TruckCostMonthly>(
            items, query.Page, query.PageSize, totalCount, PagedResult<TruckCostMonthly>.ComputeTotalPages(totalCount, query.PageSize));
    }

    public async Task<PagedResult<PipelineRun>> GetPipelineRunsAsync(
        PipelineRunQuery query,
        CancellationToken cancellationToken)
    {
        var offset = Pagination.Offset(query.Page, query.PageSize);
        var orderBy = PipelineRunQueryBuilder.BuildOrderBy(query.Sort);

        await using var connection = connectionFactory.CreateConnection();
        await connection.OpenAsync(cancellationToken);
        await using var transaction = await BeginReadOnlyAsync(connection, cancellationToken);

        var totalCount = await CountAsync(
            connection, transaction, "audit.v_batch_summary", PipelineRunQueryBuilder.BuildFilter(query), cancellationToken);
        var filter = PipelineRunQueryBuilder.BuildFilter(query);

        var sql = $"""
            SELECT {RunColumns}
            FROM audit.v_batch_summary{filter.WhereSql}
            ORDER BY {orderBy}
            LIMIT @limit OFFSET @offset
            """;

        await using var command = new NpgsqlCommand(sql, connection, transaction) { CommandTimeout = options.CommandTimeoutSeconds };
        AddParameters(command.Parameters, filter.Parameters);
        command.Parameters.Add(QueryFilter.Param("limit", NpgsqlDbType.Integer, query.PageSize));
        command.Parameters.Add(QueryFilter.Param("offset", NpgsqlDbType.Integer, offset));

        var items = new List<PipelineRun>();
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        while (await reader.ReadAsync(cancellationToken))
        {
            items.Add(ReadPipelineRun(reader));
        }

        return new PagedResult<PipelineRun>(
            items, query.Page, query.PageSize, totalCount, PagedResult<PipelineRun>.ComputeTotalPages(totalCount, query.PageSize));
    }

    public async Task<PipelineRun?> GetPipelineRunByIdAsync(
        long batchId,
        CancellationToken cancellationToken)
    {
        await using var connection = connectionFactory.CreateConnection();
        await connection.OpenAsync(cancellationToken);
        await using var transaction = await BeginReadOnlyAsync(connection, cancellationToken);
        await using var command = new NpgsqlCommand(
            $"SELECT {RunColumns} FROM audit.v_batch_summary WHERE batch_id = @batch_id",
            connection,
            transaction)
        {
            CommandTimeout = options.CommandTimeoutSeconds,
        };
        command.Parameters.Add(QueryFilter.Param("batch_id", NpgsqlDbType.Bigint, batchId));
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        return await reader.ReadAsync(cancellationToken) ? ReadPipelineRun(reader) : null;
    }

    public async Task<IReadOnlyList<TruckCostMonthlySummary>> GetTruckCostMonthlySummaryAsync(
        TruckCostSummaryQuery query,
        CancellationToken cancellationToken)
    {
        var filter = MartQueryBuilder.BuildFilter(new TruckCostQuery(
            MonthKey: query.MonthKey,
            TruckKey: query.TruckKey,
            TruckId: query.TruckId,
            MonthStartDateFrom: query.MonthStartDateFrom,
            MonthStartDateTo: query.MonthStartDateTo));

        await using var connection = connectionFactory.CreateConnection();
        await connection.OpenAsync(cancellationToken);
        await using var transaction = await BeginReadOnlyAsync(connection, cancellationToken);
        var sql = $"""
            SELECT month_key, month_start_date, year_month, COUNT(*) AS row_count,
                SUM(trips_count) AS trips_count, SUM(distance_miles) AS distance_miles,
                SUM(fuel_purchases_count) AS fuel_purchases_count, SUM(fuel_gallons) AS fuel_gallons,
                SUM(fuel_cost) AS fuel_cost, SUM(maintenance_orders) AS maintenance_orders,
                SUM(maintenance_cost) AS maintenance_cost, SUM(damage_cost) AS damage_cost,
                SUM(total_operating_cost) AS total_operating_cost
            FROM {MartTableName}{filter.WhereSql}
            GROUP BY month_key, month_start_date, year_month
            ORDER BY month_key ASC
            """;
        await using var command = new NpgsqlCommand(sql, connection, transaction)
        {
            CommandTimeout = options.CommandTimeoutSeconds,
        };
        AddParameters(command.Parameters, filter.Parameters);

        var items = new List<TruckCostMonthlySummary>();
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        while (await reader.ReadAsync(cancellationToken))
        {
            items.Add(new TruckCostMonthlySummary(
                Int32(reader, "month_key"),
                NullableDateTime(reader, "month_start_date"),
                String(reader, "year_month"),
                Int64(reader, "row_count"),
                NullableInt64(reader, "trips_count") ?? 0,
                NullableInt64(reader, "distance_miles"),
                NullableInt64(reader, "fuel_purchases_count") ?? 0,
                NullableDecimal(reader, "fuel_gallons"),
                NullableDecimal(reader, "fuel_cost"),
                NullableInt64(reader, "maintenance_orders") ?? 0,
                NullableDecimal(reader, "maintenance_cost"),
                NullableDecimal(reader, "damage_cost"),
                NullableDecimal(reader, "total_operating_cost") ?? 0m));
        }

        return items;
    }

    public async Task<IReadOnlyList<TruckCostMonthly>> GetTruckCostMonthlyForExportAsync(
        TruckCostQuery query,
        CancellationToken cancellationToken)
    {
        var filter = MartQueryBuilder.BuildFilter(query);
        var orderBy = MartQueryBuilder.BuildOrderBy(query.Sort);

        await using var connection = connectionFactory.CreateConnection();
        await connection.OpenAsync(cancellationToken);
        await using var transaction = await BeginReadOnlyAsync(connection, cancellationToken);

        var totalCount = await CountAsync(connection, transaction, MartTableName, filter, cancellationToken);
        if (totalCount > TruckCostCsvWriter.MaxExportRows)
        {
            throw new ArgumentException(
                $"Export would return {totalCount} rows, which exceeds the {TruckCostCsvWriter.MaxExportRows} row limit.");
        }

        var sql = $"""
            SELECT {MartColumns}
            FROM {MartTableName}{filter.WhereSql}
            ORDER BY {orderBy}
            LIMIT @limit
            """;
        await using var command = new NpgsqlCommand(sql, connection, transaction)
        {
            CommandTimeout = options.CommandTimeoutSeconds,
        };
        AddParameters(command.Parameters, filter.Parameters);
        command.Parameters.Add(QueryFilter.Param("limit", NpgsqlDbType.Integer, TruckCostCsvWriter.MaxExportRows));

        var items = new List<TruckCostMonthly>();
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        while (await reader.ReadAsync(cancellationToken))
        {
            items.Add(ReadTruckCost(reader));
        }

        return items;
    }

    private async Task<NpgsqlTransaction> BeginReadOnlyAsync(
        NpgsqlConnection connection,
        CancellationToken cancellationToken)
    {
        var transaction = await connection.BeginTransactionAsync(cancellationToken);
        await using var command = new NpgsqlCommand(BeginReadOnlySql, connection, transaction)
        {
            CommandTimeout = options.CommandTimeoutSeconds,
        };
        await command.ExecuteNonQueryAsync(cancellationToken);
        return transaction;
    }

    private async Task<long> CountAsync(
        NpgsqlConnection connection,
        NpgsqlTransaction transaction,
        string tableName,
        QueryFilter filter,
        CancellationToken cancellationToken)
    {
        await using var command = new NpgsqlCommand(
            $"SELECT COUNT(*) FROM {tableName}{filter.WhereSql}", connection, transaction) { CommandTimeout = options.CommandTimeoutSeconds };
        AddParameters(command.Parameters, filter.Parameters);
        return Convert.ToInt64(await command.ExecuteScalarAsync(cancellationToken));
    }

    private static void AddParameters(NpgsqlParameterCollection target, IEnumerable<NpgsqlParameter> source)
    {
        foreach (var parameter in source)
        {
            target.Add(new NpgsqlParameter(parameter.ParameterName, parameter.NpgsqlDbType) { Value = parameter.Value });
        }
    }

    internal static TruckCostMonthly ReadTruckCost(DbDataReader reader) => new(
        String(reader, "mart_key"),
        Int32(reader, "month_key"),
        NullableDateTime(reader, "month_start_date"),
        NullableInt32(reader, "year_number"),
        NullableInt32(reader, "quarter_number"),
        NullableInt32(reader, "month_number"),
        String(reader, "month_name"),
        String(reader, "year_month"),
        NullableString(reader, "truck_id"),
        NullableInt32(reader, "unit_number"),
        String(reader, "truck_make"),
        NullableInt32(reader, "truck_model_year"),
        String(reader, "truck_fuel_type"),
        NullableInt32(reader, "truck_tank_capacity_gallons"),
        String(reader, "truck_status"),
        NullableBoolean(reader, "truck_is_available"),
        String(reader, "truck_age_band"),
        String(reader, "truck_home_terminal"),
        Int64(reader, "trips_count"),
        NullableInt64(reader, "distance_miles"),
        NullableDecimal(reader, "duration_hours"),
        NullableInt64(reader, "mpg_miles"),
        NullableDecimal(reader, "mpg_gallons"),
        Int64(reader, "fuel_purchases_count"),
        NullableDecimal(reader, "fuel_gallons"),
        NullableDecimal(reader, "fuel_cost"),
        Int64(reader, "maintenance_orders"),
        NullableDecimal(reader, "labour_hours"),
        NullableDecimal(reader, "labour_cost"),
        NullableDecimal(reader, "parts_cost"),
        NullableDecimal(reader, "maintenance_cost"),
        NullableDecimal(reader, "downtime_hours"),
        NullableDecimal(reader, "max_odometer_reading"),
        Int64(reader, "incidents_count"),
        NullableDecimal(reader, "damage_cost"),
        NullableDecimal(reader, "claim_amount"),
        Decimal(reader, "total_operating_cost"),
        NullableDecimal(reader, "operating_cost_per_mile"),
        NullableDecimal(reader, "fuel_cost_per_mile"),
        NullableDecimal(reader, "maintenance_cost_per_mile"),
        NullableDecimal(reader, "fleet_mpg"),
        NullableDecimal(reader, "avg_fuel_price_per_gallon"),
        NullableDateTimeOffset(reader, "source_gold_loaded_at"),
        NullableDateTimeOffset(reader, "mart_loaded_at"));

    private static PipelineRun ReadPipelineRun(NpgsqlDataReader reader) => new(
        Int64(reader, "batch_id"),
        String(reader, "pipeline_name"),
        String(reader, "airflow_dag_id"),
        String(reader, "airflow_run_id"),
        NullableDateTimeOffset(reader, "logical_date"),
        String(reader, "status"),
        Int32(reader, "attempt_number"),
        NullableDateTimeOffset(reader, "started_at"),
        NullableDateTimeOffset(reader, "finished_at"),
        NullableDecimal(reader, "duration_seconds"),
        Int64(reader, "tasks_total"),
        Int64(reader, "tasks_failed"),
        Int64(reader, "dbt_nodes_total"),
        Int64(reader, "dbt_nodes_failed"),
        Int64(reader, "dq_checks_total"),
        Int64(reader, "dq_checks_failed"),
        Decimal(reader, "dq_failing_rows"),
        Int64(reader, "recon_mismatches"),
        Int64(reader, "errors_open"));

    private static int Ordinal(DbDataReader reader, string column) => reader.GetOrdinal(column);

    private static string String(DbDataReader reader, string column) => reader.GetString(Ordinal(reader, column));

    private static string? NullableString(DbDataReader reader, string column)
    {
        var i = Ordinal(reader, column);
        return reader.IsDBNull(i) ? null : reader.GetString(i);
    }

    private static int Int32(DbDataReader reader, string column) => reader.GetInt32(Ordinal(reader, column));

    private static int? NullableInt32(DbDataReader reader, string column)
    {
        var i = Ordinal(reader, column);
        return reader.IsDBNull(i) ? null : reader.GetInt32(i);
    }

    private static long Int64(DbDataReader reader, string column) => reader.GetInt64(Ordinal(reader, column));

    private static long? NullableInt64(DbDataReader reader, string column)
    {
        var i = Ordinal(reader, column);
        return reader.IsDBNull(i) ? null : reader.GetInt64(i);
    }

    private static decimal Decimal(DbDataReader reader, string column) => reader.GetDecimal(Ordinal(reader, column));

    private static decimal? NullableDecimal(DbDataReader reader, string column)
    {
        var i = Ordinal(reader, column);
        return reader.IsDBNull(i) ? null : reader.GetDecimal(i);
    }

    private static bool? NullableBoolean(DbDataReader reader, string column)
    {
        var i = Ordinal(reader, column);
        return reader.IsDBNull(i) ? null : reader.GetBoolean(i);
    }

    private static DateTime? NullableDateTime(DbDataReader reader, string column)
    {
        var i = Ordinal(reader, column);
        return reader.IsDBNull(i) ? null : reader.GetFieldValue<DateTime>(i);
    }

    private static DateTimeOffset? NullableDateTimeOffset(DbDataReader reader, string column)
    {
        var i = Ordinal(reader, column);
        return reader.IsDBNull(i) ? null : reader.GetFieldValue<DateTimeOffset>(i);
    }
}

internal static class Pagination
{
    public const int MaxPageSize = 200;

    public static int Offset(int page, int pageSize)
    {
        if (page < 1 || pageSize < 1 || pageSize > MaxPageSize)
        {
            throw new ArgumentException("Page must be >= 1 and pageSize must be between 1 and 200.");
        }

        var offset = (long)(page - 1) * pageSize;
        return offset > int.MaxValue
            ? throw new ArgumentException("Pagination offset is too large.")
            : (int)offset;
    }
}
