using BlazorB5.Reference.Models;
using Microsoft.EntityFrameworkCore;

namespace BlazorB5.Reference.Data;

public sealed class AppDbContext : DbContext
{
    public AppDbContext(DbContextOptions<AppDbContext> options)
        : base(options)
    {
    }

    public DbSet<Member> Members => Set<Member>();
    public DbSet<TraceRecord> Traces => Set<TraceRecord>();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<Member>(entity =>
        {
            entity.HasKey(m => m.Id);
            entity.Property(m => m.Name).IsRequired().HasMaxLength(120);
            entity.Property(m => m.Email).IsRequired().HasMaxLength(200);
            entity.Property(m => m.Tier).IsRequired().HasMaxLength(32);
        });

        modelBuilder.Entity<TraceRecord>(entity =>
        {
            entity.HasKey(t => t.Id);
            entity.Property(t => t.Action).IsRequired().HasMaxLength(100);
            entity.Property(t => t.Detail).IsRequired().HasMaxLength(500);
            entity.Property(t => t.IdempotencyKey).IsRequired().HasMaxLength(128);
            entity.HasIndex(t => t.IdempotencyKey).IsUnique();
            entity.HasIndex(t => new { t.MemberId, t.OccurredAt });
            entity.HasOne<Member>()
                .WithMany()
                .HasForeignKey(t => t.MemberId)
                .OnDelete(DeleteBehavior.Restrict);
        });
    }
}