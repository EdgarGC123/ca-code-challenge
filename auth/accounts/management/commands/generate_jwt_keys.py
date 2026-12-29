"""Generate the RS256 keypair that signs and verifies JWTs (DEC-062).

Paths come from JWT_PRIVATE_KEY_PATH and JWT_PUBLIC_KEY_PATH. The private key is
written with mode 600 and the public key with mode 644. Neither key is printed.

Refuses to run when the private key already exists, so a key is never replaced by
accident. `make keys` checks the same thing before it calls this command.
"""

import os

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.management.base import BaseCommand, CommandError

KEY_SIZE = 2048
PRIVATE_KEY_ENV = "JWT_PRIVATE_KEY_PATH"
PUBLIC_KEY_ENV = "JWT_PUBLIC_KEY_PATH"


def _required_path(name):
    path = os.environ.get(name, "").strip()
    if not path:
        raise CommandError(f"{name} is not set; add it to .env.")
    return path


def _write_file(path, data, mode):
    """Write `data` to `path` with exactly `mode`, ignoring the process umask."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)
    os.chmod(path, mode)


class Command(BaseCommand):
    help = (
        "Generate the RS256 JWT keypair at JWT_PRIVATE_KEY_PATH and JWT_PUBLIC_KEY_PATH. "
        "Refuses to overwrite an existing private key. Keys are never printed."
    )

    def handle(self, *args, **options):
        private_path = _required_path(PRIVATE_KEY_ENV)
        public_path = _required_path(PUBLIC_KEY_ENV)
        if os.path.exists(private_path):
            raise CommandError(f"{private_path} already exists; refusing to overwrite it.")

        key = rsa.generate_private_key(public_exponent=65537, key_size=KEY_SIZE)
        private_pem = key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        public_pem = key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )

        # Public key first: if the private key write fails, the next run still generates a pair.
        _write_file(public_path, public_pem, 0o644)
        try:
            descriptor = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError as error:
            raise CommandError(f"{private_path} was created while generating; nothing was written.") from error
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(private_pem)
        os.chmod(private_path, 0o600)

        self.stdout.write(
            f"Wrote {private_path} (mode 600) and {public_path} (mode 644). Key contents not printed."
        )
