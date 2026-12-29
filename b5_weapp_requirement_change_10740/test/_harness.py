from verifier import checks
from verifier.config import load_config


def run_check(workspace, check_func):
    cfg = load_config()
    ctx = checks.CheckContext(
        workspace,
        now=cfg["now"],
        node=cfg["node"],
        timeout=cfg["timeout"],
    )
    check_func(ctx)
