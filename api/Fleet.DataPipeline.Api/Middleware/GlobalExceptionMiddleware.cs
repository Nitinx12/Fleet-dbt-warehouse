// Map unhandled endpoint errors to safe generic JSON without leaking details.

using Npgsql;

namespace Fleet.DataPipeline.Api.Middleware;

public sealed class GlobalExceptionMiddleware(RequestDelegate next, ILogger<GlobalExceptionMiddleware> logger)
{
    public async Task InvokeAsync(HttpContext context)
    {
        try
        {
            await next(context);
        }
        catch (Exception ex) when (!context.Response.HasStarted)
        {
            var (status, message) = ex switch
            {
                ArgumentException => (StatusCodes.Status400BadRequest, ex.Message),
                NpgsqlException or InvalidOperationException or TimeoutException =>
                    (StatusCodes.Status503ServiceUnavailable, "Warehouse query failed."),
                _ => (StatusCodes.Status500InternalServerError, "Internal error."),
            };
            logger.LogError(ex, "Unhandled request error.");
            context.Response.StatusCode = status;
            context.Response.ContentType = "application/json";
            await context.Response.WriteAsJsonAsync(new { error = message });
        }
    }
}
