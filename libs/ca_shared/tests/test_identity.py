import uuid

import pytest

from ca_shared.identity import WP_USER_NAMESPACE, wp_user_uuid


def test_namespace_is_the_documented_fixed_uuid():
    assert WP_USER_NAMESPACE == uuid.UUID("3b9f6e2a-7c41-4d8e-a5f0-91c2d7e4b618")


def test_same_id_gives_same_uuid():
    assert wp_user_uuid(7) == wp_user_uuid(7)


def test_result_is_uuid5_of_the_prefixed_name():
    assert wp_user_uuid(42) == uuid.uuid5(WP_USER_NAMESPACE, "wp-user:42")


def test_pinned_value_for_wp_user_1():
    # Recorded from the first run of this code; guards against any change to the namespace or name format.
    assert str(wp_user_uuid(1)) == "764511ba-166d-5055-9720-446d32d3567c"


def test_distinct_ids_give_distinct_uuids():
    ids = [wp_user_uuid(i) for i in range(1, 201)]
    assert len(set(ids)) == 200


@pytest.mark.parametrize("bad", [0, -1, -999])
def test_non_positive_id_raises_value_error(bad):
    with pytest.raises(ValueError):
        wp_user_uuid(bad)


@pytest.mark.parametrize("bad", ["1", 1.0, None, True])
def test_non_int_id_raises_type_error(bad):
    with pytest.raises(TypeError):
        wp_user_uuid(bad)
