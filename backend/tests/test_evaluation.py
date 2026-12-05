from evaluation.runner import Case, execute, markdown, outcome_code


def test_runner_records_a_scenario_failure_and_continues():
    def wrong(_):
        raise AssertionError("expected 3.10, got 3.12")

    completed = []

    def good(_):
        completed.append(True)
        return "Both original sources were returned."

    results = execute(None, [Case("history", "History", wrong), Case("sources", "Sources", good)])
    assert completed == [True]
    assert [(case.id, case.status) for case in results] == [
        ("history", "fail"),
        ("sources", "pass"),
    ]
    assert results[0].detail == "expected 3.10, got 3.12"
    assert outcome_code(results) == 1


def test_blocked_run_is_distinct_from_behavior_failure():
    assert outcome_code([], blocked=True) == 2
    assert outcome_code(execute(None, [Case("ready", "Ready", lambda _: "OK")])) == 0


def test_markdown_escapes_table_breakers_in_diagnostics():
    result = execute(None, [Case("notes", "Uses | separator", lambda _: "A|B\nsecond line")])
    report = markdown("example", "keyword", result)
    assert "1 passed" in report
    assert r"Uses \| separator" in report
    assert r"A\|B second line" in report
