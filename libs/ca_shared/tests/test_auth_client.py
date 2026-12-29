import http.client
import io
import json
import socket
import urllib.error

import pytest

from ca_shared import auth_client
from ca_shared.auth_client import (
    SERVICE_SECRET_HEADER,
    AuthServiceUnavailable,
    ConfirmedUser,
    TokenRejected,
    confirm_token,
)
from ca_shared.roles import EDITOR, READER

VERIFY_URL = "http://auth.test:8001/internal/verify-token/"
TOKEN = "header.payload.signature"
SECRET = "unit-test-secret-value"
SUB = "3f0c9a52-6d1e-5b7a-8c2f-0e4d9b1a7c63"


class FakeResponse:
    def __init__(self, status=200, body=b""):
        self.status = status
        self._body = body

    def read(self):
        if isinstance(self._body, BaseException):
            raise self._body
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


class FakeOpener:
    """Stands in for the urllib opener. ``outcome`` is returned, or raised if it is an exception."""

    def __init__(self, outcome):
        self.outcome = outcome
        self.request = None
        self.timeout = None
        self.calls = 0

    def open(self, request, timeout):
        self.calls += 1
        self.request = request
        self.timeout = timeout
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


@pytest.fixture
def use_opener(monkeypatch):
    def _use(outcome):
        fake = FakeOpener(outcome)
        monkeypatch.setattr(auth_client, "_OPENER", fake)
        return fake

    return _use


def _ok(body=None, status=200):
    if body is None:
        body = {"sub": SUB, "role": EDITOR}
    return FakeResponse(status=status, body=json.dumps(body).encode("utf-8"))


def _http_error(code):
    return urllib.error.HTTPError(VERIFY_URL, code, "msg", None, io.BytesIO(b""))


def test_header_name_is_a_constant():
    assert SERVICE_SECRET_HEADER == "X-CA-Service-Secret"


@pytest.mark.parametrize("role", [READER, EDITOR])
def test_200_returns_the_confirmed_user(use_opener, role):
    use_opener(_ok({"sub": SUB, "role": role}))
    user = confirm_token(TOKEN, VERIFY_URL, SECRET)
    assert user == ConfirmedUser(sub=SUB, role=role)


def test_request_is_a_json_post_with_the_token_and_secret(use_opener):
    fake = use_opener(_ok())
    confirm_token(TOKEN, VERIFY_URL, SECRET)
    req = fake.request
    assert req.get_method() == "POST"
    assert req.full_url == VERIFY_URL
    headers = {name.lower(): value for name, value in req.header_items()}
    assert headers["content-type"] == "application/json"
    assert headers[SERVICE_SECRET_HEADER.lower()] == SECRET
    assert json.loads(req.data.decode("utf-8")) == {"token": TOKEN}


def test_default_timeout_is_ten_seconds(use_opener):
    fake = use_opener(_ok())
    confirm_token(TOKEN, VERIFY_URL, SECRET)
    assert fake.timeout == 10.0


def test_custom_timeout_is_passed_through(use_opener):
    fake = use_opener(_ok())
    confirm_token(TOKEN, VERIFY_URL, SECRET, timeout=2.5)
    assert fake.timeout == 2.5


def test_401_raises_token_rejected(use_opener):
    use_opener(_http_error(401))
    with pytest.raises(TokenRejected):
        confirm_token(TOKEN, VERIFY_URL, SECRET)


@pytest.mark.parametrize("code", [403, 404, 500, 502, 503, 302, 301])
def test_other_http_errors_are_unavailable(use_opener, code):
    use_opener(_http_error(code))
    with pytest.raises(AuthServiceUnavailable):
        confirm_token(TOKEN, VERIFY_URL, SECRET)


@pytest.mark.parametrize("status", [201, 204, 299])
def test_non_200_success_status_is_unavailable(use_opener, status):
    use_opener(_ok(status=status))
    with pytest.raises(AuthServiceUnavailable):
        confirm_token(TOKEN, VERIFY_URL, SECRET)


