// Read-only ASP.NET Core API over fleet marts and audit batch summaries.

using Fleet.DataPipeline.Api.Configuration;
using Fleet.DataPipeline.Api.Data;
using Fleet.DataPipeline.Api.Middleware;
using Fleet.DataPipeline.Api.Models;
using Microsoft.AspNetCore.Mvc;
using Microsoft.OpenApi;
using Npgsql;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddSingleton<DatabaseOptions>();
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
app.UseSwagger();
app.UseSwaggerUI();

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
.Produces<PagedResult<TruckCostMonthly>>(StatusCodes.Status200OK)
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
.Produces<PagedResult<PipelineRun>>(StatusCodes.Status200OK)
.Produces(StatusCodes.Status400BadRequest)
.Produces(StatusCodes.Status503ServiceUnavailable);

app.Run();

public partial class Program
{
}
