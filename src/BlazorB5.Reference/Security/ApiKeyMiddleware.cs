using System.Security.Cryptography;
using System.Text;
using BlazorB5.Reference.Options;
using Microsoft.Extensions.Options;

namespace BlazorB5.Reference.Security;

public sealed class ApiKeyMiddleware
{
    public const string HeaderName = "X-Api-Key";

    private readonly RequestDelegate _next;
    private readonly IOptionsMonitor<AuthOptions> _authOptions;

    public ApiKeyMiddleware(RequestDelegate next, IOptionsMonitor<AuthOptions> authOptions)
    {
        _next = next;
        _authOptions = authOptions;
    }

    public async Task InvokeAsync(HttpContext context)
    {
        if (!context.Request.Path.StartsWithSegments("/api"))
        {
            await _next(context);
            return;
        }

        var expected = _authOptions.CurrentValue.ApiKey;
        var provided = context.Request.Headers[HeaderName].ToString();
        if (string.IsNullOrEmpty(expected) || !KeysMatch(expected, provided))
        {
            context.Response.StatusCode = StatusCodes.Status401Unauthorized;
            await context.Response.WriteAsJsonAsync(new { error = "unauthorized" });
            return;
        }

        await _next(context);
    }

    private static bool KeysMatch(string expected, string provided)
    {
        var expectedBytes = Encoding.UTF8.GetBytes(expected);
        var providedBytes = Encoding.UTF8.GetBytes(provided);
        return CryptographicOperations.FixedTimeEquals(expectedBytes, providedBytes);
    }
}