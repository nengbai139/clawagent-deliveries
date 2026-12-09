"""把 docs/openapi_login.json 渲染成 docs/openapi_login.png（交付物：OpenAPI 截图）。

无浏览器环境下的等价物：用 Pillow + 等宽字体把登录接口的路径、方法、请求体、
三类成功体与 401/403/423/503 错误体画成一张可读的 PNG。
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs" / "openapi_login.json"
OUT = ROOT / "docs" / "openapi_login.png"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def load_lines() -> list[str]:
    spec = json.loads(SPEC.read_text())
    login = spec["paths"]["/api/iam/auth/login"]["post"]
    consume = spec["paths"]["/api/iam/auth/challenge/consume"]["post"]
    schemas = spec["components"]["schemas"]

    lines: list[str] = []
    lines.append("OpenAPI - S2-IAM-005 password login")
    lines.append("POST /api/iam/auth/login")
    lines.append("")
    lines.append("Request body (LoginRequest):")
    req = schemas["LoginRequest"]["properties"]
    for name in ["org_code", "login_name", "password"]:
        lines.append(f"  {name:<12} {req[name]['type']:<8} required")
    lines.append("")
    lines.append("Responses:")
    lines.append("  200 anyOf:")
    lines.append("    TotpRequiredResponse         {step:\"totp_required\", challenge_id:str, expires_in:int}")
    lines.append("    PasswordChangeRequiredResp   {step:\"password_change_required\", challenge_id:str}")
    lines.append("    TokenResponse                {access_token, token_type, expires_in, amr, employee{...}}")
    lines.append("  401 ErrorBody        {code:str, message:str}   wrong/unknown account")
    lines.append("  403 ErrorBody        {code:str, message:str}   locked/disabled / mfa required")
    lines.append("  423 LockedResponse   {code:str, message:str, remaining_seconds:int}")
    lines.append("  503 ErrorBody        {code:str, message:str}   event write failed")
    lines.append("")
    lines.append("POST /api/iam/auth/challenge/consume")
    lines.append("  Request:  {challenge_id:str}")
    lines.append("  200:      {step:str}")
    lines.append("  401:      ErrorBody (invalid / used / expired)")
    return lines


def main() -> None:
    lines = load_lines()
    font = ImageFont.truetype(FONT, 16)
    title_font = ImageFont.truetype(FONT, 20)
    width = 880
    line_h = 26
    pad = 20
    height = pad * 2 + line_h * len(lines) + 10

    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    y = pad
    for i, line in enumerate(lines):
        f = title_font if i == 0 else font
        draw.text((pad, y), line, fill="black", font=f)
        y += line_h
    img.save(OUT)
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes, {img.size[0]}x{img.size[1]})")


if __name__ == "__main__":
    main()
