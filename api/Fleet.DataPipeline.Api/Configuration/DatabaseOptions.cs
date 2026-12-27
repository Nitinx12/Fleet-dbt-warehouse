// Resolve read-only warehouse connection and marts schema from environment variables.

using System.Text.RegularExpressions;
using Npgsql;

namespace Fleet.DataPipeline.Api.Configuration;

public sealed partial class DatabaseOptions
{
    public const string DefaultMartsSchema = "marts";

    [GeneratedRegex("^[A-Za-z_][A-Za-z0-9_]*$", RegexOptions.CultureInvariant)]
    private static partial Regex SchemaNamePattern();

    public string ConnectionString { get; }
    public string MartsSchema { get; }
    public int CommandTimeoutSeconds { get; }

    public DatabaseOptions(IConfiguration configuration)
    {
        var schema = configuration["FLEET_MARTS_SCHEMA"];
        if (string.IsNullOrWhiteSpace(schema))
        {
            schema = DefaultMartsSchema;
        }

        if (!SchemaNamePattern().IsMatch(schema))
        {
            throw new InvalidOperationException("FLEET_MARTS_SCHEMA must be a plain SQL identifier.");
        }

        MartsSchema = schema;

        var supplied = configuration["FLEET_DB_CONNECTION"];
        var builder = string.IsNullOrWhiteSpace(supplied)
            ? BuildFromParts(configuration)
            : new NpgsqlConnectionStringBuilder(supplied);

        CommandTimeoutSeconds = ParseCommandTimeout(configuration);

        builder.ApplicationName = "fleet-data-pipeline-api";
        builder.Options = "-c default_transaction_read_only=on";
        builder.IncludeErrorDetail = false;
        builder.CommandTimeout = CommandTimeoutSeconds;
        ConnectionString = builder.ConnectionString;
    }

    private static int ParseCommandTimeout(IConfiguration configuration)
    {
        var raw = configuration["FLEET_API_DB_COMMAND_TIMEOUT_SECONDS"];
        if (string.IsNullOrWhiteSpace(raw))
        {
            return 15;
        }

        if (!int.TryParse(raw, out var value) || value is < 1 or > 300)
        {
            throw new InvalidOperationException(
                "FLEET_API_DB_COMMAND_TIMEOUT_SECONDS must be an integer between 1 and 300.");
        }

        return value;
    }

    private static NpgsqlConnectionStringBuilder BuildFromParts(IConfiguration configuration)
    {
        var builder = new NpgsqlConnectionStringBuilder
        {
            Host = configuration["PG_HOST"] ?? "localhost",
            Port = ushort.TryParse(configuration["PG_PORT"], out var port) ? port : (ushort)5432,
            Username = configuration["PG_USER"] ?? "postgres",
            Database = configuration["PG_DBNAME"] ?? "fleet_warehouse",
            Timeout = 5,
            CommandTimeout = 15,
        };

        var password = configuration["PG_PASSWORD"];
        if (!string.IsNullOrEmpty(password))
        {
            builder.Password = password;
        }

        return builder;
    }
}
