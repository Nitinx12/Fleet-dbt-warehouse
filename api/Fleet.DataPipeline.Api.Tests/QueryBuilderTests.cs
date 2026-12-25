// Verify parameterised query generation, sort whitelists and pagination bounds.

using Fleet.DataPipeline.Api.Data;
using Fleet.DataPipeline.Api.Models;
using NpgsqlTypes;
using Xunit;

namespace Fleet.DataPipeline.Api.Tests;

public sealed class QueryBuilderTests
{
    [Fact]
    public void MartFilterUsesParametersOnly()
    {
        var injection = "TRK'; DROP TABLE marts.mart_truck_cost_monthly; --";
        var filter = MartQueryBuilder.BuildFilter(new TruckCostQuery(
            MonthKey: 202501,
            TruckKey: injection,
            TruckId: "TRK-1",
            MonthStartDateFrom: new DateOnly(2025, 1, 1)));

        Assert.DoesNotContain("DROP TABLE", filter.WhereSql, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("TRK-1", filter.WhereSql, StringComparison.Ordinal);
        Assert.Contains("month_key = @month_key", filter.WhereSql);
        Assert.Contains("truck_key = @truck_key", filter.WhereSql);
        Assert.Contains("truck_id = @truck_id", filter.WhereSql);
        Assert.Contains("month_start_date >= @month_start_date_from", filter.WhereSql);

        Assert.Equal(4, filter.Parameters.Count);
        Assert.Equal(NpgsqlDbType.Integer, filter.Parameters[0].NpgsqlDbType);
        Assert.Equal(202501, filter.Parameters[0].Value);
        Assert.Equal(injection, filter.Parameters[1].Value);
        Assert.Equal("TRK-1", filter.Parameters[2].Value);
        Assert.Equal(new DateTime(2025, 1, 1), filter.Parameters[3].Value);
    }

    [Fact]
    public void MartFilterEmptyWhenNoCriteria()
    {
        var filter = MartQueryBuilder.BuildFilter(new TruckCostQuery());
        Assert.Equal(string.Empty, filter.WhereSql);
        Assert.Empty(filter.Parameters);
    }

    [Theory]
    [InlineData("month_desc", "month_key DESC, truck_key ASC")]
    [InlineData("cost_desc", "total_operating_cost DESC NULLS LAST, month_key DESC, truck_key ASC")]
    [InlineData("truck_asc", "truck_key ASC, month_key DESC")]
    public void MartSortUsesFixedWhitelist(string sort, string expected)
    {
        Assert.Equal(expected, MartQueryBuilder.BuildOrderBy(sort));
    }

    [Theory]
    [InlineData("1; DELETE FROM control.batch")]
    [InlineData("mart_key DESC; --")]
    public void MartSortRejectsArbitrarySql(string sort)
    {
        Assert.Throws<ArgumentException>(() => MartQueryBuilder.BuildOrderBy(sort));
    }

    [Fact]
    public void RunFilterUsesParametersOnly()
    {
        var status = "SUCCEEDED' OR 1=1 --";
        var filter = PipelineRunQueryBuilder.BuildFilter(new PipelineRunQuery(
            PipelineName: "fleet_daily", Status: status));

        Assert.DoesNotContain("OR 1=1", filter.WhereSql, StringComparison.Ordinal);
        Assert.Contains("pipeline_name = @pipeline_name", filter.WhereSql);
        Assert.Contains("status = @status", filter.WhereSql);
        Assert.Equal(2, filter.Parameters.Count);
        Assert.Equal("fleet_daily", filter.Parameters[0].Value);
        Assert.Equal(status, filter.Parameters[1].Value);
    }

    [Theory]
    [InlineData("started_desc", "started_at DESC NULLS LAST, batch_id DESC")]
    [InlineData("started_asc", "started_at ASC NULLS LAST, batch_id DESC")]
    [InlineData("batch_desc", "batch_id DESC")]
    public void RunSortUsesFixedWhitelist(string sort, string expected)
    {
        Assert.Equal(expected, PipelineRunQueryBuilder.BuildOrderBy(sort));
    }

    [Fact]
    public void RunSortRejectsArbitrarySql()
    {
        Assert.Throws<ArgumentException>(() => PipelineRunQueryBuilder.BuildOrderBy("status; DROP TABLE control.batch"));
    }

    [Theory]
    [InlineData(1, 50, 0)]
    [InlineData(3, 20, 40)]
    [InlineData(1, 200, 0)]
    public void PaginationComputesOffset(int page, int pageSize, int expected)
    {
        Assert.Equal(expected, Pagination.Offset(page, pageSize));
    }

    [Theory]
    [InlineData(0, 50)]
    [InlineData(-1, 50)]
    [InlineData(1, 0)]
    [InlineData(1, 201)]
    public void PaginationRejectsOutOfRange(int page, int pageSize)
    {
        Assert.Throws<ArgumentException>(() => Pagination.Offset(page, pageSize));
    }

    [Fact]
    public void TotalPagesHandlesEmptyAndPartialPages()
    {
        Assert.Equal(0, PagedResult<PipelineRun>.ComputeTotalPages(0, 50));
        Assert.Equal(1, PagedResult<PipelineRun>.ComputeTotalPages(1, 50));
        Assert.Equal(3, PagedResult<PipelineRun>.ComputeTotalPages(101, 50));
    }
}
