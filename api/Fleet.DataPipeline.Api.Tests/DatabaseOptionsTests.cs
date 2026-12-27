// Verify environment-driven, read-only database configuration.

using Fleet.DataPipeline.Api.Configuration;
using Microsoft.Extensions.Configuration;
using Npgsql;
using Xunit;

namespace Fleet.DataPipeline.Api.Tests;

public sealed class DatabaseOptionsTests
{
    private static IConfiguration Config(Dictionary<string, string?> values) =>
        new ConfigurationBuilder().AddInMemoryCollection(values).Build();

    [Fact]
    public void BuildsReadOnlyConnectionFromPgEnvironment()
    {
        var options = new DatabaseOptions(Config(new()
        {
            ["PG_HOST"] = "db.local",
            ["PG_PORT"] = "5433",
            ["PG_USER"] = "reader",
            ["PG_PASSWORD"] = "unused-in-test",
            ["PG_DBNAME"] = "fleet_dev",
            ["FLEET_MARTS_SCHEMA"] = "marts",
        }));

        var builder = new NpgsqlConnectionStringBuilder(options.ConnectionString);
        Assert.Equal("db.local", builder.Host);
        Assert.Equal((ushort)5433, builder.Port);
        Assert.Equal("reader", builder.Username);
        Assert.Equal("fleet_dev", builder.Database);
        Assert.Contains("default_transaction_read_only=on", builder.Options);
        Assert.False(builder.IncludeErrorDetail);
        Assert.Equal("marts", options.MartsSchema);
    }

    [Fact]
    public void EnforcesReadOnlyOnSuppliedConnectionString()
    {
        var options = new DatabaseOptions(Config(new()
        {
            ["FLEET_DB_CONNECTION"] = "Host=db.local;Username=reader;Password=unused-in-test;Database=fleet_dev",
        }));

        var builder = new NpgsqlConnectionStringBuilder(options.ConnectionString);
        Assert.Contains("default_transaction_read_only=on", builder.Options);
        Assert.False(builder.IncludeErrorDetail);
        Assert.Equal(DatabaseOptions.DefaultMartsSchema, options.MartsSchema);
    }

    [Theory]
    [InlineData("marts; DROP TABLE audit.error_log")]
    [InlineData("ci__marts\" --")]
    [InlineData("1bad_schema")]
    public void RejectsUnsafeMartsSchema(string schema)
    {
        Assert.Throws<InvalidOperationException>(() =>
            new DatabaseOptions(Config(new() { ["FLEET_MARTS_SCHEMA"] = schema })));
    }

    [Fact]
    public void EmptyMartsSchemaFallsBackToWarehouseDefault()
    {
        var options = new DatabaseOptions(Config(new() { ["FLEET_MARTS_SCHEMA"] = "  " }));
        Assert.Equal("marts", options.MartsSchema);
    }

    [Theory]
    [InlineData("0")]
    [InlineData("301")]
    [InlineData("abc")]
    public void RejectsInvalidCommandTimeout(string value)
    {
        Assert.Throws<InvalidOperationException>(() =>
            new DatabaseOptions(Config(new() { ["FLEET_API_DB_COMMAND_TIMEOUT_SECONDS"] = value })));
    }

    [Fact]
    public void AppliesConfiguredCommandTimeout()
    {
        var options = new DatabaseOptions(Config(new()
        {
            ["FLEET_API_DB_COMMAND_TIMEOUT_SECONDS"] = "42",
            ["FLEET_DB_CONNECTION"] = "Host=db.local;Username=reader;Database=fleet_dev",
        }));

        Assert.Equal(42, options.CommandTimeoutSeconds);
        var builder = new NpgsqlConnectionStringBuilder(options.ConnectionString);
        Assert.Equal(42, builder.CommandTimeout);
    }

    [Fact]
    public void UsesWarehouseDefaultsWhenPgEnvironmentIsAbsent()
    {
        var options = new DatabaseOptions(Config(new Dictionary<string, string?>()));
        var builder = new NpgsqlConnectionStringBuilder(options.ConnectionString);

        Assert.Equal("localhost", builder.Host);
        Assert.Equal((ushort)5432, builder.Port);
        Assert.Equal("postgres", builder.Username);
        Assert.Equal("fleet_warehouse", builder.Database);
        Assert.Equal("marts", options.MartsSchema);
    }
}
