// Audit batch summary row without operator or free-text error fields.

namespace Fleet.DataPipeline.Api.Models;

public sealed record PipelineRun(
    long BatchId,
    string PipelineName,
    string AirflowDagId,
    string AirflowRunId,
    DateTimeOffset? LogicalDate,
    string Status,
    int AttemptNumber,
    DateTimeOffset? StartedAt,
    DateTimeOffset? FinishedAt,
    decimal? DurationSeconds,
    long TasksTotal,
    long TasksFailed,
    long DbtNodesTotal,
    long DbtNodesFailed,
    long DqChecksTotal,
    long DqChecksFailed,
    decimal DqFailingRows,
    long ReconMismatches,
    long ErrorsOpen);

public sealed record PipelineRunQuery(
    string? PipelineName = null,
    string? Status = null,
    string? Sort = null,
    int Page = 1,
    int PageSize = 50);
