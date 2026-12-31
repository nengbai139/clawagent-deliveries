namespace BlazorB5.Initial.Models;

public sealed class CreateTraceRequest
{
    public int MemberId { get; set; }
    public string? Action { get; set; }
    public string? Detail { get; set; }
    public DateTime? OccurredAt { get; set; }
}