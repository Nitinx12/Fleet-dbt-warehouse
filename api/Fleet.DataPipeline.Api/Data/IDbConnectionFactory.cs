// Factory for read-only warehouse connections.

using Npgsql;

namespace Fleet.DataPipeline.Api.Data;

public interface IDbConnectionFactory
{
    NpgsqlConnection CreateConnection();
}
