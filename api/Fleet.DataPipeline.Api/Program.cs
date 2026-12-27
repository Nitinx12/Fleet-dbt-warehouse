// Read-only ASP.NET Core API over fleet marts and audit batch summaries.

using Fleet.DataPipeline.Api.Configuration;
using Fleet.DataPipeline.Api.Data;
using Fleet.DataPipeline.Api.Middleware;
using Fleet.DataPipeline.Api.Models;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.RateLimiting;
using Microsoft.OpenApi;
using Npgsql;
using OpenTelemetry.Metrics;
using OpenTelemetry.Resources;

var builder = WebApplication.CreateBuilder(args);

var apiOptions = new ApiOptions(builder.Configuration);
if (!builder.Environment.IsDevelopment() && apiOptions.ApiKey is null)
{
    throw new InvalidOperationException("FLEET_API_KEY must be set outside Development.");
}

builder.Services.AddSingleton(apiOptions);
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton<DatabaseOptions>();

if (apiOptions.OtelExporterEndpoint is { } otlpEndpoint)
{
    builder.Services.AddOpenTelemetry().WithMetrics(metrics =>
    {
        metrics.AddAspNetCoreInstrumentation();
        metrics.AddRuntimeInstrumentation();
        metrics.AddMeter("Fleet.DataPipeline.Api");
        metrics.ConfigureResource(resource => resource.AddService("Fleet.DataPipeline.Api"));
        metrics.AddOtlpExporter(exporter => exporter.Endpoint = new Uri(otlpEndpoint));
    });
}
builder.Services.AddRateLimiter(options =>
{
    options.RejectionStatusCode = StatusCodes.Status429TooManyRequests;
    options.AddFixedWindowLimiter("api", limiter =>
    {
        limiter.PermitLimit = apiOptions.RateLimitPermitLimit;
        limiter.Window = TimeSpan.FromMinutes(1);
        limiter.QueueLimit = 0;
    });
    options.OnRejected = async (context, cancellationToken) =>
    {
        context.HttpContext.Response.Headers.RetryAfter = "60";
        await context.HttpContext.Response.WriteAsJsonAsync(
            new { error = "Too many requests." }, cancellationToken);
    };
});
builder.Services.AddSingleton<IDbConnectionFactory, NpgsqlConnectionFactory>();
builder.Services.AddScoped<IPipelineReadRepository, NpgsqlReadOnlyRepository>();
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen(options =>
{
    options.SwaggerDoc("v1", new OpenApiInfo
    {
        Title = "Fleet Data Pipeline API",
        Version = "0.1.0",
        Description = "Read-only access to fleet warehouse marts and audit batch summaries.",
    });
});

var app = builder.Build();

app.UseMiddleware<GlobalExceptionMiddleware>();
app.UseMiddleware<RequestLoggingMiddleware>();
app.UseMiddleware<ApiKeyMiddleware>();
app.UseRateLimiter();

if (app.Environment.IsDevelopment())
{
    app.UseSwagger();
    app.UseSwaggerUI();
}

app.MapGet("/", (IHostEnvironment environment) =>
    environment.IsDevelopment()
        ? Results.Redirect("/swagger")
        : Results.NotFound())
.ExcludeFromDescription();

app.MapGet("/health", async (
    IPipelineReadRepository repository,
    CancellationToken cancellationToken,
    ILogger<Program> logger) =>
{
    try
    {
        return await repository.CheckHealthAsync(cancellationToken)
            ? Results.Ok(new { status = "healthy" })
            : Results.Json(new { status = "unhealthy" }, statusCode: StatusCodes.Status503ServiceUnavailable);
    }
    catch (Exception ex) when (ex is NpgsqlException or InvalidOperationException or TimeoutException)
    {
        logger.LogError(ex, "Warehouse health check failed.");
        return Results.Json(new { status = "unhealthy" }, statusCode: StatusCodes.Status503ServiceUnavailable);
    }
})
.WithName("Health")
.WithTags("Health")
.Produces(StatusCodes.Status200OK)
.Produces(StatusCodes.Status503ServiceUnavailable);

