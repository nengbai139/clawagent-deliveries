using System.Diagnostics;
using System.Globalization;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

var baseUrl = (Environment.GetEnvironmentVariable("BLAZORB5_BASE_URL") ?? "http://localhost:5080").TrimEnd('/');
var apiKey = Environment.GetEnvironmentVariable("BLAZORB5_API_KEY") ?? "b5-dev-key";
var expectedMembers = int.TryParse(Environment.GetEnvironmentVariable("BLAZORB5_EXPECT_MEMBERS"), out var em) ? em : 200;
const int P95ThresholdMs = 1500;
const int BurstRequests = 200;

var results = new List<CheckResult>();
var jsonOptions = new JsonSerializerOptions { PropertyNameCaseInsensitive = true };

using var http = new HttpClient
{
    BaseAddress = new Uri(baseUrl + "/"),
    Timeout = TimeSpan.FromSeconds(20),
};

void Record(string name, bool ok, string detail)
{
    results.Add(new CheckResult(name, ok, detail));
    Console.WriteLine($"[{(ok ? "PASS" : "FAIL")}] {name}: {detail}");
}

async Task<HttpResponseMessage> SendAsync(
    HttpMethod method,
    string path,
    string? key,
    object? body = null,
    string? idempotencyKey = null)
{
    using var request = new HttpRequestMessage(method, path);
    if (key is not null)
    {
        request.Headers.TryAddWithoutValidation("X-Api-Key", key);
    }

    if (idempotencyKey is not null)
    {
        request.Headers.TryAddWithoutValidation("Idempotency-Key", idempotencyKey);
    }

    if (body is not null)
    {
        var json = JsonSerializer.Serialize(body);
        request.Content = new StringContent(json, Encoding.UTF8, "application/json");
    }

    return await http.SendAsync(request);
}

static JsonElement? TryParseJson(string text)
{
    try
    {
        using var doc = JsonDocument.Parse(text);
        return doc.RootElement.Clone();
    }
    catch (JsonException)
    {
        return null;
    }
}

static bool TryGetProperty(JsonElement element, string name, out JsonElement value)
{
    if (element.ValueKind == JsonValueKind.Object)
    {
        foreach (var property in element.EnumerateObject())
        {
            if (string.Equals(property.Name, name, StringComparison.OrdinalIgnoreCase))
            {
                value = property.Value;
                return true;
            }
        }
    }

    value = default;
    return false;
}

static int? GetInt(JsonElement element, string name)
{
    if (!TryGetProperty(element, name, out var value))
    {
        return null;
    }

    if (value.ValueKind == JsonValueKind.Number && value.TryGetInt32(out var number))
    {
        return number;
    }

    if (value.ValueKind == JsonValueKind.String && int.TryParse(value.GetString(), out var parsed))
    {
        return parsed;
    }

    return null;
}

static List<int> GetItemIds(JsonElement root, string idName, out int itemCount)
{
    var ids = new List<int>();
    itemCount = 0;
    if (!TryGetProperty(root, "items", out var items) || items.ValueKind != JsonValueKind.Array)
    {
        return ids;
    }

    foreach (var item in items.EnumerateArray())
    {
        itemCount++;
        var id = GetInt(item, idName);
        if (id.HasValue)
        {
            ids.Add(id.Value);
        }
    }

    return ids;
}

static List<string> ExtractRowIds(string html, string testId, string idAttribute)
{
    var ids = new List<string>();
    var rowTags = Regex.Matches(
        html,
        $"<[^>]*data-testid=[\"']{Regex.Escape(testId)}[\"'][^>]*>",
        RegexOptions.IgnoreCase);
    foreach (Match tag in rowTags)
    {
        var idMatch = Regex.Match(
            tag.Value,
            $"data-{Regex.Escape(idAttribute)}=[\"'](\\d+)[\"']",
            RegexOptions.IgnoreCase);
        if (idMatch.Success)
        {
            ids.Add(idMatch.Groups[1].Value);
        }
    }

    return ids;
}

