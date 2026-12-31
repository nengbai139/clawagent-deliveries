using BlazorB5.Reference.Data;
using BlazorB5.Reference.Models;
using BlazorB5.Reference.Options;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;

namespace BlazorB5.Reference.Controllers;

[ApiController]
[Route("api/traces")]
public sealed class TracesController : ControllerBase
{
    private readonly AppDbContext _db;
    private readonly ApiOptions _options;

    public TracesController(AppDbContext db, IOptions<ApiOptions> options)
    {
        _db = db;
        _options = options.Value;
    }

    [HttpGet("{memberId:int}")]
    public async Task<IActionResult> List(int memberId, [FromQuery] int page = 1, [FromQuery] int? pageSize = null)
    {
        var size = pageSize ?? _options.DefaultPageSize;
        if (page < 1)
        {
            return BadRequest(new { error = "invalid_page" });
        }

        if (size < 1 || size > _options.MaxPageSize)
        {
            return BadRequest(new { error = "invalid_page_size" });
        }

        if (!await _db.Members.AsNoTracking().AnyAsync(m => m.Id == memberId))
        {
            return NotFound(new { error = "member_not_found" });
        }

        var query = _db.Traces.AsNoTracking()
            .Where(t => t.MemberId == memberId)
            .OrderByDescending(t => t.OccurredAt)
            .ThenByDescending(t => t.Id);
        var total = await query.CountAsync();
        var skip = ((long)page - 1) * size;
        var items = skip >= total
            ? new List<TraceRecord>()
            : await query.Skip((int)skip).Take(size).ToListAsync();

        return Ok(new { items, page, pageSize = size, total });
    }

    [HttpPost]
    public async Task<IActionResult> Create(
        [FromHeader(Name = "Idempotency-Key")] string? idempotencyKey,
        [FromBody] CreateTraceRequest? request)
    {
        if (string.IsNullOrWhiteSpace(idempotencyKey))
        {
            return BadRequest(new { error = "idempotency_key_required" });
        }

        if (idempotencyKey.Length > 128)
        {
            return BadRequest(new { error = "idempotency_key_too_long" });
        }

        if (request is null)
        {
            return BadRequest(new { error = "invalid_body" });
        }

        if (request.MemberId < 1)
        {
            return BadRequest(new { error = "invalid_member_id" });
        }

        var action = request.Action?.Trim() ?? string.Empty;
        if (action.Length == 0)
        {
            return BadRequest(new { error = "action_required" });
        }

        if (action.Length > 100)
        {
            return BadRequest(new { error = "action_too_long" });
        }

        var detail = request.Detail?.Trim() ?? string.Empty;
        if (detail.Length > 500)
        {
            return BadRequest(new { error = "detail_too_long" });
        }

        if (!await _db.Members.AsNoTracking().AnyAsync(m => m.Id == request.MemberId))
        {
            return NotFound(new { error = "member_not_found" });
        }

        var existing = await _db.Traces.AsNoTracking()
            .FirstOrDefaultAsync(t => t.IdempotencyKey == idempotencyKey);
        if (existing is not null)
        {
            return Ok(existing);
        }

        var entity = new TraceRecord
        {
            MemberId = request.MemberId,
            Action = action,
            Detail = detail,
            OccurredAt = request.OccurredAt ?? DateTime.UtcNow,
            IdempotencyKey = idempotencyKey,
        };
        _db.Traces.Add(entity);

        try
        {
            await _db.SaveChangesAsync();
        }
        catch (DbUpdateException)
        {
            // A concurrent request with the same Idempotency-Key won the unique-index race.
            _db.Entry(entity).State = EntityState.Detached;
            var winner = await _db.Traces.AsNoTracking()
                .FirstOrDefaultAsync(t => t.IdempotencyKey == idempotencyKey);
            if (winner is null)
            {
                throw;
            }

            return Ok(winner);
        }

        return StatusCode(StatusCodes.Status201Created, entity);
    }
}