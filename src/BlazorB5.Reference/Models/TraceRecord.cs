namespace BlazorB5.Reference.Models;

public sealed class TraceRecord
{
    public int Id { get; set; }
    public int MemberId { get; set; }
    public string Action { get; set; } = string.Empty;
    public string Detail { get; set; } = string.Empty;
    public DateTime OccurredAt { get; set; }
    public string IdempotencyKey { get; set; } = string.Empty;
}