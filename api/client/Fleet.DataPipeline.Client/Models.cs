// Read-only response models and query parameters for the Fleet data pipeline API.

namespace Fleet.DataPipeline.Client;

public sealed record HealthResponse(string Status);

public sealed record PagedResult<T>(
    IReadOnlyList<T> Items,
    int Page,
    int PageSize,
    long TotalCount,
    int TotalPages);

public sealed record TruckCostMonthly(
    string MartKey,
    int MonthKey,
    DateTime? MonthStartDate,
    int? YearNumber,
    int? QuarterNumber,
    int? MonthNumber,
    string MonthName,
    string YearMonth,
    string? TruckId,
    int? UnitNumber,
    string TruckMake,
    int? TruckModelYear,
    string TruckFuelType,
    int? TruckTankCapacityGallons,
    string TruckStatus,
    bool? TruckIsAvailable,
    string TruckAgeBand,
    string TruckHomeTerminal,
    long TripsCount,
    long? DistanceMiles,
    decimal? DurationHours,
    long? MpgMiles,
    decimal? MpgGallons,
    long FuelPurchasesCount,
    decimal? FuelGallons,
    decimal? FuelCost,
    long MaintenanceOrders,
    decimal? LabourHours,
    decimal? LabourCost,
    decimal? PartsCost,
    decimal? MaintenanceCost,
    decimal? DowntimeHours,
    decimal? MaxOdometerReading,
    long IncidentsCount,
    decimal? DamageCost,
    decimal? ClaimAmount,
    decimal TotalOperatingCost,
    decimal? OperatingCostPerMile,
    decimal? FuelCostPerMile,
    decimal? MaintenanceCostPerMile,
    decimal? FleetMpg,
    decimal? AvgFuelPricePerGallon,
    DateTimeOffset? SourceGoldLoadedAt,
    DateTimeOffset? MartLoadedAt);

public sealed record TruckCostQuery(
    int? MonthKey = null,
    string? TruckKey = null,
    string? TruckId = null,
    DateOnly? MonthStartDateFrom = null,
    string? Sort = null,
    int Page = 1,
    int PageSize = 50,
    DateOnly? MonthStartDateTo = null);

public sealed record TruckCostSummaryQuery(
    int? MonthKey = null,
    string? TruckKey = null,
    string? TruckId = null,
    DateOnly? MonthStartDateFrom = null,
    DateOnly? MonthStartDateTo = null);

public sealed record TruckCostMonthlySummary(
    int MonthKey,
    DateTime? MonthStartDate,
    string YearMonth,
    long RowCount,
    long TripsCount,
    long? DistanceMiles,
    long FuelPurchasesCount,
    decimal? FuelGallons,
    decimal? FuelCost,
    long MaintenanceOrders,
    decimal? MaintenanceCost,
    decimal? DamageCost,
    decimal TotalOperatingCost);

public sealed record PipelineFreshness(
    string PipelineName,
    DateTimeOffset? LastSuccessfulRunAt,
    decimal? AgeInHours,
    bool IsStale,
    decimal MaxAgeHours);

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