// ---------------------------------------------------------------- startup
try
{
    using var startupResponse = await SendAsync(HttpMethod.Get, "/members", key: null);
    Record("startup.page_reachable", startupResponse.StatusCode == System.Net.HttpStatusCode.OK,
        $"GET /members -> {(int)startupResponse.StatusCode}");
}
catch (Exception ex)
{
    Record("startup.page_reachable", false, $"GET /members threw {ex.GetType().Name}: {ex.Message}");
    Console.WriteLine("SUMMARY total=1 passed=0 failed=1");
    Console.WriteLine("VERIFIER:FAIL");
    return 1;
}

// ---------------------------------------------------------------- auth (401)
{
    using var r1 = await SendAsync(HttpMethod.Get, "/api/members", key: null);
    using var r2 = await SendAsync(HttpMethod.Get, "/api/traces/1", key: null);
    using var r3 = await SendAsync(HttpMethod.Get, "/api/members", key: "wrong-verifier-key");
    var ok = (int)r1.StatusCode == 401 && (int)r2.StatusCode == 401 && (int)r3.StatusCode == 401;
    Record("auth.unauthorized", ok,
        $"no-key /api/members={(int)r1.StatusCode}, no-key /api/traces/1={(int)r2.StatusCode}, wrong-key /api/members={(int)r3.StatusCode} (expected 401/401/401)");
}

// ---------------------------------------------------------------- seed + members pagination
HashSet<int> memberPage1Ids = new();
var membersTotal = -1;
{
    using var response = await SendAsync(HttpMethod.Get, "/api/members?page=1&pageSize=20", apiKey);
    var text = await response.Content.ReadAsStringAsync();
    var json = TryParseJson(text);
    var items = 0;
    var total = -1;
    var pageSizeEcho = -1;
    var pageEcho = -1;
    if ((int)response.StatusCode == 200 && json.HasValue)
    {
        var ids = GetItemIds(json.Value, "id", out items);
        memberPage1Ids = ids.ToHashSet();
        total = GetInt(json.Value, "total") ?? -1;
        pageSizeEcho = GetInt(json.Value, "pageSize") ?? -1;
        pageEcho = GetInt(json.Value, "page") ?? -1;
    }

    membersTotal = total;
    var ok = (int)response.StatusCode == 200 && items == 20 && total == expectedMembers
             && pageSizeEcho == 20 && pageEcho == 1;
    Record("seed.members", ok,
        $"GET /api/members?page=1&pageSize=20 -> {(int)response.StatusCode}, items={items}, total={total} (expected {expectedMembers}), page={pageEcho}, pageSize={pageSizeEcho}");
}

