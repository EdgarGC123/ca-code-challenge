from ca_shared import __version__
from ca_shared.roles import ALL_ROLES, EDITOR, READER


def test_role_names_match_the_contract():
    assert READER == "reader"
    assert EDITOR == "editor"


def test_all_roles_lists_both_roles_once():
    assert ALL_ROLES == ("reader", "editor")
    assert len(set(ALL_ROLES)) == len(ALL_ROLES)


def test_package_version_is_1_1_0():
    assert __version__ == "1.1.0"
