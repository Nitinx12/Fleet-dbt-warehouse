// Verify stable paging, overflow handling, month validation and error mapping.

using System.Net;
using System.Text.Json;
using Fleet.DataPipeline.Api.Data;
using Fleet.DataPipeline.Api.Models;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.DependencyInjection;
using Xunit;

namespace Fleet.DataPipeline.Api.Tests;

public sealed class CorrectnessTests : IClassFixture<ApiFixture>
{
    private readonly ApiFixture _fixture;

    public CorrectnessTests(ApiFixture fixture) => _fixture = fixture;

    [Theory]
    [InlineData(202501)]
    [InlineData(-1)]
    public void ValidMonthKeyIsAccepted(int monthKey)
    {
        var filter = MartQueryBuilder.BuildFilter(new TruckCostQuery(MonthKey: monthKey));
        Assert.Contains("month_key = @month_key", filter.WhereSql);
    }

    [Theory]
    [InlineData(202513)]
    [InlineData(202500)]
    [InlineData(999999)]
    [InlineData(0)]
    [InlineData(-2)]
    public void InvalidMonthKeyIsRejected(int monthKey)
    {
        var ex = Assert.Throws<ArgumentException>(() =>
            MartQueryBuilder.BuildFilter(new TruckCostQuery(MonthKey: monthKey)));
        Assert.Contains("monthKey", ex.Message);
    }

    [Fact]
    public async Task InvalidMonthKeyReturns400WithMessage()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/marts/truck-cost-monthly?monthKey=202513");

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Contains("monthKey", document.RootElement.GetProperty("error").GetString());
    }

    [Fact]
    public async Task PageOverflowReturns400Not500Or503()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/marts/truck-cost-monthly?page=2147483647&pageSize=200");

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.False(string.IsNullOrWhiteSpace(document.RootElement.GetProperty("error").GetString()));
    }

    [Fact]
    public void ReadOnlyTransactionIsRepeatableRead()
    {
        Assert.Contains("REPEATABLE READ", NpgsqlReadOnlyRepository.BeginReadOnlySql);
        Assert.Contains("READ ONLY", NpgsqlReadOnlyRepository.BeginReadOnlySql);
    }

    [Theory]
    [InlineData("month_desc")]
    [InlineData("cost_desc")]
    [InlineData("truck_asc")]
    public void EveryMartSortEndsWithUniqueGrainTieBreaker(string sort)
    {
        var orderBy = MartQueryBuilder.BuildOrderBy(sort);
        Assert.True(
            orderBy.EndsWith("truck_key ASC", StringComparison.Ordinal) ||
            orderBy.EndsWith("month_key DESC", StringComparison.Ordinal),
            $"Sort '{sort}' must end with a unique grain column: {orderBy}");
        Assert.Contains("truck_key", orderBy);
        Assert.Contains("month_key", orderBy);
    }

    [Theory]
    [InlineData("started_desc")]
    [InlineData("started_asc")]
    [InlineData("batch_desc")]
    public void EveryRunSortEndsWithBatchIdTieBreaker(string sort)
    {
        Assert.EndsWith("batch_id DESC", PipelineRunQueryBuilder.BuildOrderBy(sort));
    }

    [Fact]
    public async Task ProgrammingErrorReturnsGeneric500WithoutDetails()
    {
        using var client = _fixture.CreateFactory(builder => builder.ConfigureTestServices(services =>
            services.AddSingleton<IPipelineReadRepository>(new ProgrammingErrorRepository()))).CreateClient();

        var response = await client.GetAsync("/marts/truck-cost-monthly?monthKey=202501");

        Assert.Equal(HttpStatusCode.InternalServerError, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        Assert.DoesNotContain("secret-programming-detail", body, StringComparison.Ordinal);
        using var document = JsonDocument.Parse(body);
        Assert.Equal("Internal error.", document.RootElement.GetProperty("error").GetString());
    }

    [Fact]
    public async Task DatabaseTimeoutReturns503WithoutDetails()
    {
        using var client = _fixture.CreateFactory(builder => builder.ConfigureTestServices(services =>
            services.AddSingleton<IPipelineReadRepository>(new TimeoutRepository()))).CreateClient();

        var response = await client.GetAsync("/pipeline/runs");

        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        Assert.DoesNotContain("secret-timeout-detail", body, StringComparison.Ordinal);
        using var document = JsonDocument.Parse(body);
        Assert.Equal("Warehouse query failed.", document.RootElement.GetProperty("error").GetString());
    }
}

public sealed class WarehousePagingTests : IClassFixture<WarehousePagingTests.Factory>
{
    private readonly Factory _factory;