// ---------------------------------------------------------------- pagination boundaries
{
    var ok = true;
    var details = new List<string>();

    // members page 2 must be a second, non-overlapping page of 20.
    using (var r = await SendAsync(HttpMethod.Get, "/api/members?page=2&pageSize=20", apiKey))
    {
        var text = await r.Content.ReadAsStringAsync();
        var json = TryParseJson(text);
        var items = 0;
        var ids = new List<int>();
        if ((int)r.StatusCode == 200 && json.HasValue)
        {
            ids = GetItemIds(json.Value, "id", out items);
        }

        var disjoint = ids.Count > 0 && ids.All(id => !memberPage1Ids.Contains(id));
        var pageOk = (int)r.StatusCode == 200 && items == 20 && disjoint;
        ok &= pageOk;
        details.Add($"members page=2 items={items} disjoint={disjoint} status={(int)r.StatusCode}");
    }

    // members pageSize=50 allowed.
    using (var r = await SendAsync(HttpMethod.Get, "/api/members?page=1&pageSize=50", apiKey))
    {
        var text = await r.Content.ReadAsStringAsync();
        var json = TryParseJson(text);
        var items = 0;
        var echoed = -1;
        if ((int)r.StatusCode == 200 && json.HasValue)
        {
            GetItemIds(json.Value, "id", out items);
            echoed = GetInt(json.Value, "pageSize") ?? -1;
        }

        var expected = membersTotal >= 0 ? Math.Min(50, membersTotal) : 50;
        var limitOk = (int)r.StatusCode == 200 && items == expected && echoed <= 50;
        ok &= limitOk;
        details.Add($"pageSize=50 status={(int)r.StatusCode} items={items} expected={expected} echoed={echoed}");
    }

    // members pageSize=51 must be rejected (400) or clamped to <= 50.
    using (var r = await SendAsync(HttpMethod.Get, "/api/members?page=1&pageSize=51", apiKey))
    {
        var text = await r.Content.ReadAsStringAsync();
        var json = TryParseJson(text);
        var status = (int)r.StatusCode;
        var accepted = false;
        var items = 0;
        var echoed = -1;
        if (status == 400)
        {
            accepted = true;
        }
        else if (status == 200 && json.HasValue)
        {
            GetItemIds(json.Value, "id", out items);
            echoed = GetInt(json.Value, "pageSize") ?? -1;
            accepted = items <= 50 && echoed <= 50;
        }

        ok &= accepted;
        details.Add($"pageSize=51 status={status} items={items} echoed={echoed} accepted={accepted}");
    }

    // invalid pagination parameters -> 400.
    using (var r = await SendAsync(HttpMethod.Get, "/api/members?page=0&pageSize=20", apiKey))
    {
        var pageZeroOk = (int)r.StatusCode == 400;
        ok &= pageZeroOk;
        details.Add($"page=0 status={(int)r.StatusCode}");
    }

    using (var r = await SendAsync(HttpMethod.Get, "/api/traces/1?page=1&pageSize=0", apiKey))
    {
        var sizeZeroOk = (int)r.StatusCode == 400;
        ok &= sizeZeroOk;
        details.Add($"traces pageSize=0 status={(int)r.StatusCode}");
    }

    // traces pagination: member 1 has 60 seeded traces; pageSize=50 -> page1=50, page2=10.
    var traceTotalBefore = -1;
    using (var r = await SendAsync(HttpMethod.Get, "/api/traces/1?page=1&pageSize=50", apiKey))
    {
        var text = await r.Content.ReadAsStringAsync();
        var json = TryParseJson(text);
        var items = 0;
        var total = -1;
        if ((int)r.StatusCode == 200 && json.HasValue)
        {
            GetItemIds(json.Value, "id", out items);
            total = GetInt(json.Value, "total") ?? -1;
        }

        traceTotalBefore = total;
        var expected = total >= 0 ? Math.Min(50, total) : 50;
        var firstPageOk = (int)r.StatusCode == 200 && total >= 60 && items == expected;
        ok &= firstPageOk;
        details.Add($"traces/1 page=1 size=50 status={(int)r.StatusCode} items={items} total={total}");
    }

    using (var r = await SendAsync(HttpMethod.Get, "/api/traces/1?page=2&pageSize=50", apiKey))
    {
        var text = await r.Content.ReadAsStringAsync();
        var json = TryParseJson(text);
        var items = 0;
        if ((int)r.StatusCode == 200 && json.HasValue)
        {
            GetItemIds(json.Value, "id", out items);
        }

        var expected = traceTotalBefore >= 50 ? Math.Min(50, traceTotalBefore - 50) : 0;
        var secondPageOk = (int)r.StatusCode == 200 && items == expected;
        ok &= secondPageOk;
        details.Add($"traces/1 page=2 size=50 status={(int)r.StatusCode} items={items} expected={expected}");
    }

    using (var r = await SendAsync(HttpMethod.Get, "/api/traces/1?page=1&pageSize=51", apiKey))
    {
        var text = await r.Content.ReadAsStringAsync();
        var json = TryParseJson(text);
        var status = (int)r.StatusCode;
        var accepted = false;
        var items = 0;
        if (status == 400)
        {
            accepted = true;
        }
        else if (status == 200 && json.HasValue)
        {
            GetItemIds(json.Value, "id", out items);
            var echoed = GetInt(json.Value, "pageSize") ?? -1;
            accepted = items <= 50 && echoed <= 50;
        }

        ok &= accepted;
        details.Add($"traces/1 pageSize=51 status={status} items={items} accepted={accepted}");
    }

    using (var r = await SendAsync(HttpMethod.Get, "/api/traces/999999?page=1&pageSize=10", apiKey))
    {
        var unknownOk = (int)r.StatusCode == 404;
        ok &= unknownOk;
        details.Add($"traces/999999 status={(int)r.StatusCode}");
    }

    Record("pagination.boundaries", ok, string.Join("; ", details));
}

