using System.Net;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;
using BlazorB5.Reference.Data;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Xunit;

namespace BlazorB5.UnitTests;

public sealed class ReferenceApiTests
{
    private static async Task<JsonElement> ReadJsonAsync(HttpResponseMessage response)
    {
        var text = await response.Content.ReadAsStringAsync();
        using var document = JsonDocument.Parse(text);
        return document.RootElement.Clone();
    }

    [Fact]
    public async Task Members_WithValidKey_ReturnsFirstPageAndTotal()
    {
        using var factory = new ReferenceFactory();
        using var client = factory.CreateApiClient();

        using var response = await client.GetAsync("/api/members?page=1&pageSize=20");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        var root = await ReadJsonAsync(response);
        Assert.Equal(200, root.GetProperty("total").GetInt32());
        Assert.Equal(20, root.GetProperty("items").GetArrayLength());
        Assert.Equal(1, root.GetProperty("page").GetInt32());
        Assert.Equal(20, root.GetProperty("pageSize").GetInt32());

        using var page2Response = await client.GetAsync("/api/members?page=2&pageSize=20");
        var page2 = await ReadJsonAsync(page2Response);
        var page1Ids = root.GetProperty("items").EnumerateArray().Select(x => x.GetProperty("id").GetInt32()).ToHashSet();
        var page2Ids = page2.GetProperty("items").EnumerateArray().Select(x => x.GetProperty("id").GetInt32()).ToList();
        Assert.Equal(20, page2Ids.Count);
        Assert.DoesNotContain(page2Ids, page1Ids.Contains);
    }

    [Fact]
    public async Task Members_WithoutOrWrongKey_Returns401()
    {
        using var factory = new ReferenceFactory();
        using var noKeyClient = factory.CreateApiClient(apiKey: null);
        using var wrongKeyClient = factory.CreateApiClient(apiKey: "wrong-key");

        using var missing = await noKeyClient.GetAsync("/api/members");
        using var wrong = await wrongKeyClient.GetAsync("/api/members");
        using var missingTraces = await noKeyClient.GetAsync("/api/traces/1");

        Assert.Equal(HttpStatusCode.Unauthorized, missing.StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, wrong.StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, missingTraces.StatusCode);
    }

    [Fact]
    public async Task Traces_PageSizeBoundary_RejectsOrClamps51()
    {
        using var factory = new ReferenceFactory();
        using var client = factory.CreateApiClient();

        using var ok = await client.GetAsync("/api/traces/1?page=1&pageSize=50");
        Assert.Equal(HttpStatusCode.OK, ok.StatusCode);
        var okRoot = await ReadJsonAsync(ok);
        Assert.Equal(60, okRoot.GetProperty("total").GetInt32());
        Assert.Equal(50, okRoot.GetProperty("items").GetArrayLength());

        using var second = await client.GetAsync("/api/traces/1?page=2&pageSize=50");
        var secondRoot = await ReadJsonAsync(second);
        Assert.Equal(10, secondRoot.GetProperty("items").GetArrayLength());

        using var pageSize51 = await client.GetAsync("/api/traces/1?page=1&pageSize=51");
        Assert.Equal(HttpStatusCode.BadRequest, pageSize51.StatusCode);

        using var membersSize51 = await client.GetAsync("/api/members?page=1&pageSize=51");
        Assert.Equal(HttpStatusCode.BadRequest, membersSize51.StatusCode);

        using var pageZero = await client.GetAsync("/api/members?page=0&pageSize=20");
        Assert.Equal(HttpStatusCode.BadRequest, pageZero.StatusCode);

        using var sizeZero = await client.GetAsync("/api/traces/1?page=1&pageSize=0");
        Assert.Equal(HttpStatusCode.BadRequest, sizeZero.StatusCode);
    }

