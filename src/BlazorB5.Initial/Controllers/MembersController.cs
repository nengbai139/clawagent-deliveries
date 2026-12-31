using Microsoft.AspNetCore.Mvc;

namespace BlazorB5.Initial.Controllers;

[ApiController]
[Route("api/members")]
public sealed class MembersController : ControllerBase
{
    // TODO: implement GET /api/members (API-key auth, pagination, pageSize limit 50).
    [HttpGet]
    public IActionResult List()
    {
        return StatusCode(StatusCodes.Status501NotImplemented, new { error = "not_implemented" });
    }
}