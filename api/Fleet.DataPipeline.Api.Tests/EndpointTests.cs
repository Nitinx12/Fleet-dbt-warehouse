// Verify HTTP endpoints, pagination, validation and read-only surface.

using System.Net;
using System.Text.Json;
using Fleet.DataPipeline.Api.Data;
using Fleet.DataPipeline.Api.Models;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Npgsql;
using Xunit;

namespace Fleet.DataPipeline.Api.Tests;

public sealed class EndpointTests : IClassFixture<ApiFixture>
{
    private readonly ApiFixture _fixture;

    public EndpointTests(ApiFixture fixture) => _fixture = fixture;

    [Fact]
    public async Task HealthReturnsHealthyWhenDatabaseIsReachable()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/health");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal("healthy", document.RootElement.GetProperty("status").GetString());
    }

    [Fact]
    public async Task HealthReturnsUnhealthyWhenDatabaseFails()
    {
        using var client = _fixture.CreateFactory(configure =>
            configure.ConfigureTestServices(services =>
                services.AddSingleton<IPipelineReadRepository>(new FakeRepository(healthy: false)))).CreateClient();
        var response = await client.GetAsync("/health");

        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal("unhealthy", document.RootElement.GetProperty("status").GetString());
    }

    [Fact]
    public async Task TruckCostMonthlyReturnsPaginatedDecimals()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/marts/truck-cost-monthly?page=2&pageSize=10&monthKey=202501&sort=cost_desc");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        var root = document.RootElement;
        Assert.Equal(2, root.GetProperty("page").GetInt32());
        Assert.Equal(10, root.GetProperty("pageSize").GetInt32());
        Assert.Equal(1, root.GetProperty("totalCount").GetInt64());
        Assert.Equal(1, root.GetProperty("totalPages").GetInt32());
        var item = root.GetProperty("items")[0];
        Assert.Equal(600.25m, item.GetProperty("totalOperatingCost").GetDecimal());
        Assert.Equal(0.9876m, item.GetProperty("operatingCostPerMile").GetDecimal());
        Assert.Equal("2025-01", item.GetProperty("yearMonth").GetString());
    }

    [Theory]
    [InlineData("/marts/truck-cost-monthly?page=0")]
    [InlineData("/marts/truck-cost-monthly?pageSize=201")]
    [InlineData("/marts/truck-cost-monthly?sort=month_key%20DESC%3B%20DELETE")]
    [InlineData("/pipeline/runs?page=0")]
    [InlineData("/pipeline/runs?pageSize=999")]
    [InlineData("/pipeline/runs?sort=status%3B%20DROP")]
    public async Task InvalidQueryReturnsBadRequest(string url)
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync(url);
        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }

    [Fact]
    public async Task PipelineRunsExcludesOperatorAndErrorText()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/pipeline/runs?pipelineName=fleet_daily&status=SUCCEEDED");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        Assert.DoesNotContain("errorMessage", body, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("triggeredBy", body, StringComparison.OrdinalIgnoreCase);
        using var document = JsonDocument.Parse(body);
        var item = document.RootElement.GetProperty("items")[0];
        Assert.Equal(42L, item.GetProperty("batchId").GetInt64());
        Assert.Equal("SUCCEEDED", item.GetProperty("status").GetString());
        Assert.Equal(12.345m, item.GetProperty("durationSeconds").GetDecimal());
    }

    [Theory]
    [InlineData("POST", "/marts/truck-cost-monthly")]
    [InlineData("PUT", "/pipeline/runs")]
    [InlineData("DELETE", "/pipeline/runs")]
    [InlineData("POST", "/health")]
    public async Task WriteMethodsAreNotAllowed(string method, string url)
    {
        using var client = _fixture.CreateClient();
        using var request = new HttpRequestMessage(new HttpMethod(method), url);
        var response = await client.SendAsync(request);
        Assert.Equal(HttpStatusCode.MethodNotAllowed, response.StatusCode);
    }

    [Fact]
    public async Task RootRedirectsToSwaggerInDevelopment()
    {
        using var client = _fixture.CreateClient(new WebApplicationFactoryClientOptions
        {
            AllowAutoRedirect = false,
        });
        var response = await client.GetAsync("/");

        Assert.Equal(HttpStatusCode.Found, response.StatusCode);
        Assert.Equal("/swagger", response.Headers.Location?.ToString());
    }

    [Fact]
    public async Task RootIsNotFoundOutsideDevelopment()
    {
        using var client = _fixture.CreateFactory(builder =>
        {
            builder.UseEnvironment("Production");
            builder.UseSetting("FLEET_API_KEY", "test-secret-key");
        }).CreateClient();
        client.DefaultRequestHeaders.Add("X-Api-Key", "test-secret-key");
        var response = await client.GetAsync("/");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task WarehouseFailuresLogFullExceptionWithoutLeakingDetails()
    {
        var logger = new CapturingLoggerProvider();
        using var client = _fixture.CreateFactory(builder => builder.ConfigureTestServices(services =>
        {
            services.AddSingleton<IPipelineReadRepository>(new ThrowingRepository());
            services.AddSingleton<ILoggerProvider>(logger);
        })).CreateClient();

        var response = await client.GetAsync("/marts/truck-cost-monthly");

        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        Assert.Equal("{\"error\":\"Warehouse query failed.\"}", body);
        Assert.DoesNotContain("sensitive-internal-detail", body, StringComparison.Ordinal);
        Assert.Contains(logger.Entries, entry =>
            entry.Level == LogLevel.Error &&
            entry.Exception is not null &&
            entry.Exception.Message.Contains("sensitive-internal-detail", StringComparison.Ordinal));
    }

    [Fact]
    public async Task SwaggerDocumentDescribesAllEndpoints()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/swagger/v1/swagger.json");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        Assert.Contains("\"/health\"", body, StringComparison.Ordinal);
        Assert.Contains("\"/marts/truck-cost-monthly\"", body, StringComparison.Ordinal);
        Assert.Contains("\"/pipeline/runs\"", body, StringComparison.Ordinal);
        Assert.DoesNotContain("\"post\"", body, StringComparison.OrdinalIgnoreCase);
    }
}