    public WarehousePagingTests(Factory factory) => _factory = factory;

    [Fact]
    public async Task TiedValuesAppearExactlyOnceAcrossPages()
    {
        if (Environment.GetEnvironmentVariable("FLEET_API_INTEGRATION") != "1")
        {
            return;
        }

        using var client = _factory.CreateClient();
        var martKeys = new List<string>();
        var page = 1;
        long totalCount;
        while (true)
        {
            var response = await client.GetAsync(
                $"/marts/truck-cost-monthly?sort=cost_desc&page={page}&pageSize=2");
            Assert.Equal(HttpStatusCode.OK, response.StatusCode);
            using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
            totalCount = document.RootElement.GetProperty("totalCount").GetInt64();
            foreach (var item in document.RootElement.GetProperty("items").EnumerateArray())
            {
                martKeys.Add(item.GetProperty("martKey").GetString()!);
            }

            if (page >= document.RootElement.GetProperty("totalPages").GetInt32() || totalCount > 2000)
            {
                break;
            }

            page++;
        }

        Assert.Equal(martKeys.Count, martKeys.Distinct(StringComparer.Ordinal).Count());
        if (totalCount <= 2000)
        {
            Assert.Equal(totalCount, martKeys.Count);
        }
    }

    public sealed class Factory : WebApplicationFactory<Program>
    {
    }
}

internal sealed class ProgrammingErrorRepository : IPipelineReadRepository
{
    public Task<bool> CheckHealthAsync(CancellationToken cancellationToken) =>
        throw new InvalidDataException("secret-programming-detail");

    public Task<bool> CheckReadinessAsync(CancellationToken cancellationToken) =>
        throw new InvalidDataException("secret-programming-detail");

    public Task<DateTimeOffset?> GetLastSuccessfulRunAtAsync(string pipelineName, CancellationToken ct) =>
        throw new InvalidDataException("secret-programming-detail");

    public Task<PagedResult<TruckCostMonthly>> GetTruckCostMonthlyAsync(
        TruckCostQuery query,
        CancellationToken cancellationToken) =>
        throw new InvalidDataException("secret-programming-detail");

    public Task<PagedResult<PipelineRun>> GetPipelineRunsAsync(
        PipelineRunQuery query,
        CancellationToken cancellationToken) =>
        throw new InvalidDataException("secret-programming-detail");

    public Task<PipelineRun?> GetPipelineRunByIdAsync(long batchId, CancellationToken ct) =>
        throw new InvalidDataException("secret-programming-detail");

    public Task<IReadOnlyList<TruckCostMonthlySummary>> GetTruckCostMonthlySummaryAsync(
        TruckCostSummaryQuery query,
        CancellationToken ct) =>
        throw new InvalidDataException("secret-programming-detail");

    public Task<IReadOnlyList<TruckCostMonthly>> GetTruckCostMonthlyForExportAsync(
        TruckCostQuery query,
        CancellationToken ct) =>
        throw new InvalidDataException("secret-programming-detail");
}

internal sealed class TimeoutRepository : IPipelineReadRepository
{
    public Task<bool> CheckHealthAsync(CancellationToken ct) => throw new TimeoutException("secret-timeout-detail");

    public Task<bool> CheckReadinessAsync(CancellationToken ct) => throw new TimeoutException("secret-timeout-detail");

    public Task<DateTimeOffset?> GetLastSuccessfulRunAtAsync(string pipelineName, CancellationToken ct) =>
        throw new TimeoutException("secret-timeout-detail");

    public Task<PagedResult<TruckCostMonthly>> GetTruckCostMonthlyAsync(TruckCostQuery q, CancellationToken ct) =>
        throw new TimeoutException("secret-timeout-detail");

    public Task<PagedResult<PipelineRun>> GetPipelineRunsAsync(PipelineRunQuery q, CancellationToken ct) =>
        throw new TimeoutException("secret-timeout-detail");

    public Task<PipelineRun?> GetPipelineRunByIdAsync(long batchId, CancellationToken ct) =>
        throw new TimeoutException("secret-timeout-detail");

    public Task<IReadOnlyList<TruckCostMonthlySummary>> GetTruckCostMonthlySummaryAsync(TruckCostSummaryQuery q, CancellationToken ct) =>
        throw new TimeoutException("secret-timeout-detail");

    public Task<IReadOnlyList<TruckCostMonthly>> GetTruckCostMonthlyForExportAsync(TruckCostQuery q, CancellationToken ct) =>
        throw new TimeoutException("secret-timeout-detail");
}
