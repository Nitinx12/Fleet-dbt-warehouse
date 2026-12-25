// Pagination envelope shared by all collection endpoints.

namespace Fleet.DataPipeline.Api.Models;

public sealed record PagedResult<T>(
    IReadOnlyList<T> Items,
    int Page,
    int PageSize,
    long TotalCount,
    int TotalPages)
{
    public static int ComputeTotalPages(long totalCount, int pageSize) =>
        (int)((totalCount + pageSize - 1) / pageSize);
}
