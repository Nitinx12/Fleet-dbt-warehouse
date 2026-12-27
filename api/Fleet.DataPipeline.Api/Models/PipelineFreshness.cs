// Freshness of the last successful run for a configured pipeline.

namespace Fleet.DataPipeline.Api.Models;

public sealed record PipelineFreshness(
    string PipelineName,
    DateTimeOffset? LastSuccessfulRunAt,
    decimal? AgeInHours,
    bool IsStale,
    decimal MaxAgeHours);

public static class FreshnessCalculator
{
    public static PipelineFreshness Compute(
        string pipelineName,
        DateTimeOffset? lastSuccessfulRunAt,
        DateTimeOffset nowUtc,
        decimal maxAgeHours)
    {
        if (lastSuccessfulRunAt is null)
        {
            return new PipelineFreshness(pipelineName, null, null, true, maxAgeHours);
        }

        var ageHours = (decimal)(nowUtc - lastSuccessfulRunAt.Value).Ticks / TimeSpan.TicksPerHour;
        if (ageHours < 0)
        {
            ageHours = 0;
        }

        ageHours = Math.Round(ageHours, 4);
        return new PipelineFreshness(
            pipelineName, lastSuccessfulRunAt, ageHours, ageHours > maxAgeHours, maxAgeHours);
    }
}
