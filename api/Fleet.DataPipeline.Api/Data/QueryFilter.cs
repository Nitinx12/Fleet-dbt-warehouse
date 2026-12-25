// Parameterised WHERE clause and its bound Npgsql parameters.

using Npgsql;
using NpgsqlTypes;

namespace Fleet.DataPipeline.Api.Data;

internal sealed record QueryFilter(string WhereSql, IReadOnlyList<NpgsqlParameter> Parameters)
{
    public static QueryFilter Empty { get; } = new(string.Empty, Array.Empty<NpgsqlParameter>());

    public static NpgsqlParameter Param(string name, NpgsqlDbType type, object value) =>
        new(name, type) { Value = value };
}
