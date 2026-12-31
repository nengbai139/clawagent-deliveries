namespace BlazorB5.Initial.Models;

public sealed record PageResult<T>(IReadOnlyList<T> Items, int Page, int PageSize, int Total);