def test_socket_timeout_is_unavailable(use_opener):
    use_opener(socket.timeout("timed out"))
    with pytest.raises(AuthServiceUnavailable):
        confirm_token(TOKEN, VERIFY_URL, SECRET)


def test_url_error_wrapping_a_timeout_is_unavailable(use_opener):
    use_opener(urllib.error.URLError(TimeoutError("timed out")))
    with pytest.raises(AuthServiceUnavailable):
        confirm_token(TOKEN, VERIFY_URL, SECRET)


def test_timeout_while_reading_the_body_is_unavailable(use_opener):
    use_opener(FakeResponse(status=200, body=TimeoutError("read timed out")))
    with pytest.raises(AuthServiceUnavailable):
        confirm_token(TOKEN, VERIFY_URL, SECRET)


def test_connection_refused_is_unavailable(use_opener):
    use_opener(urllib.error.URLError(ConnectionRefusedError("refused")))
    with pytest.raises(AuthServiceUnavailable):
        confirm_token(TOKEN, VERIFY_URL, SECRET)


def test_malformed_http_response_is_unavailable(use_opener):
    use_opener(http.client.BadStatusLine("garbage"))
    with pytest.raises(AuthServiceUnavailable):
        confirm_token(TOKEN, VERIFY_URL, SECRET)


@pytest.mark.parametrize(
    "raw",
    [
        b"not json at all",
        b"\xff\xfe\x00not utf-8",
        b"[]",
        b'"a string"',
        b"null",
        json.dumps({"role": EDITOR}).encode(),
        json.dumps({"sub": "", "role": EDITOR}).encode(),
        json.dumps({"sub": 42, "role": EDITOR}).encode(),
        json.dumps({"sub": SUB}).encode(),
        json.dumps({"sub": SUB, "role": "admin"}).encode(),
        json.dumps({"sub": SUB, "role": None}).encode(),
    ],
)
def test_malformed_200_body_is_unavailable(use_opener, raw):
    use_opener(FakeResponse(status=200, body=raw))
    with pytest.raises(AuthServiceUnavailable):
        confirm_token(TOKEN, VERIFY_URL, SECRET)


def test_error_messages_do_not_leak_the_token_or_secret(use_opener):
    use_opener(_http_error(401))
    with pytest.raises(TokenRejected) as rejected:
        confirm_token(TOKEN, VERIFY_URL, SECRET)
    assert TOKEN not in str(rejected.value)
    assert SECRET not in str(rejected.value)

    use_opener(urllib.error.URLError(ConnectionRefusedError("refused")))
    with pytest.raises(AuthServiceUnavailable) as unavailable:
        confirm_token(TOKEN, VERIFY_URL, SECRET)
    assert TOKEN not in str(unavailable.value)
    assert SECRET not in str(unavailable.value)


@pytest.mark.parametrize(
    "args",
    [
        ("", VERIFY_URL, SECRET),
        (TOKEN, VERIFY_URL, ""),
        (TOKEN, "file:///etc/hosts", SECRET),
        (TOKEN, "ftp://auth.test/verify", SECRET),
        (TOKEN, 123, SECRET),
    ],
)
def test_bad_arguments_raise_value_error_without_calling_auth(use_opener, args):
    fake = use_opener(_ok())
    with pytest.raises(ValueError):
        confirm_token(*args)
    assert fake.calls == 0


@pytest.mark.parametrize("timeout", [0, -1, True, "10"])
def test_bad_timeout_raises_value_error_without_calling_auth(use_opener, timeout):
    fake = use_opener(_ok())
    with pytest.raises(ValueError):
        confirm_token(TOKEN, VERIFY_URL, SECRET, timeout=timeout)
    assert fake.calls == 0


def test_redirects_are_not_followed():
    handler = auth_client._NoRedirect()
    assert handler.redirect_request(None, None, 302, "Found", {}, "http://elsewhere.test/") is None
    assert any(isinstance(h, auth_client._NoRedirect) for h in auth_client._OPENER.handlers)
