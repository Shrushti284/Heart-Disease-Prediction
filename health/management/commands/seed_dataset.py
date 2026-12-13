from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from health.models import Admin_Helath_CSV


class Command(BaseCommand):
    help = "Register the bundled Machine_Learning/heart.csv dataset in Admin_Helath_CSV if missing."

    def handle(self, *args, **options):
        for record in Admin_Helath_CSV.objects.order_by('-id'):
            if record.csv_file:
                try:
                    if Path(record.csv_file.path).is_file():
                        self.stdout.write(
                            self.style.SUCCESS(
                                f"Dataset already configured (ID {record.id}: {record.csv_file.name})."
                            )
                        )
                        return
                except (ValueError, NotImplementedError):
                    continue

        bundled = Path(settings.BASE_DIR) / 'Machine_Learning' / 'heart.csv'
        if not bundled.is_file():
            self.stderr.write(self.style.ERROR(f"Bundled dataset not found at {bundled}"))
            return

        with bundled.open('rb') as csv_fp:
            record = Admin_Helath_CSV(name='Heart Disease Dataset')
            record.csv_file.save('heart.csv', File(csv_fp), save=True)

        self.stdout.write(
            self.style.SUCCESS(f"Seeded Admin_Helath_CSV record ID {record.id} from {bundled}")
        )
