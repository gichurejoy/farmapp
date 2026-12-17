from decimal import Decimal
from django.core.management.base import BaseCommand
from farm.models import Farm, Field, Crop, Season, ExpenseCategory


DEFAULT_CATEGORIES = [
    ('Land preparation', False, 1),
    ('Seeds', True, 2),
    ('Fertilisers', True, 3),
    ('Herbicides', True, 4),
    ('Fungicides', True, 5),
    ('Insecticides', True, 6),
    ('Labour', False, 7),
    ('Machinery hire', False, 8),
    ('Harvesting', False, 9),
    ('Transport', False, 10),
    ('Other expenses', False, 11),
]


def ensure_initial_data():
    for name, is_input, order in DEFAULT_CATEGORIES:
        ExpenseCategory.objects.get_or_create(
            name=name,
            defaults={'is_input_category': is_input, 'sort_order': order},
        )

    farm, _ = Farm.objects.get_or_create(
        name='Mau Narok Family Farm',
        defaults={
            'location': 'Mau Narok, Narok County, Kenya',
            'total_acres': Decimal('18.00'),
        },
    )

    for i in range(1, 9):
        Field.objects.get_or_create(
            farm=farm,
            name=f'Acre {i}',
            defaults={'size_acres': Decimal('1.00'), 'is_active': True},
        )

    crop, _ = Crop.objects.get_or_create(
        name='Barley',
        defaults={'default_bag_size_kg': Decimal('90.00')},
    )

    Season.objects.get_or_create(
        farm=farm,
        name='2027 Long Rains',
        defaults={
            'crop': crop,
            'cultivated_acres': Decimal('8.00'),
            'target_buyer': 'East African Maltings Limited (EAML)',
            'is_active': True,
        },
    )


class Command(BaseCommand):
    help = 'Seed initial farm, acres, crop, 2027 Long Rains season, and expense categories.'

    def handle(self, *args, **options):
        ensure_initial_data()
        self.stdout.write(self.style.SUCCESS('Initial farm structure seeded successfully.'))