app.MapGet("/health/ready", async (
    IPipelineReadRepository repository,
    CancellationToken cancellationToken,
    ILogger<Program> logger) =>
{
    try
    {
        return await repository.CheckReadinessAsync(cancellationToken)
            ? Results.Ok(new { status = "ready" })
            : Results.Json(new { status = "not_ready" }, statusCode: StatusCodes.Status503ServiceUnavailable);
    }
    catch (Exception ex) when (ex is NpgsqlException or InvalidOperationException or TimeoutException)
    {
        logger.LogError(ex, "Warehouse readiness check failed.");
        return Results.Json(new { status = "not_ready" }, statusCode: StatusCodes.Status503ServiceUnavailable);
    }
})
.WithName("HealthReady")
.WithTags("Health")
.RequireRateLimiting("api")
.Produces(StatusCodes.Status200OK)
.Produces(StatusCodes.Status503ServiceUnavailable);

app.MapGet("/pipeline/freshness", async (
    IPipelineReadRepository repository,
    ApiOptions options,
    TimeProvider timeProvider,
    CancellationToken cancellationToken,
    ILogger<Program> logger) =>
{
    try
    {
        var lastSuccessful = await repository.GetLastSuccessfulRunAtAsync(
            options.FreshnessPipelineName, cancellationToken);
        var freshness = FreshnessCalculator.Compute(
            options.FreshnessPipelineName,
            lastSuccessful,
            timeProvider.GetUtcNow(),
            options.FreshnessMaxAgeHours);
        return Results.Ok(freshness);
    }
    catch (Exception ex) when (ex is NpgsqlException or InvalidOperationException or TimeoutException)
    {
        logger.LogError(ex, "Pipeline freshness query failed.");
        return Results.Json(new { error = "Warehouse query failed." }, statusCode: StatusCodes.Status503ServiceUnavailable);
    }
})
.WithName("GetPipelineFreshness")
.WithTags("Pipeline")
.RequireRateLimiting("api")
.Produces<PipelineFreshness>(StatusCodes.Status200OK)
.Produces(StatusCodes.Status503ServiceUnavailable);

app.MapGet("/marts/truck-cost-monthly", async (
    [AsParameters] TruckCostQuery query,
    IPipelineReadRepository repository,
    CancellationToken cancellationToken,
    ILogger<Program> logger) =>
{
    try
    {
        var result = await repository.GetTruckCostMonthlyAsync(query, cancellationToken);
        return Results.Ok(result);
    }
    catch (ArgumentException ex)
    {
        return Results.BadRequest(new { error = ex.Message });
    }
    catch (Exception ex) when (ex is NpgsqlException or InvalidOperationException or TimeoutException)
    {
        logger.LogError(ex, "Truck cost query failed.");
        return Results.Json(new { error = "Warehouse query failed." }, statusCode: StatusCodes.Status503ServiceUnavailable);
    }
})
.WithName("GetTruckCostMonthly")
.WithTags("Marts")
.RequireRateLimiting("api")
.Produces<PagedResult<TruckCostMonthly>>(StatusCodes.Status200OK)
.Produces(StatusCodes.Status400BadRequest)
.Produces(StatusCodes.Status503ServiceUnavailable);

