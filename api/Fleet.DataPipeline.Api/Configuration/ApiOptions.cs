// API key, rate-limit and freshness settings from environment variables.

using System.Globalization;

namespace Fleet.DataPipeline.Api.Configuration;

public sealed class ApiOptions(IConfiguration configuration)
{
    public string? ApiKey { get; } = NullIfBlank(configuration["FLEET_API_KEY"]);

    public int RateLimitPermitLimit { get; } =
        ParsePositiveInt(configuration, "FLEET_API_RATE_LIMIT_PER_MINUTE", 300);

    public string FreshnessPipelineName { get; } =
        NullIfBlank(configuration["FLEET_API_FRESHNESS_PIPELINE_NAME"]) ?? "fleet_daily";

    public decimal FreshnessMaxAgeHours { get; } =
        ParsePositiveDecimal(configuration, "FLEET_API_FRESHNESS_MAX_AGE_HOURS", 26m);

    public string? OtelExporterEndpoint { get; } =
        NullIfBlank(configuration["OTEL_EXPORTER_OTLP_ENDPOINT"]);

    internal static string? NullIfBlank(string? value) =>
        string.IsNullOrWhiteSpace(value) ? null : value;

    internal static int ParsePositiveInt(IConfiguration configuration, string name, int defaultValue)
    {
        var raw = configuration[name];
        if (string.IsNullOrWhiteSpace(raw))
        {
            return defaultValue;
        }

        if (!int.TryParse(raw, NumberStyles.Integer, CultureInfo.InvariantCulture, out var value) || value < 1)
        {
            throw new InvalidOperationException($"{name} must be a positive integer.");
        }

        return value;
    }

    internal static decimal ParsePositiveDecimal(
        IConfiguration configuration, string name, decimal defaultValue)
    {
        var raw = configuration[name];
        if (string.IsNullOrWhiteSpace(raw))
        {
            return defaultValue;
        }

        if (!decimal.TryParse(raw, NumberStyles.Number, CultureInfo.InvariantCulture, out var value) || value <= 0)
        {
            throw new InvalidOperationException($"{name} must be a positive number.");
        }

        return value;
    }
}
