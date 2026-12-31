using BlazorB5.Reference.Data;
using BlazorB5.Reference.Options;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;

namespace BlazorB5.Reference.Controllers;

[ApiController]
[Route("api/members")]
public sealed class MembersController : ControllerBase
{
    private readonly AppDbContext _db;
    private readonly ApiOptions _options;

    public MembersController(AppDbContext db, IOptions<ApiOptions> options)
    {
        _db = db;
        _options = options.Value;
    }

    [HttpGet]
    public async Task<IActionResult> List([FromQuery] int page = 1, [FromQuery] int? pageSize = null)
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

        var query = _db.Members.AsNoTracking().OrderBy(m => m.Id);
        var total = await query.CountAsync();
        var skip = ((long)page - 1) * size;
        var items = skip >= total
            ? new List<Models.Member>()
            : await query.Skip((int)skip).Take(size).ToListAsync();

        return Ok(new { items, page, pageSize = size, total });
    }
}