public sealed class ApiFixture : WebApplicationFactory<Program>
{
    public WebApplicationFactory<Program> CreateFactory(Action<IWebHostBuilder> configure) =>
        WithWebHostBuilder(configure);

    protected override void ConfigureWebHost(IWebHostBuilder builder) =>
        builder.ConfigureTestServices(services =>
            services.AddSingleton<IPipelineReadRepository>(new FakeRepository(healthy: true)));
}

internal sealed class FakeRepository(bool healthy, DateTimeOffset? lastSuccessfulRunAt = null) : IPipelineReadRepository
{
    public Task<bool> CheckHealthAsync(CancellationToken cancellationToken) =>
        Task.FromResult(healthy);

    public Task<bool> CheckReadinessAsync(CancellationToken cancellationToken) =>
        Task.FromResult(healthy);

    public Task<DateTimeOffset?> GetLastSuccessfulRunAtAsync(
        string pipelineName,
        CancellationToken cancellationToken) =>
        Task.FromResult(lastSuccessfulRunAt);

    public Task<PagedResult<TruckCostMonthly>> GetTruckCostMonthlyAsync(
        TruckCostQuery query,
        CancellationToken cancellationToken)
    {
        Pagination.Offset(query.Page, query.PageSize);
        MartQueryBuilder.BuildFilter(query);
        MartQueryBuilder.BuildOrderBy(query.Sort);
        var items = query.MonthKey == 202501
            ? new[] { SampleTruckCost() }
            : Array.Empty<TruckCostMonthly>();
        return Task.FromResult(new PagedResult<TruckCostMonthly>(
            items, query.Page, query.PageSize, items.Length, items.Length));
    }

    public Task<PagedResult<PipelineRun>> GetPipelineRunsAsync(
        PipelineRunQuery query,
        CancellationToken cancellationToken)
    {
        Pagination.Offset(query.Page, query.PageSize);
        PipelineRunQueryBuilder.BuildFilter(query);
        PipelineRunQueryBuilder.BuildOrderBy(query.Sort);
        var items = query.PipelineName == "fleet_daily" && query.Status == "SUCCEEDED"
            ? new[] { SamplePipelineRun() }
            : Array.Empty<PipelineRun>();
        return Task.FromResult(new PagedResult<PipelineRun>(
            items, query.Page, query.PageSize, items.Length, items.Length));
    }

    public Task<PipelineRun?> GetPipelineRunByIdAsync(long batchId, CancellationToken cancellationToken) =>
        Task.FromResult(batchId == 42 ? SamplePipelineRun() : (PipelineRun?)null);

    public Task<IReadOnlyList<TruckCostMonthlySummary>> GetTruckCostMonthlySummaryAsync(
        TruckCostSummaryQuery query,
        CancellationToken cancellationToken)
    {
        MartQueryBuilder.BuildFilter(new TruckCostQuery(query.MonthKey, query.TruckKey, query.TruckId, query.MonthStartDateFrom, MonthStartDateTo: query.MonthStartDateTo));
        if (query.MonthStartDateFrom is not null && query.MonthStartDateTo is not null && query.MonthStartDateFrom > query.MonthStartDateTo)
        {
            throw new ArgumentException("monthStartDateFrom must be on or before monthStartDateTo.");
        }
        var items = query.MonthKey == 202501
            ? new[] { new TruckCostMonthlySummary(202501, new DateTime(2025, 1, 1), "2025-01", 1, 10, 1000, 2, 120m, 450.25m, 1, 150m, 0m, 600.25m) }
            : Array.Empty<TruckCostMonthlySummary>();
        return Task.FromResult<IReadOnlyList<TruckCostMonthlySummary>>(items);
    }

