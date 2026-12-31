using BlazorB5.Initial.Components;
using BlazorB5.Initial.Data;
using Microsoft.EntityFrameworkCore;

var builder = WebApplication.CreateBuilder(args);

var connectionString = builder.Configuration.GetConnectionString("Default")
    ?? throw new InvalidOperationException("ConnectionStrings:Default is not configured.");

builder.Services.AddDbContext<AppDbContext>(options => options.UseSqlite(connectionString));
builder.Services.AddControllers();
builder.Services.AddRazorComponents().AddInteractiveServerComponents();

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
    var seedMembers = app.Configuration.GetValue<int>("Seed:Members");
    var seedTraces = app.Configuration.GetValue<int>("Seed:Traces");
    SeedData.EnsureSeeded(db, seedMembers, seedTraces);
}

app.UseRouting();
app.UseStaticFiles();
app.UseAntiforgery();
app.MapControllers();
app.MapRazorComponents<App>().AddInteractiveServerRenderMode();

app.Run();

public partial class Program
{
}