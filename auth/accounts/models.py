"""Auth user model (DEC-036, DEC-042, DEC-064).

`id` is a UUID, so a migrated WordPress user gets the uuid5 from `ca_shared.identity` (DEC-036)
and a new user gets a random uuid4. `role` takes its values from `ca_shared.roles`, the same
names the app checks on PATCH (DEC-042). New users default to `reader`.
"""

import uuid

from ca_shared.roles import ALL_ROLES, READER
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.CharField(
        max_length=16,
        choices=[(role, role.capitalize()) for role in ALL_ROLES],
        default=READER,
    )
