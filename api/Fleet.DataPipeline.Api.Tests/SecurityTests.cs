// Verify API-key auth, rate limiting, timeout config and the read-only role.

using System.Net;
using System.Text.Json;
using Fleet.DataPipeline.Api.Configuration;
using Fleet.DataPipeline.Api.Middleware;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.Configuration;
using Npgsql;
using Xunit;

namespace Fleet.DataPipeline.Api.Tests;

public sealed class SecurityTests : IClassFixture<ApiFixture>
{
    private const string Key = "test-secret-key";

    private readonly ApiFixture _fixture;

    public SecurityTests(ApiFixture fixture) => _fixture = fixture;

    private HttpClient ClientWithKeySetting(string? key = Key)
    {
        var factory = _fixture.CreateFactory(builder =>
        {
            if (key is not null)
            {
                builder.UseSetting("FLEET_API_KEY", key);
            }
        });
        return factory.CreateClient();
    }

    [Fact]
    public async Task MissingApiKeyReturns401()
    {
        using var client = ClientWithKeySetting();
        var response = await client.GetAsync("/marts/truck-cost-monthly");

        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        Assert.DoesNotContain(Key, body, StringComparison.Ordinal);
        using var document = JsonDocument.Parse(body);
        Assert.Equal("Unauthorized.", document.RootElement.GetProperty("error").GetString());
    }

    [Fact]
    public async Task WrongApiKeyReturns401()
    {
        using var client = ClientWithKeySetting();
        client.DefaultRequestHeaders.Add("X-Api-Key", "wrong-key-that-is-longer");
        var response = await client.GetAsync("/pipeline/runs");

        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        Assert.DoesNotContain("wrong-key-that-is-longer", body, StringComparison.Ordinal);
    }

    [Fact]
    public async Task CorrectApiKeyReturnsContent()
    {
        using var client = ClientWithKeySetting();
        client.DefaultRequestHeaders.Add("X-Api-Key", Key);
        var response = await client.GetAsync("/marts/truck-cost-monthly?monthKey=202501");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal(600.25m, document.RootElement.GetProperty("items")[0].GetProperty("totalOperatingCost").GetDecimal());
    }

    [Fact]
    public async Task HealthStaysOpenWithApiKeyConfigured()
    {
        using var client = ClientWithKeySetting();
        var response = await client.GetAsync("/health");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal("healthy", document.RootElement.GetProperty("status").GetString());
    }

    [Theory]
    [InlineData("test-secret-key", "test-secret-key", true)]
    [InlineData("wrong", "test-secret-key", false)]
    [InlineData("test-secret-key-longer", "test-secret-key", false)]
    [InlineData(null, "test-secret-key", false)]
    [InlineData("", "test-secret-key", false)]
    public void ApiKeyComparisonMatchesOnlyExactKey(string? provided, string configured, bool expected) =>
        Assert.Equal(expected, ApiKeyMiddleware.Matches(provided, configured));

    [Fact]
    public void ProductionWithoutApiKeyRefusesToStart()
    {
        using var factory = new WebApplicationFactory<Program>()
            .WithWebHostBuilder(builder => builder.UseEnvironment("Production"));
        Assert.ThrowsAny<Exception>(() => factory.CreateClient());
    }

    [Fact]
    public async Task SwaggerIsNotServedOutsideDevelopment()
    {
        using var client = _fixture.CreateFactory(builder =>
        {
            builder.UseEnvironment("Production");
            builder.UseSetting("FLEET_API_KEY", Key);
        }).CreateClient();
        client.DefaultRequestHeaders.Add("X-Api-Key", Key);

        var response = await client.GetAsync("/swagger/v1/swagger.json");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task RateLimitReturns429WithJsonBody()
    {
        var factory = _fixture.CreateFactory(builder =>
            builder.UseSetting("FLEET_API_RATE_LIMIT_PER_MINUTE", "2"));
        using var client = factory.CreateClient();

        Assert.Equal(HttpStatusCode.OK, (await client.GetAsync("/marts/truck-cost-monthly?monthKey=202501")).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await client.GetAsync("/marts/truck-cost-monthly?monthKey=202501")).StatusCode);
        var limited = await client.GetAsync("/marts/truck-cost-monthly?monthKey=202501");

        Assert.Equal(HttpStatusCode.TooManyRequests, limited.StatusCode);
        using var document = JsonDocument.Parse(await limited.Content.ReadAsStringAsync());
        Assert.Equal("Too many requests.", document.RootElement.GetProperty("error").GetString());
        Assert.Equal("60", limited.Headers.RetryAfter?.ToString());
    }

    [Fact]
    public async Task InjectionStringIsTreatedAsFilterValue()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync(
            "/marts/truck-cost-monthly?truckId=" + Uri.EscapeDataString("TRK' OR 1=1; DROP TABLE marts.mart_truck_cost_monthly; --"));

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal(0, document.RootElement.GetProperty("items").GetArrayLength());
    }

    [Fact]
    public void ApiOptionsRejectInvalidRateLimit()
    {
        var config = new ConfigurationBuilder()
            .AddInMemoryCollection(new Dictionary<string, string?> { ["FLEET_API_RATE_LIMIT_PER_MINUTE"] = "0" })
            .Build();
        Assert.Throws<InvalidOperationException>(() => new ApiOptions(config));
    }

    [Fact]
    public async Task FleetApiRoRoleHasOnlySelectWhenRoleChecked()
    {
        if (Environment.GetEnvironmentVariable("FLEET_API_INTEGRATION") != "1" ||
            Environment.GetEnvironmentVariable("FLEET_API_ROLE_CHECK") != "1")
        {
            return;
        }

        var configuration = new ConfigurationBuilder().AddEnvironmentVariables().Build();
        var options = new DatabaseOptions(configuration);
        await using var connection = new NpgsqlConnection(options.ConnectionString);
        await connection.OpenAsync();
        var mart = $"{options.MartsSchema}.mart_truck_cost_monthly";
        foreach (var table in new[] { mart, "audit.v_batch_summary" })
        {
            Assert.True(await HasTablePrivilege(connection, table, "SELECT"));
            Assert.False(await HasTablePrivilege(connection, table, "INSERT"));
            Assert.False(await HasTablePrivilege(connection, table, "UPDATE"));
            Assert.False(await HasTablePrivilege(connection, table, "DELETE"));
        }

        Assert.False(await HasSchemaPrivilege(connection, options.MartsSchema, "CREATE"));
        Assert.False(await HasSchemaPrivilege(connection, "audit", "CREATE"));
    }

    private static async Task<bool> HasTablePrivilege(NpgsqlConnection connection, string table, string privilege)
    {
        await using var command = new NpgsqlCommand(
            "SELECT has_table_privilege('fleet_api_ro', @table, @privilege)", connection)
        {
            Parameters =
            {
                new NpgsqlParameter("table", table),
                new NpgsqlParameter("privilege", privilege),
            },
        };
        return (bool)(await command.ExecuteScalarAsync())!;
    }

    private static async Task<bool> HasSchemaPrivilege(NpgsqlConnection connection, string schema, string privilege)
    {
        await using var command = new NpgsqlCommand(
            "SELECT has_schema_privilege('fleet_api_ro', @schema, @privilege)", connection)
        {
            Parameters =
            {
                new NpgsqlParameter("schema", schema),
                new NpgsqlParameter("privilege", privilege),
            },
        };
        return (bool)(await command.ExecuteScalarAsync())!;
    }
}