    [Fact]
    public async Task Traces_UnknownMember_Returns404()
    {
        using var factory = new ReferenceFactory();
        using var client = factory.CreateApiClient();

        using var response = await client.GetAsync("/api/traces/999999?page=1&pageSize=10");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task PostTrace_SameIdempotencyKey_ReplaysWithoutDuplicate()
    {
        using var factory = new ReferenceFactory();
        using var client = factory.CreateApiClient();

        using var beforeResponse = await client.GetAsync("/api/traces/1?page=1&pageSize=1");
        var beforeTotal = (await ReadJsonAsync(beforeResponse)).GetProperty("total").GetInt32();

        var key = $"unit-{Guid.NewGuid():N}";
        var payload = JsonSerializer.Serialize(new { memberId = 1, action = "unit_probe", detail = "first" });

        using var firstRequest = new HttpRequestMessage(HttpMethod.Post, "/api/traces")
        {
            Content = new StringContent(payload, Encoding.UTF8, "application/json"),
        };
        firstRequest.Headers.Add("Idempotency-Key", key);
        using var first = await client.SendAsync(firstRequest);
        Assert.Equal(HttpStatusCode.Created, first.StatusCode);
        var firstId = (await ReadJsonAsync(first)).GetProperty("id").GetInt32();

        using var secondRequest = new HttpRequestMessage(HttpMethod.Post, "/api/traces")
        {
            Content = new StringContent(payload, Encoding.UTF8, "application/json"),
        };
        secondRequest.Headers.Add("Idempotency-Key", key);
        using var second = await client.SendAsync(secondRequest);
        Assert.Equal(HttpStatusCode.OK, second.StatusCode);
        var secondId = (await ReadJsonAsync(second)).GetProperty("id").GetInt32();
        Assert.Equal(firstId, secondId);

        using var afterResponse = await client.GetAsync("/api/traces/1?page=1&pageSize=1");
        var afterTotal = (await ReadJsonAsync(afterResponse)).GetProperty("total").GetInt32();
        Assert.Equal(beforeTotal + 1, afterTotal);
    }

    [Fact]
    public async Task PostTrace_WithoutIdempotencyKey_Returns400()
    {
        using var factory = new ReferenceFactory();
        using var client = factory.CreateApiClient();

        using var response = await client.PostAsJsonAsync("/api/traces", new { memberId = 1, action = "unit_probe", detail = "x" });

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }

    [Fact]
    public async Task Seed_IsDeterministic_AndBackfillsMissingRows()
    {
        using var factory = new ReferenceFactory();

        using (var scope = factory.Services.CreateScope())
        {
            var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
            Assert.Equal(200, await db.Members.CountAsync());
            Assert.Equal(500, await db.Traces.CountAsync());
            Assert.Equal(60, await db.Traces.CountAsync(t => t.MemberId == 1));

            db.Traces.RemoveRange(db.Traces.Where(t => t.Id == 500));
            db.Members.RemoveRange(db.Members.Where(m => m.Id == 200));
            await db.SaveChangesAsync();

            SeedData.EnsureSeeded(db, 200, 500);
            SeedData.EnsureSeeded(db, 200, 500);

            Assert.Equal(200, await db.Members.CountAsync());
            Assert.Equal(500, await db.Traces.CountAsync());
            Assert.True(await db.Members.AnyAsync(m => m.Id == 200));
            Assert.True(await db.Traces.AnyAsync(t => t.Id == 500));
        }
    }

    [Fact]
    public async Task RateLimiter_Returns429OnBurst()
    {
        using var factory = new ReferenceFactory();
        using var client = factory.CreateApiClient();

        var tasks = Enumerable.Range(0, 200)
            .Select(_ => client.GetAsync("/api/members?page=1&pageSize=1"))
            .ToArray();
        var responses = await Task.WhenAll(tasks);
        try
        {
            Assert.Contains(responses, r => r.StatusCode == HttpStatusCode.TooManyRequests);
        }
        finally
        {
            foreach (var response in responses)
            {
                response.Dispose();
            }
        }
    }
}