    public Task<IReadOnlyList<TruckCostMonthly>> GetTruckCostMonthlyForExportAsync(
        TruckCostQuery query,
        CancellationToken cancellationToken)
    {
        Pagination.Offset(query.Page, query.PageSize);
        MartQueryBuilder.BuildFilter(query);
        MartQueryBuilder.BuildOrderBy(query.Sort);
        var items = query.MonthKey == 202501 ? new[] { SampleTruckCost() } : Array.Empty<TruckCostMonthly>();
        if (query.TruckId == "TOO_MANY")
        {
            throw new ArgumentException($"Export would return {TruckCostCsvWriter.MaxExportRows + 1} rows, which exceeds the {TruckCostCsvWriter.MaxExportRows} row limit.");
        }
        return Task.FromResult<IReadOnlyList<TruckCostMonthly>>(items);
    }

    private static TruckCostMonthly SampleTruckCost() => new(
        "202501|TRK1", 202501, new DateTime(2025, 1, 1), 2025, 1, 1, "January", "2025-01",
        "TRK1", 100, "Volvo", 2021, "Diesel", 100, "Active", true, "3-5", "Atlanta",
        10, 1000, 12.5m, 1000, 120m, 2, 120m, 450.25m, 1, 2m, 100m, 50m, 150m,
        1m, 50000m, 0, 0m, 0m, 600.25m, 0.9876m, 0.4503m, 0.1500m, 8.33m, 3.7521m,
        null, null);

    private static PipelineRun SamplePipelineRun() => new(
        42, "fleet_daily", "fleet_daily_load", "scheduled__2025-01-01",
        new DateTimeOffset(2025, 1, 1, 0, 0, 0, TimeSpan.Zero), "SUCCEEDED", 1,
        new DateTimeOffset(2025, 1, 1, 0, 0, 0, TimeSpan.Zero),
        new DateTimeOffset(2025, 1, 1, 0, 12, 20, TimeSpan.Zero), 12.345m,
        12, 0, 28, 0, 367, 0, 0m, 0, 0);
}

internal sealed class ThrowingRepository : IPipelineReadRepository
{
    public Task<bool> CheckHealthAsync(CancellationToken cancellationToken) =>
        throw new NpgsqlException("sensitive-internal-detail");

    public Task<bool> CheckReadinessAsync(CancellationToken cancellationToken) =>
        throw new NpgsqlException("sensitive-internal-detail");

    public Task<DateTimeOffset?> GetLastSuccessfulRunAtAsync(
        string pipelineName,
        CancellationToken cancellationToken) =>
        throw new NpgsqlException("sensitive-internal-detail");

    public Task<PagedResult<TruckCostMonthly>> GetTruckCostMonthlyAsync(
        TruckCostQuery query,
        CancellationToken cancellationToken) =>
        throw new NpgsqlException("sensitive-internal-detail");

    public Task<PagedResult<PipelineRun>> GetPipelineRunsAsync(
        PipelineRunQuery query,
        CancellationToken cancellationToken) =>
        throw new NpgsqlException("sensitive-internal-detail");

    public Task<PipelineRun?> GetPipelineRunByIdAsync(long batchId, CancellationToken cancellationToken) =>
        throw new NpgsqlException("sensitive-internal-detail");

    public Task<IReadOnlyList<TruckCostMonthlySummary>> GetTruckCostMonthlySummaryAsync(
        TruckCostSummaryQuery query,
        CancellationToken cancellationToken) =>
        throw new NpgsqlException("sensitive-internal-detail");

    public Task<IReadOnlyList<TruckCostMonthly>> GetTruckCostMonthlyForExportAsync(
        TruckCostQuery query,
        CancellationToken cancellationToken) =>
        throw new NpgsqlException("sensitive-internal-detail");
}

internal sealed class CapturingLoggerProvider : ILoggerProvider
{
    public List<(LogLevel Level, Exception? Exception, string Message)> Entries { get; } = [];

    public ILogger CreateLogger(string categoryName) => new CapturingLogger(this);

    public void Dispose()
    {
    }

    private sealed class CapturingLogger(CapturingLoggerProvider provider) : ILogger
    {
        public IDisposable? BeginScope<TState>(TState state) where TState : notnull => null;

        public bool IsEnabled(LogLevel logLevel) => true;

        public void Log<TState>(
            LogLevel logLevel,
            EventId eventId,
            TState state,
            Exception? exception,
            Func<TState, Exception?, string> formatter) =>
            provider.Entries.Add((logLevel, exception, formatter(state, exception)));
    }
}