app.MapGet("/marts/truck-cost-monthly/summary", async (
    [AsParameters] TruckCostSummaryQuery query,
    IPipelineReadRepository repository,
    CancellationToken cancellationToken,
    ILogger<Program> logger) =>
{
    try
    {
        var result = await repository.GetTruckCostMonthlySummaryAsync(query, cancellationToken);
        return Results.Ok(result);
    }
    catch (ArgumentException ex)
    {
        return Results.BadRequest(new { error = ex.Message });
    }
    catch (Exception ex) when (ex is NpgsqlException or InvalidOperationException or TimeoutException)
    {
        logger.LogError(ex, "Truck cost summary query failed.");
        return Results.Json(new { error = "Warehouse query failed." }, statusCode: StatusCodes.Status503ServiceUnavailable);
    }
})
.WithName("GetTruckCostMonthlySummary")
.WithTags("Marts")
.RequireRateLimiting("api")
.Produces<IReadOnlyList<TruckCostMonthlySummary>>(StatusCodes.Status200OK)
.Produces(StatusCodes.Status400BadRequest)
.Produces(StatusCodes.Status503ServiceUnavailable);

app.MapGet("/marts/truck-cost-monthly/export.csv", async (
    [AsParameters] TruckCostQuery query,
    IPipelineReadRepository repository,
    CancellationToken cancellationToken,
    ILogger<Program> logger) =>
{
    try
    {
        var rows = await repository.GetTruckCostMonthlyForExportAsync(query, cancellationToken);
        return Results.Text(TruckCostCsvWriter.Write(rows), "text/csv");
    }
    catch (ArgumentException ex)
    {
        return Results.BadRequest(new { error = ex.Message });
    }
    catch (Exception ex) when (ex is NpgsqlException or InvalidOperationException or TimeoutException)
    {
        logger.LogError(ex, "Truck cost export failed.");
        return Results.Json(new { error = "Warehouse query failed." }, statusCode: StatusCodes.Status503ServiceUnavailable);
    }
})
.WithName("ExportTruckCostMonthlyCsv")
.WithTags("Marts")
.RequireRateLimiting("api")
.Produces(StatusCodes.Status200OK, contentType: "text/csv")
.Produces(StatusCodes.Status400BadRequest)
.Produces(StatusCodes.Status503ServiceUnavailable);

app.MapGet("/pipeline/runs", async (
    [AsParameters] PipelineRunQuery query,
    IPipelineReadRepository repository,
    CancellationToken cancellationToken,
    ILogger<Program> logger) =>
{
    try
    {
        var result = await repository.GetPipelineRunsAsync(query, cancellationToken);
        return Results.Ok(result);
    }
    catch (ArgumentException ex)
    {
        return Results.BadRequest(new { error = ex.Message });
    }
    catch (Exception ex) when (ex is NpgsqlException or InvalidOperationException or TimeoutException)
    {
        logger.LogError(ex, "Pipeline runs query failed.");
        return Results.Json(new { error = "Warehouse query failed." }, statusCode: StatusCodes.Status503ServiceUnavailable);
    }
})
.WithName("GetPipelineRuns")
.WithTags("Pipeline")
.RequireRateLimiting("api")
.Produces<PagedResult<PipelineRun>>(StatusCodes.Status200OK)
.Produces(StatusCodes.Status400BadRequest)
.Produces(StatusCodes.Status503ServiceUnavailable);

app.MapGet("/pipeline/runs/{id:long}", async (
    long id,
    IPipelineReadRepository repository,
    CancellationToken cancellationToken,
    ILogger<Program> logger) =>
{
    try
    {
        var result = await repository.GetPipelineRunByIdAsync(id, cancellationToken);
        return result is null ? Results.NotFound(new { error = "Pipeline run not found." }) : Results.Ok(result);
    }
    catch (Exception ex) when (ex is NpgsqlException or InvalidOperationException or TimeoutException)
    {
        logger.LogError(ex, "Pipeline run query failed.");
        return Results.Json(new { error = "Warehouse query failed." }, statusCode: StatusCodes.Status503ServiceUnavailable);
    }
})
.WithName("GetPipelineRunById")
.WithTags("Pipeline")
.RequireRateLimiting("api")
.Produces<PipelineRun>(StatusCodes.Status200OK)
.Produces(StatusCodes.Status404NotFound)
.Produces(StatusCodes.Status503ServiceUnavailable);

app.Run();

public partial class Program
{
}
