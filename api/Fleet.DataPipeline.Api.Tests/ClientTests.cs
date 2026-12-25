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
}
