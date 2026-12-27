// Verify the NuGet client library request shapes and decimal deserialisation.

using System.Net;
using System.Text;
using Fleet.DataPipeline.Client;
using Xunit;

namespace Fleet.DataPipeline.Api.Tests;

public sealed class ClientTests
{
    [Fact]
    public async Task GetHealthDeserialisesStatus()
    {
        var handler = new StubHandler("""{"status":"healthy"}""");
        using var http = new HttpClient(handler) { BaseAddress = new Uri("http://localhost:8080/") };
        var client = new FleetDataPipelineClient(http);

        var health = await client.GetHealthAsync();

        Assert.Equal("healthy", health.Status);
        Assert.Equal("/health", handler.LastPathAndQuery);
    }

    [Fact]
    public async Task GetTruckCostMonthlyEncodesFiltersAndPreservesDecimals()
    {
        var json = """
            {"items":[{"martKey":"202501|TRK1","totalOperatingCost":600.25,"fuelCost":450.25}],
             "page":2,"pageSize":10,"totalCount":11,"totalPages":2}
            """;
        var handler = new StubHandler(json);
        using var http = new HttpClient(handler) { BaseAddress = new Uri("http://localhost:8080/") };
        var client = new FleetDataPipelineClient(http);

        var result = await client.GetTruckCostMonthlyAsync(new TruckCostQuery(
            MonthKey: 202501,
            TruckId: "TRK-1",
            MonthStartDateFrom: new DateOnly(2025, 1, 1),
            Sort: "cost_desc",
            Page: 2,
            PageSize: 10));

        Assert.Equal(2, result.Page);
        Assert.Equal(11, result.TotalCount);
        Assert.Equal(600.25m, result.Items[0].TotalOperatingCost);
        Assert.Equal(450.25m, result.Items[0].FuelCost);
        Assert.Equal(
            "/marts/truck-cost-monthly?monthKey=202501&truckId=TRK-1&monthStartDateFrom=2025-01-01&sort=cost_desc&page=2&pageSize=10",
            handler.LastPathAndQuery);
    }

    [Fact]
    public async Task GetPipelineRunsEncodesFilters()
    {
        var handler = new StubHandler("""{"items":[],"page":1,"pageSize":50,"totalCount":0,"totalPages":0}""");
        using var http = new HttpClient(handler) { BaseAddress = new Uri("http://localhost:8080/") };
        var client = new FleetDataPipelineClient(http);

        var result = await client.GetPipelineRunsAsync(new PipelineRunQuery(
            PipelineName: "fleet daily", Status: "SUCCEEDED", Page: 1, PageSize: 5));

        Assert.Empty(result.Items);
        Assert.Equal("/pipeline/runs?pipelineName=fleet%20daily&status=SUCCEEDED&page=1&pageSize=5", handler.LastPathAndQuery);
    }

    [Fact]
    public async Task ClientSendsApiKeyAndCallsNewEndpoints()
    {
        var handler = new SequenceHandler(
            """{"status":"ready"}""",
            """{"pipelineName":"fleet_daily","lastSuccessfulRunAt":"2026-01-10T10:00:00+00:00","ageInHours":2.0,"isStale":false,"maxAgeHours":26}""",
            """{"batchId":42,"pipelineName":"fleet_daily","airflowDagId":"fleet_daily_load","airflowRunId":"r1","logicalDate":null,"status":"SUCCEEDED","attemptNumber":1,"startedAt":null,"finishedAt":null,"durationSeconds":1.0,"tasksTotal":1,"tasksFailed":0,"dbtNodesTotal":1,"dbtNodesFailed":0,"dqChecksTotal":1,"dqChecksFailed":0,"dqFailingRows":0,"reconMismatches":0,"errorsOpen":0}""",
            """[{"monthKey":202501,"monthStartDate":"2025-01-01T00:00:00","yearMonth":"2025-01","rowCount":1,"tripsCount":10,"distanceMiles":1000,"fuelPurchasesCount":2,"fuelGallons":120.0,"fuelCost":450.25,"maintenanceOrders":1,"maintenanceCost":150.0,"damageCost":0.0,"totalOperatingCost":600.25}]""",
            "mart_key,month_key\n202501|TRK1,202501\n");
        using var http = new HttpClient(handler) { BaseAddress = new Uri("http://localhost:8080/") };
        var client = new FleetDataPipelineClient(http, apiKey: "secret-key");

        var ready = await client.GetReadinessAsync();
        var freshness = await client.GetPipelineFreshnessAsync();
        var run = await client.GetPipelineRunByIdAsync(42);
        var summary = await client.GetTruckCostMonthlySummaryAsync(new TruckCostSummaryQuery(MonthKey: 202501, MonthStartDateTo: new DateOnly(2025, 12, 1)));
        var csv = await client.GetTruckCostMonthlyCsvAsync(new TruckCostQuery(MonthKey: 202501));

        Assert.Equal("ready", ready.Status);
        Assert.False(freshness.IsStale);
        Assert.Equal(42, run.BatchId);
        Assert.Equal(600.25m, summary[0].TotalOperatingCost);
        Assert.Contains("202501|TRK1", csv);
        Assert.All(handler.SeenApiKeys, key => Assert.Equal("secret-key", key));
        Assert.Contains("/pipeline/runs/42", handler.Paths);
        Assert.Contains("/marts/truck-cost-monthly/summary?monthKey=202501&monthStartDateTo=2025-12-01", handler.Paths);
    }

    [Fact]
    public async Task ClientPropagatesHttpErrors()
    {
        var handler = new StubHandler("""{"error":"bad request"}""", HttpStatusCode.BadRequest);
        using var http = new HttpClient(handler) { BaseAddress = new Uri("http://localhost:8080/") };
        var client = new FleetDataPipelineClient(http);

        await Assert.ThrowsAsync<HttpRequestException>(() => client.GetPipelineRunsAsync());
    }

    [Fact]
    public void ClientRequiresBaseAddress()
    {
        using var http = new HttpClient();
        Assert.Throws<ArgumentException>(() => new FleetDataPipelineClient(http));
    }

    private sealed class StubHandler(string body, HttpStatusCode status = HttpStatusCode.OK) : HttpMessageHandler
    {
        public string? LastPathAndQuery { get; private set; }

        protected override Task<HttpResponseMessage> SendAsync(
            HttpRequestMessage request,
            CancellationToken cancellationToken)
        {
            LastPathAndQuery = request.RequestUri?.PathAndQuery;
            return Task.FromResult(new HttpResponseMessage(status)
            {
                Content = new StringContent(body, Encoding.UTF8, "application/json"),
            });
        }
    }

    private sealed class SequenceHandler(params string[] bodies) : HttpMessageHandler
    {
        private int _index;
        public List<string?> Paths { get; } = [];
        public List<string?> SeenApiKeys { get; } = [];

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            Paths.Add(request.RequestUri?.PathAndQuery);
            SeenApiKeys.Add(request.Headers.TryGetValues("X-Api-Key", out var values) ? values.SingleOrDefault() : null);
            var body = bodies[Math.Min(_index++, bodies.Length - 1)];
            var contentType = body.TrimStart().StartsWith('{') || body.TrimStart().StartsWith('[') ? "application/json" : "text/csv";
            return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new StringContent(body, Encoding.UTF8, contentType),
            });
        }
    }
}
