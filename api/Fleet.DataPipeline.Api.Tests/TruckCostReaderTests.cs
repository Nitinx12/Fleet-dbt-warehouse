// Verify that a real mart projection can contain unknown month and truck attributes.

using System.Data;
using Fleet.DataPipeline.Api.Data;
using Xunit;

namespace Fleet.DataPipeline.Api.Tests;

public sealed class TruckCostReaderTests
{
    [Fact]
    public void UnknownMonthAndTruckPreserveNullsAndCosts()
    {
        using var table = new DataTable();
        AddColumns<string>(table, "mart_key", "month_name", "year_month", "truck_id",
            "truck_make", "truck_fuel_type", "truck_status", "truck_age_band", "truck_home_terminal");
        AddColumns<int>(table, "month_key", "year_number", "quarter_number", "month_number",
            "unit_number", "truck_model_year", "truck_tank_capacity_gallons");
        AddColumns<long>(table, "trips_count", "distance_miles", "mpg_miles", "fuel_purchases_count",
            "maintenance_orders", "incidents_count");
        AddColumns<decimal>(table, "duration_hours", "mpg_gallons", "fuel_gallons", "fuel_cost",
            "labour_hours", "labour_cost", "parts_cost", "maintenance_cost", "downtime_hours",
            "max_odometer_reading", "damage_cost", "claim_amount", "total_operating_cost",
            "operating_cost_per_mile", "fuel_cost_per_mile", "maintenance_cost_per_mile",
            "fleet_mpg", "avg_fuel_price_per_gallon");
        AddColumns<DateTime>(table, "month_start_date");
        AddColumns<DateTimeOffset>(table, "source_gold_loaded_at", "mart_loaded_at");
        AddColumns<bool>(table, "truck_is_available");

        var row = table.NewRow();
        row["mart_key"] = "unknown-month-and-truck";
        row["month_key"] = -1;
        foreach (var name in new[] { "month_name", "year_month", "truck_make", "truck_fuel_type",
                     "truck_status", "truck_age_band", "truck_home_terminal" })
        {
            row[name] = "Unknown";
        }
        row["trips_count"] = 0L;
        row["fuel_purchases_count"] = 1L;
        row["maintenance_orders"] = 0L;
        row["incidents_count"] = 0L;
        row["fuel_cost"] = 12.34m;
        row["total_operating_cost"] = 12.34m;
        table.Rows.Add(row);

        using var reader = table.CreateDataReader();
        Assert.True(reader.Read());
        var result = NpgsqlReadOnlyRepository.ReadTruckCost(reader);

        Assert.Equal(-1, result.MonthKey);
        Assert.Null(result.MonthStartDate);
        Assert.Null(result.YearNumber);
        Assert.Null(result.QuarterNumber);
        Assert.Null(result.MonthNumber);
        Assert.Null(result.TruckId);
        Assert.Null(result.UnitNumber);
        Assert.Equal(12.34m, result.TotalOperatingCost);
    }

    private static void AddColumns<T>(DataTable table, params string[] names)
    {
        foreach (var name in names)
        {
            table.Columns.Add(name, typeof(T));
        }
    }
}
