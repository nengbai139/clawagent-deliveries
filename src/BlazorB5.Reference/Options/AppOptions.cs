namespace BlazorB5.Reference.Options;

public sealed class AuthOptions
{
    public string ApiKey { get; set; } = string.Empty;
}

public sealed class ApiOptions
{
    public string BaseAddress { get; set; } = string.Empty;
    public int DefaultPageSize { get; set; }
    public int MaxPageSize { get; set; }
}

public sealed class RateLimitOptions
{
    public int PermitLimit { get; set; }
    public int WindowSeconds { get; set; }
}

public sealed class SeedOptions
{
    public int Members { get; set; }
    public int Traces { get; set; }
}