using System.Threading.RateLimiting;
using BlazorB5.Reference.Components;
using BlazorB5.Reference.Data;
using BlazorB5.Reference.Models;
using BlazorB5.Reference.Options;
using BlazorB5.Reference.Security;
using Microsoft.AspNetCore.RateLimiting;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;

var builder = WebApplication.CreateBuilder(args);

builder.Services.Configure<AuthOptions>(builder.Configuration.GetSection("Auth"));
builder.Services.Configure<ApiOptions>(builder.Configuration.GetSection("Api"));
builder.Services.Configure<RateLimitOptions>(builder.Configuration.GetSection("RateLimit"));
builder.Services.Configure<SeedOptions>(builder.Configuration.GetSection("Seed"));

var connectionString = builder.Configuration.GetConnectionString("Default")
    ?? throw new InvalidOperationException("ConnectionStrings:Default is not configured.");

builder.Services.AddDbContext<AppDbContext>(options => options.UseSqlite(connectionString));
builder.Services.AddControllers();
builder.Services.AddRazorComponents().AddInteractiveServerComponents();

var rateLimit = builder.Configuration.GetSection("RateLimit").Get<RateLimitOptions>()
    ?? throw new InvalidOperationException("RateLimit configuration section is missing.");

builder.Services.AddRateLimiter(options =>
{
    options.RejectionStatusCode = StatusCodes.Status429TooManyRequests;
    options.GlobalLimiter = PartitionedRateLimiter.Create<HttpContext, string>(httpContext =>
    {
        if (!httpContext.Request.Path.StartsWithSegments("/api"))
        {
            return RateLimitPartition.GetNoLimiter("non-api");
        }

        var partitionKey = httpContext.Connection.RemoteIpAddress?.ToString() ?? "unknown";
        return RateLimitPartition.GetFixedWindowLimiter(partitionKey, _ => new FixedWindowRateLimiterOptions
        {
            PermitLimit = rateLimit.PermitLimit,
            Window = TimeSpan.FromSeconds(rateLimit.WindowSeconds),
            QueueLimit = 0,
            AutoReplenishment = true,
        });
    });
    options.OnRejected = async (context, cancellationToken) =>
    {
        context.HttpContext.Response.StatusCode = StatusCodes.Status429TooManyRequests;
        context.HttpContext.Response.Headers.RetryAfter = rateLimit.WindowSeconds.ToString();
        await context.HttpContext.Response.WriteAsJsonAsync(new { error = "rate_limited" }, cancellationToken);
    };
});

builder.Services.AddHttpClient("api", (serviceProvider, client) =>
{
    var configuration = serviceProvider.GetRequiredService<IConfiguration>();
    var baseAddress = configuration["Api:BaseAddress"]
        ?? throw new InvalidOperationException("Api:BaseAddress is not configured.");
    client.BaseAddress = new Uri(baseAddress);
    client.DefaultRequestHeaders.Remove(ApiKeyMiddleware.HeaderName);
    client.DefaultRequestHeaders.Add(ApiKeyMiddleware.HeaderName, configuration["Auth:ApiKey"] ?? string.Empty);
});

var app = builder.Build();

// appsettings.json carries the default listen URL (Urls); an explicit
// ASPNETCORE_URLS environment variable always wins (used by the verifier harness).
var urlsOverride = Environment.GetEnvironmentVariable("ASPNETCORE_URLS");
if (!string.IsNullOrWhiteSpace(urlsOverride))
{
    app.Urls.Clear();
    foreach (var url in urlsOverride.Split(';', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
    {
        app.Urls.Add(url);
    }
}

using (var scope = app.Services.CreateScope())
{
    var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
    var seedOptions = scope.ServiceProvider.GetRequiredService<IOptions<SeedOptions>>().Value;
    SeedData.EnsureSeeded(db, seedOptions.Members, seedOptions.Traces);
}

app.UseRouting();
app.UseRateLimiter();
app.UseMiddleware<ApiKeyMiddleware>();
app.UseStaticFiles();
app.UseAntiforgery();
app.MapControllers();
app.MapRazorComponents<App>().AddInteractiveServerRenderMode();

app.Run();

public partial class Program
{
}