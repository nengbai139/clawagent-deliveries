using BlazorB5.Reference.Models;

namespace BlazorB5.Reference.Data;

public static class SeedData
{
    private static readonly string[] Tiers = { "Bronze", "Silver", "Gold", "Platinum" };
    private static readonly string[] Actions = { "login", "profile_update", "order_created", "ticket_reply", "level_up" };

    /// <summary>
    /// Creates the SQLite database on first start and backfills any missing seed rows
    /// (member ids 1..memberCount, trace ids 1..traceCount). Safe to run on every start.
    /// </summary>
    public static void EnsureSeeded(AppDbContext db, int memberCount, int traceCount)
    {
        if (memberCount < 0 || traceCount < 0)
        {
            throw new ArgumentOutOfRangeException(nameof(memberCount), "Seed counts must be non-negative.");
        }

        db.Database.EnsureCreated();

        var existingMemberIds = db.Members.Select(m => m.Id).ToHashSet();
        var missingMembers = new List<Member>();
        for (var id = 1; id <= memberCount; id++)
        {
            if (existingMemberIds.Contains(id))
            {
                continue;
            }

            missingMembers.Add(new Member
            {
                Id = id,
                Name = $"Member {id:000}",
                Email = $"member{id:000}@example.test",
                Tier = Tiers[(id - 1) % Tiers.Length],
                JoinedAt = new DateTime(2024, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddDays(id - 1),
            });
        }

        if (missingMembers.Count > 0)
        {
            db.Members.AddRange(missingMembers);
            db.SaveChanges();
        }

        var existingTraceIds = db.Traces.Select(t => t.Id).ToHashSet();
        var missingTraces = new List<TraceRecord>();
        for (var id = 1; id <= traceCount; id++)
        {
            if (existingTraceIds.Contains(id))
            {
                continue;
            }

            var memberId = MemberIdForTrace(id, memberCount);
            missingTraces.Add(new TraceRecord
            {
                Id = id,
                MemberId = memberId,
                Action = Actions[(id - 1) % Actions.Length],
                Detail = $"Seeded trace #{id} for member {memberId:000}",
                OccurredAt = new DateTime(2025, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddHours(id - 1),
                IdempotencyKey = $"seed-trace-{id}",
            });
        }

        if (missingTraces.Count > 0)
        {
            db.Traces.AddRange(missingTraces);
            db.SaveChanges();
        }
    }

    /// <summary>
    /// Traces 1..60 belong to member 1 (so member 1 has more than one page at pageSize=50);
    /// the remaining traces round-robin over members 2..21.
    /// </summary>
    public static int MemberIdForTrace(int traceId, int memberCount)
    {
        if (memberCount <= 1)
        {
            return 1;
        }

        if (traceId <= 60)
        {
            return 1;
        }

        var fanOut = Math.Min(20, memberCount - 1);
        return ((traceId - 61) % fanOut) + 2;
    }
}