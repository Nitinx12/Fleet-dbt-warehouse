// Create Npgsql connections from validated environment options.

using Fleet.DataPipeline.Api.Configuration;
using Npgsql;

namespace Fleet.DataPipeline.Api.Data;

public sealed class NpgsqlConnectionFactory(DatabaseOptions options) : IDbConnectionFactory
{
    public NpgsqlConnection CreateConnection() => new(options.ConnectionString);
}
