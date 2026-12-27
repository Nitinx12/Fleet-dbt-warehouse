// Require the configured X-Api-Key header on every route except /health.

using System.Security.Cryptography;
using System.Text;
using Fleet.DataPipeline.Api.Configuration;

namespace Fleet.DataPipeline.Api.Middleware;

public sealed class ApiKeyMiddleware(RequestDelegate next, ApiOptions options)
{
    public async Task InvokeAsync(HttpContext context)
    {
        if (options.ApiKey is null || IsOpenPath(context.Request.Path))
        {
            await next(context);
            return;
        }

        context.Request.Headers.TryGetValue("X-Api-Key", out var provided);
        if (!Matches(provided.ToString(), options.ApiKey))
        {
            context.Response.StatusCode = StatusCodes.Status401Unauthorized;
            context.Response.Headers.WWWAuthenticate = "ApiKey";
            await context.Response.WriteAsJsonAsync(new { error = "Unauthorized." });
            return;
        }

        await next(context);
    }

    private static bool IsOpenPath(PathString path) =>
        path.Equals("/health", StringComparison.OrdinalIgnoreCase);

    internal static bool Matches(string? provided, string configured)
    {
        if (string.IsNullOrEmpty(provided))
        {
            return false;
        }

        var providedHash = SHA256.HashData(Encoding.UTF8.GetBytes(provided));
        var configuredHash = SHA256.HashData(Encoding.UTF8.GetBytes(configured));
        return CryptographicOperations.FixedTimeEquals(providedHash, configuredHash);
    }
}
