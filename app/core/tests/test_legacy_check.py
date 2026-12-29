"""legacy_check (DEC-001, DEC-002, DEC-137). The `legacy` connection is mocked: no test reaches WordPress."""

from io import StringIO
from unittest import mock

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core.management.commands.legacy_check import COUNT_SQL, GRANTS_SQL, extra_privileges


@pytest.mark.parametrize(
    "line",
    [
        "GRANT USAGE ON *.* TO `wp_readonly`@`%`",
        "GRANT SELECT ON `wp`.* TO `wp_readonly`@`%`",
        "GRANT SELECT, USAGE ON `wp`.* TO `wp_readonly`@`%`",
    ],
)
def test_usage_and_select_grants_are_allowed(line):
    assert extra_privileges([line]) == []


@pytest.mark.parametrize(
    "line, expected",
    [
        ("GRANT SELECT, INSERT ON `wp`.* TO `wp_readonly`@`%`", "SELECT, INSERT ON `wp`.*"),
        ("GRANT UPDATE ON `wp`.* TO `wp_readonly`@`%`", "UPDATE ON `wp`.*"),
        ("GRANT ALL PRIVILEGES ON *.* TO `wp_readonly`@`%`", "ALL PRIVILEGES ON *.*"),
        (
            "GRANT SELECT ON `wp`.* TO `wp_readonly`@`%` WITH GRANT OPTION",
            "SELECT ON `wp`.* WITH GRANT OPTION",
        ),
        ("GRANT `some_role` TO `wp_readonly`@`%`", "unrecognised grant: GRANT `some_role` TO `wp_readonly`@`%`"),
    ],
)
def test_extra_grants_are_reported(line, expected):
    assert extra_privileges([line]) == [expected]


def test_only_the_extra_line_is_reported():
    lines = ["GRANT USAGE ON *.* TO `u`@`%`", "GRANT SELECT ON `wp`.* TO `u`@`%`", "GRANT UPDATE ON `wp`.* TO `u`@`%`"]
    assert extra_privileges(lines) == ["UPDATE ON `wp`.*"]


def _mock_legacy(count_rows, grant_rows):
    """A stand-in for connections["legacy"]: first cursor returns counts, second the grants."""
    cursor = mock.MagicMock()
    cursor.fetchall.side_effect = [count_rows, grant_rows]
    connection = mock.MagicMock()
    connection.cursor.return_value.__enter__.return_value = cursor
    return connection, cursor


def test_read_only_user_prints_read_only_ok_and_sends_only_selects():
    connection, cursor = _mock_legacy(
        count_rows=[("post", 12)],
        grant_rows=[("GRANT USAGE ON *.* TO `wp_readonly`@`%`",), ("GRANT SELECT ON `wp`.* TO `wp_readonly`@`%`",)],
    )
    out = StringIO()
    with mock.patch("core.management.commands.legacy_check.connections", {"legacy": connection}):
        call_command("legacy_check", stdout=out)

    assert [c.args[0] for c in cursor.execute.call_args_list] == [COUNT_SQL, GRANTS_SQL]
    assert "post: 12" in out.getvalue()
    assert "2 grant(s) checked" in out.getvalue()
    assert out.getvalue().rstrip().endswith("READ-ONLY OK")


def test_extra_privilege_fails_the_command_and_names_it():
    connection, _ = _mock_legacy(
        count_rows=[("post", 12)],
        grant_rows=[("GRANT SELECT ON `wp`.* TO `wp_readonly`@`%`",), ("GRANT UPDATE ON `wp`.* TO `wp_readonly`@`%`",)],
    )
    with mock.patch("core.management.commands.legacy_check.connections", {"legacy": connection}):
        with pytest.raises(CommandError) as excinfo:
            call_command("legacy_check", stdout=StringIO())

    assert "NOT READ-ONLY" in str(excinfo.value)
    assert "UPDATE ON `wp`.*" in str(excinfo.value)
    assert "READ-ONLY OK" not in str(excinfo.value)
