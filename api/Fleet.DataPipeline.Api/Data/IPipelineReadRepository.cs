// Read-only data access contract used by the API endpoints.

using Fleet.DataPipeline.Api.Models;

namespace Fleet.DataPipeline.Api.Data;

public interface IPipelineReadRepository
{
    Task<bool> CheckHealthAsync(CancellationToken cancellationToken);

    Task<bool> CheckReadinessAsync(CancellationToken cancellationToken);

    Task<DateTimeOffset?> GetLastSuccessfulRunAtAsync(
        string pipelineName,
        CancellationToken cancellationToken);

    Task<PagedResult<TruckCostMonthly>> GetTruckCostMonthlyAsync(
        TruckCostQuery query,
        CancellationToken cancellationToken);

    Task<PagedResult<PipelineRun>> GetPipelineRunsAsync(
        PipelineRunQuery query,
        CancellationToken cancellationToken);

    Task<PipelineRun?> GetPipelineRunByIdAsync(long batchId, CancellationToken cancellationToken);

    Task<IReadOnlyList<TruckCostMonthlySummary>> GetTruckCostMonthlySummaryAsync(
        TruckCostSummaryQuery query,
        CancellationToken cancellationToken);

    Task<IReadOnlyList<TruckCostMonthly>> GetTruckCostMonthlyForExportAsync(
        TruckCostQuery query,
        CancellationToken cancellationToken);
}
