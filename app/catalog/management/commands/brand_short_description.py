"""Print the stored short_description of one brand (read only; DEC-143).

scripts/smoke-auth.sh uses this to tell a blank column from one that holds text. The API cannot show
that difference, because a blank column is displayed as the read-time summary (DEC-052).

Prints the raw column value with no trailing newline, so empty output means the column is blank.
Reads through the ORM and writes nothing.
"""

from django.core.management.base import BaseCommand, CommandError

from catalog.models import Brand


class Command(BaseCommand):
    help = (
        "Print the stored short_description of the brand with this slug, raw and without a trailing "
        "newline. Prints nothing when the stored value is blank."
    )

    def add_arguments(self, parser):
        parser.add_argument("slug")

    def handle(self, *args, **options):
        slug = options["slug"]
        try:
            brand = Brand.objects.only("short_description").get(slug=slug)
        except Brand.DoesNotExist:
            raise CommandError(f"No brand with slug {slug!r}.")
        self.stdout.write(brand.short_description, ending="")
