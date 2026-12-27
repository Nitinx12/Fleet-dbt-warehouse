// Verify month range, run-by-id, summary, CSV export and client extensions.

using System.Net;
using System.Text.Json;
using Fleet.DataPipeline.Api.Data;
using Fleet.DataPipeline.Api.Models;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.DependencyInjection;
using Xunit;

namespace Fleet.DataPipeline.Api.Tests;

public sealed class Phase5Tests : IClassFixture<ApiFixture>
{
    private readonly ApiFixture _fixture;
    public Phase5Tests(ApiFixture fixture) => _fixture = fixture;

    [Fact]
    public void MonthStartDateToFilterIsInclusiveAndBounded()
    {
        var filter = MartQueryBuilder.BuildFilter(new TruckCostQuery(
            MonthStartDateFrom: new DateOnly(2025, 1, 1),
            MonthStartDateTo: new DateOnly(2025, 3, 1)));

        Assert.Contains("month_start_date >= @month_start_date_from", filter.WhereSql);
        Assert.Contains("month_start_date <= @month_start_date_to", filter.WhereSql);
        Assert.Equal(new DateTime(2025, 1, 1), filter.Parameters[0].Value);
        Assert.Equal(new DateTime(2025, 3, 1), filter.Parameters[1].Value);
    }

    [Fact]
    public void ReversedDateRangeReturns400()
    {
        var ex = Assert.Throws<ArgumentException>(() => MartQueryBuilder.BuildFilter(new TruckCostQuery(
            MonthStartDateFrom: new DateOnly(2025, 3, 1),
            MonthStartDateTo: new DateOnly(2025, 1, 1))));
        Assert.Contains("monthStartDateFrom", ex.Message);
    }

    [Fact]
    public async Task ReversedDateRangeEndpointReturns400()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/marts/truck-cost-monthly?monthStartDateFrom=2025-03-01&monthStartDateTo=2025-01-01");
        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }

    [Fact]
    public async Task PipelineRunByIdReturns200()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/pipeline/runs/42");
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal(42L, document.RootElement.GetProperty("batchId").GetInt64());
        Assert.False(document.RootElement.TryGetProperty("errorMessage", out _));
    }

    [Fact]
    public async Task PipelineRunByIdReturns404WhenMissing()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/pipeline/runs/999999");
        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task SummaryReturnsMonthTotals()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/marts/truck-cost-monthly/summary?monthKey=202501");
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        var item = document.RootElement[0];
        Assert.Equal(202501, item.GetProperty("monthKey").GetInt32());
        Assert.Equal(1, item.GetProperty("rowCount").GetInt64());
        Assert.Equal(600.25m, item.GetProperty("totalOperatingCost").GetDecimal());
        Assert.Equal(450.25m, item.GetProperty("fuelCost").GetDecimal());
    }

    [Fact]
    public async Task SummaryReturnsEmptyArrayForNoMatch()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/marts/truck-cost-monthly/summary?monthKey=209912");
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Empty(document.RootElement.EnumerateArray());
    }

    [Fact]
    public async Task CsvExportReturnsEscapedCsv()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/marts/truck-cost-monthly/export.csv?monthKey=202501");
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal("text/csv", response.Content.Headers.ContentType?.MediaType);
        var body = await response.Content.ReadAsStringAsync();
        Assert.StartsWith("mart_key,month_key,", body);
        Assert.Contains("202501|TRK1", body);
        Assert.Contains("600.25", body);
        Assert.DoesNotContain("dim_hash", body);
    }

    [Fact]
    public async Task CsvExportRejectsOverLimit()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/marts/truck-cost-monthly/export.csv?truckId=TOO_MANY");
        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        Assert.Contains("10000", body);
    }

    [Fact]
    public async Task NewEndpointsRequireApiKeyWhenConfigured()
    {
        var factory = _fixture.CreateFactory(builder => builder.UseSetting("FLEET_API_KEY", "k"));
        using var client = factory.CreateClient();

        Assert.Equal(HttpStatusCode.Unauthorized, (await client.GetAsync("/pipeline/runs/42")).StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await client.GetAsync("/marts/truck-cost-monthly/summary")).StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await client.GetAsync("/marts/truck-cost-monthly/export.csv")).StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await client.GetAsync("/pipeline/freshness")).StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await client.GetAsync("/health/ready")).StatusCode);
    }

    [Fact]
    public void CsvEscapesFormulaInjectionAndQuotes()
    {
        Assert.Equal("\"'=HYPERLINK(\"\"x\"\")\"", TruckCostCsvWriter.Escape("=HYPERLINK(\"x\")"));
        Assert.Equal("'+1", TruckCostCsvWriter.Escape("+1"));
        Assert.Equal("'-1", TruckCostCsvWriter.Escape("-1"));
        Assert.Equal("'@SUM(A1)", TruckCostCsvWriter.Escape("@SUM(A1)"));
        Assert.Equal("\"a,b\"", TruckCostCsvWriter.Escape("a,b"));
        Assert.Equal("\"a\"\"b\"", TruckCostCsvWriter.Escape("a\"b"));
        Assert.Equal("safe", TruckCostCsvWriter.Escape("safe"));
    }
}
