using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.Configuration;

namespace BlazorB5.UnitTests;

public sealed class ReferenceFactory : WebApplicationFactory<Program>
{
    private readonly string _dbPath;
    private readonly Dictionary<string, string?> _overrides;

    public ReferenceFactory(Dictionary<string, string?>? overrides = null, string? dbPath = null)
    {
        _dbPath = dbPath ?? Path.Combine(Path.GetTempPath(), $"blazorb5-unit-{Guid.NewGuid():N}.db");
        _overrides = overrides ?? new Dictionary<string, string?>();
    }

    public HttpClient CreateApiClient(string? apiKey = "unit-key")
    {
        var client = CreateClient();
        if (apiKey is not null)
        {
            client.DefaultRequestHeaders.Add("X-Api-Key", apiKey);
        }

        return client;
    }

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseEnvironment("Testing");
        var settings = new Dictionary<string, string?>
        {
            ["ConnectionStrings:Default"] = $"Data Source={_dbPath}",
            ["Auth:ApiKey"] = "unit-key",
            ["Api:BaseAddress"] = "http://localhost:5080",
            ["Api:DefaultPageSize"] = "20",
            ["Api:MaxPageSize"] = "50",
            ["RateLimit:PermitLimit"] = "40",
            ["RateLimit:WindowSeconds"] = "1",
            ["Seed:Members"] = "200",
            ["Seed:Traces"] = "500",
        };
        foreach (var pair in _overrides)
        {
            settings[pair.Key] = pair.Value;
        }

        foreach (var pair in settings)
        {
            builder.UseSetting(pair.Key, pair.Value);
        }
    }

    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        if (disposing)
        {
            TryDelete(_dbPath);
            TryDelete(_dbPath + "-wal");
            TryDelete(_dbPath + "-shm");
        }
    }

    private static void TryDelete(string path)
    {
        try
        {
            if (File.Exists(path))
            {
                File.Delete(path);
            }
        }
        catch (IOException)
        {
        }
    }
}