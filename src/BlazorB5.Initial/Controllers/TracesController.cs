using Microsoft.AspNetCore.Mvc;

namespace BlazorB5.Initial.Controllers;

[ApiController]
[Route("api/traces")]
public sealed class TracesController : ControllerBase
{
    // TODO: implement GET /api/traces/{memberId} (API-key auth, pagination, pageSize limit 50).
    [HttpGet("{memberId:int}")]
    public IActionResult List(int memberId)
    {
        return StatusCode(StatusCodes.Status501NotImplemented, new { error = "not_implemented" });
    }

    // TODO: implement POST /api/traces (API-key auth, Idempotency-Key replay, validation).
    [HttpPost]
    public IActionResult Create()
    {
        return StatusCode(StatusCodes.Status501NotImplemented, new { error = "not_implemented" });
    }
}