// ---------------------------------------------------------------- idempotency
int traceTotalAfterFirstPost = -1;
{
    var idempotencyKey = $"verifier-{Guid.NewGuid():N}";
    var ok = true;
    var details = new List<string>();
    var body = new { memberId = 1, action = "verifier_probe", detail = "idempotency check" };
    var before = -1;

    using (var pre = await SendAsync(HttpMethod.Get, "/api/traces/1?page=1&pageSize=1", apiKey))
    {
        var json = TryParseJson(await pre.Content.ReadAsStringAsync());
        if ((int)pre.StatusCode == 200 && json.HasValue)
        {
            before = GetInt(json.Value, "total") ?? -1;
        }
    }

    int firstId = -1;
    using (var first = await SendAsync(HttpMethod.Post, "/api/traces", apiKey, body, idempotencyKey))
    {
        var json = TryParseJson(await first.Content.ReadAsStringAsync());
        if (json.HasValue)
        {
            firstId = GetInt(json.Value, "id") ?? -1;
        }

        var firstOk = ((int)first.StatusCode == 200 || (int)first.StatusCode == 201) && firstId > 0;
        ok &= firstOk;
        details.Add($"first POST status={(int)first.StatusCode} id={firstId}");
    }

    int secondId = -1;
    using (var second = await SendAsync(HttpMethod.Post, "/api/traces", apiKey,
               new { memberId = 1, action = "verifier_probe", detail = "duplicate attempt" }, idempotencyKey))
    {
        var json = TryParseJson(await second.Content.ReadAsStringAsync());
        if (json.HasValue)
        {
            secondId = GetInt(json.Value, "id") ?? -1;
        }

        var replayOk = (int)second.StatusCode == 200 && secondId == firstId && firstId > 0;
        ok &= replayOk;
        details.Add($"replay POST status={(int)second.StatusCode} id={secondId}");
    }

    using (var post = await SendAsync(HttpMethod.Get, "/api/traces/1?page=1&pageSize=1", apiKey))
    {
        var json = TryParseJson(await post.Content.ReadAsStringAsync());
        traceTotalAfterFirstPost = json.HasValue ? GetInt(json.Value, "total") ?? -1 : -1;
    }

    var countOk = before >= 0 && traceTotalAfterFirstPost == before + 1;
    ok &= countOk;
    details.Add($"total before={before} after_two_posts={traceTotalAfterFirstPost}");

    using (var missing = await SendAsync(HttpMethod.Post, "/api/traces", apiKey, body, idempotencyKey: null))
    {
        var missingOk = (int)missing.StatusCode == 400;
        ok &= missingOk;
        details.Add($"missing Idempotency-Key status={(int)missing.StatusCode}");
    }

    Record("idempotency.replay", ok, string.Join("; ", details));
}

// ---------------------------------------------------------------- performance (10 samples, P95 < 1500ms)
{
    const int samples = 10;
    var elapsed = new List<double>(samples);
    var errors = 0;
    for (var i = 0; i < samples; i++)
    {
        var sw = Stopwatch.StartNew();
        using var response = await SendAsync(HttpMethod.Get, "/api/members?page=1&pageSize=20", apiKey);
        sw.Stop();
        if ((int)response.StatusCode != 200)
        {
            errors++;
        }

        elapsed.Add(sw.Elapsed.TotalMilliseconds);
    }

    var sorted = elapsed.OrderBy(x => x).ToList();
    var index = (int)Math.Ceiling(samples * 0.95) - 1;
    var p95 = sorted[Math.Clamp(index, 0, sorted.Count - 1)];
    var errorRate = errors / (double)samples;
    var ok = errors == 0 && p95 < P95ThresholdMs;
    Record("performance.p95", ok,
        string.Format(CultureInfo.InvariantCulture,
            "samples={0} p95_ms={1:F2} threshold_ms={2} error_rate={3:F3}",
            samples, p95, P95ThresholdMs, errorRate));
}

