// Optional database-backed verification; enabled with FLEET_API_INTEGRATION=1.

using System.Net;
using System.Text.Json;
using Microsoft.AspNetCore.Mvc.Testing;
using Xunit;

namespace Fleet.DataPipeline.Api.Tests;

public sealed class IntegrationTests : IClassFixture<IntegrationTests.RealDatabaseFactory>
{
    private readonly RealDatabaseFactory _factory;

    public IntegrationTests(RealDatabaseFactory factory) => _factory = factory;

    [Fact]
    public async Task EndToEndAgainstConfiguredWarehouse()
    {
        if (Environment.GetEnvironmentVariable("FLEET_API_INTEGRATION") != "1")
        {
            return;
        }

        using var client = _factory.CreateClient();

        var health = await client.GetAsync("/health");
        Assert.Equal(HttpStatusCode.OK, health.StatusCode);

        var marts = await client.GetAsync("/marts/truck-cost-monthly?page=1&pageSize=3");
        Assert.Equal(HttpStatusCode.OK, marts.StatusCode);
        using var martsDoc = JsonDocument.Parse(await marts.Content.ReadAsStringAsync());
        Assert.True(martsDoc.RootElement.GetProperty("totalCount").GetInt64() > 0);
        Assert.True(martsDoc.RootElement.GetProperty("items").GetArrayLength() > 0);
        var firstMart = martsDoc.RootElement.GetProperty("items")[0];
        Assert.True(firstMart.TryGetProperty("totalOperatingCost", out var cost));
        Assert.Equal(JsonValueKind.Number, cost.ValueKind);
        Assert.True(cost.TryGetDecimal(out _));
        Assert.False(firstMart.TryGetProperty("dimHash", out _));

        var empty = await client.GetAsync("/marts/truck-cost-monthly?monthKey=999999");
        Assert.Equal(HttpStatusCode.OK, empty.StatusCode);
        using var emptyDoc = JsonDocument.Parse(await empty.Content.ReadAsStringAsync());
        Assert.Equal(0, emptyDoc.RootElement.GetProperty("totalCount").GetInt64());

        var runs = await client.GetAsync("/pipeline/runs?page=1&pageSize=3");
        Assert.Equal(HttpStatusCode.OK, runs.StatusCode);
        using var runsDoc = JsonDocument.Parse(await runs.Content.ReadAsStringAsync());
        Assert.True(runsDoc.RootElement.GetProperty("totalCount").GetInt64() > 0);
        var firstRun = runsDoc.RootElement.GetProperty("items")[0];
        Assert.False(firstRun.TryGetProperty("errorMessage", out _));
        Assert.False(firstRun.TryGetProperty("triggeredBy", out _));

        var succeeded = await client.GetAsync("/pipeline/runs?status=SUCCEEDED&pageSize=2");
        Assert.Equal(HttpStatusCode.OK, succeeded.StatusCode);
        using var succeededDoc = JsonDocument.Parse(await succeeded.Content.ReadAsStringAsync());
        foreach (var item in succeededDoc.RootElement.GetProperty("items").EnumerateArray())
        {
            Assert.Equal("SUCCEEDED", item.GetProperty("status").GetString());
        }
    }

    public sealed class RealDatabaseFactory : WebApplicationFactory<Program>
    {
    }
}
