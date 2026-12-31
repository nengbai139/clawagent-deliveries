namespace BlazorB5.Reference.Models;

public sealed record PageResult<T>(IReadOnlyList<T> Items, int Page, int PageSize, int Total);