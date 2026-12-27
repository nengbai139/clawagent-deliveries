def _assertions(ui_report):
    report = ui_report.get("report")
    assert report is not None, (
        f"vitest produced no JSON report (exit {ui_report['returncode']}):\n{ui_report['output'][-4000:]}"
    )
    found = {}
    for suite in report.get("testResults", []):
        for assertion in suite.get("assertionResults", []):
            title = assertion.get("title") or assertion.get("fullName")
            found[title] = assertion
    return found


def _assert_ui_passed(ui_report, title):
    assertions = _assertions(ui_report)
    assert title in assertions, (
        f"UI test {title!r} not found in report; found={sorted(assertions)}; "
        f"output=\n{ui_report['output'][-4000:]}"
    )
    assertion = assertions[title]
    assert assertion.get("status") == "passed", (
        f"UI test {title!r} failed: {assertion.get('failureMessages')}"
    )


def test_ui_renders_products_and_orders(ui_report):
    _assert_ui_passed(ui_report, "renders products and orders with totals")


def test_ui_adds_multi_item_cart_and_submits(ui_report):
    _assert_ui_passed(ui_report, "adds multiple items to cart and submits multi-item order")


def test_ui_validation_blocks_submit(ui_report):
    _assert_ui_passed(ui_report, "shows validation errors and does not submit")


def test_ui_server_error_keeps_cart(ui_report):
    _assert_ui_passed(ui_report, "shows server error and keeps cart")


def test_ui_empty_states_and_remove_item(ui_report):
    _assert_ui_passed(ui_report, "shows empty states and supports cart item removal")


def test_ui_loading_states(ui_report):
    _assert_ui_passed(ui_report, "shows loading states before data arrives")


def test_frontend_production_build(frontend_dist):
    assert frontend_dist["returncode"] == 0, (
        f"npm run build failed:\n{frontend_dist['output'][-4000:]}"
    )
    assert frontend_dist["dist_index"].exists(), "dist/index.html missing after build"
