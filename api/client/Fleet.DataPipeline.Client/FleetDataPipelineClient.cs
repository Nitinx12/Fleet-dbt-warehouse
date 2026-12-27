// Small typed HTTP client for the read-only fleet data pipeline API.

using System.Text.Json;

namespace Fleet.DataPipeline.Client;

public sealed class FleetDataPipelineClient
{
    private static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web);

    private readonly HttpClient _httpClient;

    public FleetDataPipelineClient(HttpClient httpClient, string? apiKey = null)
    {
        _httpClient = httpClient ?? throw new ArgumentNullException(nameof(httpClient));
        if (httpClient.BaseAddress is null)
        {
            throw new ArgumentException("HttpClient must have a BaseAddress.", nameof(httpClient));
        }

        if (!string.IsNullOrWhiteSpace(apiKey))
        {
            _httpClient.DefaultRequestHeaders.Remove("X-Api-Key");
            _httpClient.DefaultRequestHeaders.Add("X-Api-Key", apiKey);
        }
    }

    public async Task<HealthResponse> GetHealthAsync(CancellationToken cancellationToken = default) =>
        await GetAsync<HealthResponse>("/health", cancellationToken);

    public async Task<HealthResponse> GetReadinessAsync(CancellationToken cancellationToken = default) =>
        await GetAsync<HealthResponse>("/health/ready", cancellationToken);

    public async Task<PipelineFreshness> GetPipelineFreshnessAsync(CancellationToken cancellationToken = default) =>
        await GetAsync<PipelineFreshness>("/pipeline/freshness", cancellationToken);

    public async Task<PagedResult<TruckCostMonthly>> GetTruckCostMonthlyAsync(
        TruckCostQuery? query = null,
        CancellationToken cancellationToken = default)
    {
        var q = query ?? new TruckCostQuery();
        var parameters = BuildQuery(
            ("monthKey", q.MonthKey?.ToString(System.Globalization.CultureInfo.InvariantCulture)),
            ("truckKey", q.TruckKey),
            ("truckId", q.TruckId),
            ("monthStartDateFrom", q.MonthStartDateFrom?.ToString("yyyy-MM-dd", System.Globalization.CultureInfo.InvariantCulture)),
            ("monthStartDateTo", q.MonthStartDateTo?.ToString("yyyy-MM-dd", System.Globalization.CultureInfo.InvariantCulture)),
            ("sort", q.Sort),
            ("page", q.Page.ToString(System.Globalization.CultureInfo.InvariantCulture)),
            ("pageSize", q.PageSize.ToString(System.Globalization.CultureInfo.InvariantCulture)));

        return await GetAsync<PagedResult<TruckCostMonthly>>(
            "/marts/truck-cost-monthly" + parameters, cancellationToken);
    }

    public async Task<PagedResult<PipelineRun>> GetPipelineRunsAsync(
        PipelineRunQuery? query = null,
        CancellationToken cancellationToken = default)
    {
        var q = query ?? new PipelineRunQuery();
        var parameters = BuildQuery(
            ("pipelineName", q.PipelineName),
            ("status", q.Status),
            ("sort", q.Sort),
            ("page", q.Page.ToString(System.Globalization.CultureInfo.InvariantCulture)),
            ("pageSize", q.PageSize.ToString(System.Globalization.CultureInfo.InvariantCulture)));

        return await GetAsync<PagedResult<PipelineRun>>("/pipeline/runs" + parameters, cancellationToken);
    }

    public async Task<PipelineRun> GetPipelineRunByIdAsync(
        long id,
        CancellationToken cancellationToken = default) =>
        await GetAsync<PipelineRun>($"/pipeline/runs/{id.ToString(System.Globalization.CultureInfo.InvariantCulture)}", cancellationToken);

    public async Task<IReadOnlyList<TruckCostMonthlySummary>> GetTruckCostMonthlySummaryAsync(
        TruckCostSummaryQuery? query = null,
        CancellationToken cancellationToken = default)
    {
        var q = query ?? new TruckCostSummaryQuery();
        var parameters = BuildQuery(
            ("monthKey", q.MonthKey?.ToString(System.Globalization.CultureInfo.InvariantCulture)),
            ("truckKey", q.TruckKey),
            ("truckId", q.TruckId),
            ("monthStartDateFrom", q.MonthStartDateFrom?.ToString("yyyy-MM-dd", System.Globalization.CultureInfo.InvariantCulture)),
            ("monthStartDateTo", q.MonthStartDateTo?.ToString("yyyy-MM-dd", System.Globalization.CultureInfo.InvariantCulture)));
        return await GetAsync<IReadOnlyList<TruckCostMonthlySummary>>(
            "/marts/truck-cost-monthly/summary" + parameters, cancellationToken);
    }

    public async Task<string> GetTruckCostMonthlyCsvAsync(
        TruckCostQuery? query = null,
        CancellationToken cancellationToken = default)
    {
        var q = query ?? new TruckCostQuery();
        var parameters = BuildQuery(
            ("monthKey", q.MonthKey?.ToString(System.Globalization.CultureInfo.InvariantCulture)),
            ("truckKey", q.TruckKey),
            ("truckId", q.TruckId),
            ("monthStartDateFrom", q.MonthStartDateFrom?.ToString("yyyy-MM-dd", System.Globalization.CultureInfo.InvariantCulture)),
            ("monthStartDateTo", q.MonthStartDateTo?.ToString("yyyy-MM-dd", System.Globalization.CultureInfo.InvariantCulture)),
            ("sort", q.Sort),
            ("page", q.Page.ToString(System.Globalization.CultureInfo.InvariantCulture)),
            ("pageSize", q.PageSize.ToString(System.Globalization.CultureInfo.InvariantCulture)));
        using var response = await _httpClient.GetAsync("/marts/truck-cost-monthly/export.csv" + parameters, cancellationToken);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadAsStringAsync(cancellationToken);
    }

    private async Task<T> GetAsync<T>(string requestUri, CancellationToken cancellationToken)
    {
        using var response = await _httpClient.GetAsync(requestUri, cancellationToken);
        response.EnsureSuccessStatusCode();
        await using var stream = await response.Content.ReadAsStreamAsync(cancellationToken);
        return await JsonSerializer.DeserializeAsync<T>(stream, JsonOptions, cancellationToken)
            ?? throw new InvalidOperationException("API returned an empty response body.");
    }

    private static string BuildQuery(params (string Key, string? Value)[] items)
    {
        var pairs = items
            .Where(item => item.Value is not null)
            .Select(item => $"{Uri.EscapeDataString(item.Key)}={Uri.EscapeDataString(item.Value!)}")
            .ToArray();

        return pairs.Length == 0 ? string.Empty : "?" + string.Join("&", pairs);
    }
}
