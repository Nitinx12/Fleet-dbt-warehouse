// CSV rendering for truck-cost export with quoting and formula-injection guards.

using System.Globalization;
using System.Text;
using Fleet.DataPipeline.Api.Models;

namespace Fleet.DataPipeline.Api.Data;

internal static class TruckCostCsvWriter
{
    internal const int MaxExportRows = 10_000;

    internal static readonly string[] Headers =
    [
        "mart_key", "month_key", "month_start_date", "year_number", "quarter_number", "month_number",
        "month_name", "year_month", "truck_id", "unit_number", "truck_make", "truck_model_year",
        "truck_fuel_type", "truck_tank_capacity_gallons", "truck_status", "truck_is_available",
        "truck_age_band", "truck_home_terminal", "trips_count", "distance_miles", "duration_hours",
        "mpg_miles", "mpg_gallons", "fuel_purchases_count", "fuel_gallons", "fuel_cost",
        "maintenance_orders", "labour_hours", "labour_cost", "parts_cost", "maintenance_cost",
        "downtime_hours", "max_odometer_reading", "incidents_count", "damage_cost", "claim_amount",
        "total_operating_cost", "operating_cost_per_mile", "fuel_cost_per_mile",
        "maintenance_cost_per_mile", "fleet_mpg", "avg_fuel_price_per_gallon",
        "source_gold_loaded_at", "mart_loaded_at",
    ];

    internal static string Write(IEnumerable<TruckCostMonthly> rows)
    {
        var builder = new StringBuilder();
        builder.AppendLine(string.Join(',', Headers));
        foreach (var row in rows)
        {
            builder.AppendLine(string.Join(',', Fields(row)));
        }

        return builder.ToString();
    }

    internal static string Escape(string value) => EscapeField(value);

    internal static string EscapeField(string value)
    {
        var field = value;
        if (RequiresFormulaGuard(field))
        {
            field = "'" + field;
        }

        return field.IndexOfAny([',', '"', '\n', '\r']) < 0
            ? field
            : "\"" + field.Replace("\"", "\"\"", StringComparison.Ordinal) + "\"";
    }

    private static bool RequiresFormulaGuard(string value)
    {
        var trimmed = value.TrimStart(' ', '\t');
        return trimmed.Length > 0 && trimmed[0] is '=' or '+' or '-' or '@' or '\t' or '\r' ||
               value.Length > 0 && value[0] is '\t' or '\r';
    }

    private static IEnumerable<string> Fields(TruckCostMonthly row) =>
    [
        Text(row.MartKey), Num(row.MonthKey), Date(row.MonthStartDate), Num(row.YearNumber),
        Num(row.QuarterNumber), Num(row.MonthNumber), Text(row.MonthName), Text(row.YearMonth),
        Text(row.TruckId), Num(row.UnitNumber), Text(row.TruckMake), Num(row.TruckModelYear),
        Text(row.TruckFuelType), Num(row.TruckTankCapacityGallons), Text(row.TruckStatus),
        Bool(row.TruckIsAvailable), Text(row.TruckAgeBand), Text(row.TruckHomeTerminal),
        Num(row.TripsCount), Num(row.DistanceMiles), Num(row.DurationHours), Num(row.MpgMiles),
        Num(row.MpgGallons), Num(row.FuelPurchasesCount), Num(row.FuelGallons), Num(row.FuelCost),
        Num(row.MaintenanceOrders), Num(row.LabourHours), Num(row.LabourCost), Num(row.PartsCost),
        Num(row.MaintenanceCost), Num(row.DowntimeHours), Num(row.MaxOdometerReading),
        Num(row.IncidentsCount), Num(row.DamageCost), Num(row.ClaimAmount),
        Num(row.TotalOperatingCost), Num(row.OperatingCostPerMile), Num(row.FuelCostPerMile),
        Num(row.MaintenanceCostPerMile), Num(row.FleetMpg), Num(row.AvgFuelPricePerGallon),
        Stamp(row.SourceGoldLoadedAt), Stamp(row.MartLoadedAt),
    ];

    private static string Text(string? value) =>
        EscapeField(value ?? string.Empty);

    private static string Date(DateTime? value) =>
        value?.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture) ?? string.Empty;

    private static string Stamp(DateTimeOffset? value) =>
        value?.ToString("o", CultureInfo.InvariantCulture) ?? string.Empty;

    private static string Bool(bool? value) => value?.ToString().ToLowerInvariant() ?? string.Empty;

    private static string Num(int value) => value.ToString(CultureInfo.InvariantCulture);

    private static string Num(int? value) =>
        value?.ToString(CultureInfo.InvariantCulture) ?? string.Empty;

    private static string Num(long value) => value.ToString(CultureInfo.InvariantCulture);

    private static string Num(long? value) =>
        value?.ToString(CultureInfo.InvariantCulture) ?? string.Empty;

    private static string Num(decimal value) => value.ToString(CultureInfo.InvariantCulture);

    private static string Num(decimal? value) =>
        value?.ToString(CultureInfo.InvariantCulture) ?? string.Empty;
}
