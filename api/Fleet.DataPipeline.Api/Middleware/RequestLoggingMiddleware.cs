// Structured request logs: id, method, route, status and duration; never query or headers.

using System.Diagnostics;

namespace Fleet.DataPipeline.Api.Middleware;

public sealed class RequestLoggingMiddleware(RequestDelegate next, ILogger<RequestLoggingMiddleware> logger)
{
    public async Task InvokeAsync(HttpContext context)
    {
        var stopwatch = Stopwatch.StartNew();
        await next(context);
        stopwatch.Stop();

        var route = context.GetEndpoint()?.DisplayName ?? context.Request.Path.Value ?? string.Empty;
        logger.LogInformation(
            "Request {RequestId} {Method} {Route} {StatusCode} in {ElapsedMilliseconds} ms",
            context.TraceIdentifier,
            context.Request.Method,
            route,
            context.Response.StatusCode,
            stopwatch.ElapsedMilliseconds);
    }
}
