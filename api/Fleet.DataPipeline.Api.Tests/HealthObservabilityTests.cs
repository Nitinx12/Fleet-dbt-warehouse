// Verify readiness, freshness (with controlled time), request logs and OTel gating.

using System.Net;
using System.Text.Json;
using Fleet.DataPipeline.Api.Configuration;
using Fleet.DataPipeline.Api.Data;
using Fleet.DataPipeline.Api.Models;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Xunit;

namespace Fleet.DataPipeline.Api.Tests;

public sealed class HealthObservabilityTests : IClassFixture<ApiFixture>
{
    private static readonly DateTimeOffset Now = new(2026, 1, 10, 12, 0, 0, TimeSpan.Zero);

    private readonly ApiFixture _fixture;

    public HealthObservabilityTests(ApiFixture fixture) => _fixture = fixture;

    private HttpClient ClientWith(FakeRepository repository)
    {
        var factory = _fixture.CreateFactory(builder => builder.ConfigureTestServices(services =>
        {
            services.AddSingleton<IPipelineReadRepository>(repository);
            services.AddSingleton<TimeProvider>(new FixedTimeProvider(Now));
        }));
        return factory.CreateClient();
    }

    [Fact]
    public async Task ReadyReturnsReadyWhenBothObjectsReadable()
    {
        using var client = _fixture.CreateClient();
        var response = await client.GetAsync("/health/ready");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal("ready", document.RootElement.GetProperty("status").GetString());
    }

    [Fact]
    public async Task ReadyReturnsNotReadyWhenRepositoryReportsFalse()
    {
        using var client = ClientWith(new FakeRepository(healthy: false));
        var response = await client.GetAsync("/health/ready");

        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal("not_ready", document.RootElement.GetProperty("status").GetString());
    }

    [Fact]
    public async Task ReadyReturns503WithoutDetailsWhenDatabaseDown()
    {
        var factory = _fixture.CreateFactory(builder => builder.ConfigureTestServices(services =>
            services.AddSingleton<IPipelineReadRepository>(new ThrowingRepository())));
        using var client = factory.CreateClient();

        var response = await client.GetAsync("/health/ready");

        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        Assert.DoesNotContain("sensitive-internal-detail", body, StringComparison.Ordinal);
        using var document = JsonDocument.Parse(body);
        Assert.Equal("not_ready", document.RootElement.GetProperty("status").GetString());
    }

    [Fact]
    public async Task FreshnessReportsFreshRun()
    {
        using var client = ClientWith(new FakeRepository(true, Now.AddHours(-2)));
        var response = await client.GetAsync("/pipeline/freshness");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        var root = document.RootElement;
        Assert.Equal("fleet_daily", root.GetProperty("pipelineName").GetString());
        Assert.Equal(Now.AddHours(-2), root.GetProperty("lastSuccessfulRunAt").GetDateTimeOffset());
        Assert.Equal(2m, root.GetProperty("ageInHours").GetDecimal());
        Assert.False(root.GetProperty("isStale").GetBoolean());
        Assert.Equal(26m, root.GetProperty("maxAgeHours").GetDecimal());
    }

    [Fact]
    public async Task FreshnessReportsStaleRunWith200()
    {
        using var client = ClientWith(new FakeRepository(true, Now.AddHours(-30)));
        var response = await client.GetAsync("/pipeline/freshness");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.True(document.RootElement.GetProperty("isStale").GetBoolean());
        Assert.Equal(30m, document.RootElement.GetProperty("ageInHours").GetDecimal());
    }

    [Fact]
    public async Task FreshnessReportsNeverRun()
    {
        using var client = ClientWith(new FakeRepository(true, lastSuccessfulRunAt: null));
        var response = await client.GetAsync("/pipeline/freshness");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal(JsonValueKind.Null, document.RootElement.GetProperty("lastSuccessfulRunAt").ValueKind);
        Assert.Equal(JsonValueKind.Null, document.RootElement.GetProperty("ageInHours").ValueKind);
        Assert.True(document.RootElement.GetProperty("isStale").GetBoolean());
    }

    [Fact]
    public async Task FreshnessReturns503WhenObjectMissingOrDatabaseDown()
    {
        var factory = _fixture.CreateFactory(builder => builder.ConfigureTestServices(services =>
            services.AddSingleton<IPipelineReadRepository>(new ThrowingRepository())));
        using var client = factory.CreateClient();

        var response = await client.GetAsync("/pipeline/freshness");

        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        Assert.DoesNotContain("sensitive-internal-detail", body, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData(-26, false)]
    [InlineData(-27, true)]
    [InlineData(-2, false)]
    public void FreshnessCalculatorBoundary(double hoursAgo, bool expectedStale)
    {
        var result = FreshnessCalculator.Compute("fleet_daily", Now.AddHours(hoursAgo), Now, 26m);
        Assert.Equal(expectedStale, result.IsStale);
        Assert.Equal((decimal)Math.Abs(hoursAgo), result.AgeInHours);
    }

    [Fact]
    public void FreshnessCalculatorClampsFutureRunToZeroAge()
    {
        var result = FreshnessCalculator.Compute("fleet_daily", Now.AddHours(5), Now, 26m);
        Assert.Equal(0m, result.AgeInHours);
        Assert.False(result.IsStale);
    }

    [Fact]
    public async Task RequestLogContainsRouteStatusAndDurationWithoutQuery()
    {
        var logger = new CapturingLoggerProvider();
        var factory = _fixture.CreateFactory(builder => builder.ConfigureTestServices(services =>
            services.AddSingleton<ILoggerProvider>(logger)));
        using var client = factory.CreateClient();

        var response = await client.GetAsync("/health?monthKey=202501");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Contains(logger.Entries, entry =>
            entry.Message.Contains("GET", StringComparison.Ordinal) &&
            entry.Message.Contains("200", StringComparison.Ordinal) &&
            entry.Message.Contains("ms", StringComparison.Ordinal) &&
            !entry.Message.Contains("monthKey", StringComparison.Ordinal));
    }

    [Fact]
    public void OtelEndpointDefaultsToDisabled()
    {
        var config = new ConfigurationBuilder().AddInMemoryCollection(new Dictionary<string, string?>()).Build();
        Assert.Null(new ApiOptions(config).OtelExporterEndpoint);
    }

    [Fact]
    public void OtelEndpointIsReadWhenConfigured()
    {
        var config = new ConfigurationBuilder()
            .AddInMemoryCollection(new Dictionary<string, string?>
            {
                ["OTEL_EXPORTER_OTLP_ENDPOINT"] = "http://localhost:4317",
            })
            .Build();
        Assert.Equal("http://localhost:4317", new ApiOptions(config).OtelExporterEndpoint);
    }

    private sealed class FixedTimeProvider(DateTimeOffset now) : TimeProvider
    {
        public override DateTimeOffset GetUtcNow() => now;
    }
}