// ---------------------------------------------------------------- rate limit (429)
{
    var tasks = new List<Task<int>>();
    for (var i = 0; i < BurstRequests; i++)
    {
        tasks.Add(Task.Run(async () =>
        {
            try
            {
                using var response = await SendAsync(HttpMethod.Get, "/api/members?page=1&pageSize=1", apiKey);
                return (int)response.StatusCode;
            }
            catch
            {
                return -1;
            }
        }));
    }

    var statuses = await Task.WhenAll(tasks);
    var count429 = statuses.Count(s => s == 429);
    var count200 = statuses.Count(s => s == 200);
    var other = statuses.Length - count429 - count200;
    Record("rate_limit.429", count429 >= 1,
        $"burst={BurstRequests} status_429={count429} status_200={count200} other={other} (expected at least one 429)");

    // Let the fixed rate-limit window drain so repeated verifier runs start clean.
    await Task.Delay(1200);
}

// ---------------------------------------------------------------- interaction (Blazor pages)
{
    var ok = true;
    var details = new List<string>();

    using (var p1 = await SendAsync(HttpMethod.Get, "/members?page=1", key: null))
    {
        var html1 = await p1.Content.ReadAsStringAsync();
        using var p2 = await SendAsync(HttpMethod.Get, "/members?page=2", key: null);
        var html2 = await p2.Content.ReadAsStringAsync();

        var ids1 = ExtractRowIds(html1, "member-row", "member-id");
        var ids2 = ExtractRowIds(html2, "member-row", "member-id");
        var noPlaceholder = !html1.Contains("data-testid=\"placeholder\"", StringComparison.OrdinalIgnoreCase)
                            && !html2.Contains("data-testid=\"placeholder\"", StringComparison.OrdinalIgnoreCase);
        var disjoint = ids1.Count > 0 && ids2.Count > 0 && ids1.All(id => !ids2.Contains(id));
        var hasNav = html1.Contains("data-testid=\"next-page\"", StringComparison.OrdinalIgnoreCase)
                     && html2.Contains("data-testid=\"prev-page\"", StringComparison.OrdinalIgnoreCase);
        var pageOk = (int)p1.StatusCode == 200 && (int)p2.StatusCode == 200
                     && ids1.Count == 20 && ids2.Count == 20 && disjoint && noPlaceholder && hasNav;
        ok &= pageOk;
        details.Add($"members page1_rows={ids1.Count} page2_rows={ids2.Count} disjoint={disjoint} placeholder_absent={noPlaceholder} nav={hasNav}");
    }

    using (var t1 = await SendAsync(HttpMethod.Get, "/traces?memberId=1&page=1", key: null))
    {
        var html1 = await t1.Content.ReadAsStringAsync();
        using var t2 = await SendAsync(HttpMethod.Get, "/traces?memberId=1&page=2", key: null);
        var html2 = await t2.Content.ReadAsStringAsync();

        var ids1 = ExtractRowIds(html1, "trace-row", "trace-id");
        var ids2 = ExtractRowIds(html2, "trace-row", "trace-id");
        var noPlaceholder = !html1.Contains("data-testid=\"placeholder\"", StringComparison.OrdinalIgnoreCase)
                            && !html2.Contains("data-testid=\"placeholder\"", StringComparison.OrdinalIgnoreCase);
        var disjoint = ids1.Count > 0 && ids2.Count > 0 && ids1.All(id => !ids2.Contains(id));
        var pageOk = (int)t1.StatusCode == 200 && (int)t2.StatusCode == 200
                     && ids1.Count == 20 && ids2.Count == 20 && disjoint && noPlaceholder;
        ok &= pageOk;
        details.Add($"traces page1_rows={ids1.Count} page2_rows={ids2.Count} disjoint={disjoint} placeholder_absent={noPlaceholder}");
    }

    Record("interaction.pages", ok, string.Join("; ", details));
}

var passed = results.Count(r => r.Ok);
var failed = results.Count - passed;
Console.WriteLine($"SUMMARY total={results.Count} passed={passed} failed={failed}");
if (failed > 0)
{
    Console.WriteLine("VERIFIER:FAIL");
    return 1;
}

Console.WriteLine("VERIFIER:PASS");
return 0;

internal sealed record CheckResult(string Name, bool Ok, string Detail);