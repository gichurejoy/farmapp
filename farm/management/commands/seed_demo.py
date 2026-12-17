from datetime import date
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction

from farm.management.commands.seed_farm import ensure_initial_data
from farm.models import (
    Delivery, DeliveryBatch, DeliveryPayment, Expense, ExpenseCategory,
    FarmActivity, Field, Harvest, InputItem, InputUsage, Season,
)


class Command(BaseCommand):
    help = 'Populate illustrative demo data for Mau Narok 2027 Barley project.'

    def handle(self, *args, **options):
        ensure_initial_data()
        season = Season.objects.get(name='2027 Long Rains')

        if Expense.objects.filter(season=season).exists():
            self.stdout.write(self.style.WARNING('Demo data already exists for 2027 Long Rains. Skipping.'))
            return

        fields = list(Field.objects.filter(farm=season.farm, is_active=True).order_by('id'))
        cats = {c.name: c for c in ExpenseCategory.objects.all()}

        with transaction.atomic():
            # 1. Expenses (including inputs & labour/machinery)
            e_plough = Expense.objects.create(
                season=season, category=cats['Land preparation'], date=date(2027, 2, 5),
                description='Ploughing tractor hire', quantity=Decimal('8'), unit='acres',
                package_size=Decimal('1'), package_unit='ac', unit_price=Decimal('1500'),
                supplier='Mau Narok Tractor Services', amount_paid=Decimal('12000'),
            )
            e_harrow = Expense.objects.create(
                season=season, category=cats['Land preparation'], date=date(2027, 2, 8),
                description='Harrowing tractor hire', quantity=Decimal('8'), unit='acres',
                package_size=Decimal('1'), package_unit='ac', unit_price=Decimal('1000'),
                supplier='Mau Narok Tractor Services', amount_paid=Decimal('8000'),
            )
            Expense.objects.create(
                season=season, category=cats['Fertilisers'], date=date(2027, 2, 10),
                description='DAN fertiliser', quantity=Decimal('5'), unit='bags',
                package_size=Decimal('10'), package_unit='kg', unit_price=Decimal('1500'),
                supplier='AgroVet Narok', amount_paid=Decimal('7500'), add_to_inventory=True,
            )
            Expense.objects.create(
                season=season, category=cats['Fertilisers'], date=date(2027, 2, 11),
                description='DAP fertiliser', quantity=Decimal('4'), unit='bags',
                package_size=Decimal('50'), package_unit='kg', unit_price=Decimal('3800'),
                supplier='AgroVet Narok', amount_paid=Decimal('10000'), add_to_inventory=True,
            )
            Expense.objects.create(
                season=season, category=cats['Seeds'], date=date(2027, 2, 12),
                description='Barley seed', quantity=Decimal('2'), unit='bags',
                package_size=Decimal('50'), package_unit='kg', unit_price=Decimal('5500'),
                supplier='Kenya Seed Co.', amount_paid=Decimal('0'), add_to_inventory=True,
            )
            e_plant_labour = Expense.objects.create(
                season=season, category=cats['Labour'], date=date(2027, 2, 14),
                description='Planting labour (3 workers)', quantity=Decimal('1'), unit='units',
                package_size=Decimal('1'), package_unit='day', unit_price=Decimal('2400'),
                amount_paid=Decimal('2400'),
            )
            e_topdress_labour = Expense.objects.create(
                season=season, category=cats['Labour'], date=date(2027, 3, 20),
                description='Top-dressing labour (3 workers)', quantity=Decimal('1'), unit='units',
                package_size=Decimal('1'), package_unit='day', unit_price=Decimal('1200'),
                amount_paid=Decimal('1200'),
            )
            Expense.objects.create(
                season=season, category=cats['Herbicides'], date=date(2027, 4, 10),
                description='Broadleaf herbicide', quantity=Decimal('4'), unit='litres',
                package_size=Decimal('1'), package_unit='litres', unit_price=Decimal('1500'),
                supplier='AgroVet Narok', amount_paid=Decimal('6000'), add_to_inventory=True,
            )

            # 2. Input Items & Activities
            dan_item = InputItem.objects.get(season=season, name='DAN fertiliser')
            dap_item = InputItem.objects.get(season=season, name='DAP fertiliser')
            seed_item = InputItem.objects.get(season=season, name='Barley seed')
            herb_item = InputItem.objects.get(season=season, name='Broadleaf herbicide')

            act_plough = FarmActivity.objects.create(
                season=season, date=date(2027, 2, 5), activity_type='Ploughing',
                area_covered_acres=Decimal('8'), labour_or_machinery='Tractor hire',
                linked_expense=e_plough, cost_split_mode='EVEN', status='COMPLETED',
            )
            act_plough.fields.set(fields[:8])

            act_harrow = FarmActivity.objects.create(
                season=season, date=date(2027, 2, 8), activity_type='Harrowing',
                area_covered_acres=Decimal('8'), labour_or_machinery='Tractor hire',
                linked_expense=e_harrow, cost_split_mode='EVEN', status='COMPLETED',
            )
            act_harrow.fields.set(fields[:8])

            act_plant = FarmActivity.objects.create(
                season=season, field=fields[0], date=date(2027, 2, 14), activity_type='Planting',
                area_covered_acres=Decimal('1'), labour_or_machinery='3 workers',
                linked_expense=e_plant_labour, cost_split_mode='EVEN', status='COMPLETED',
            )
            act_plant.fields.set([fields[0]])
            InputUsage.objects.create(
                input_item=seed_item, date_used=date(2027, 2, 14),
                quantity_used=Decimal('80'), field=fields[0], activity=act_plant,
            )

            act_fert = FarmActivity.objects.create(
                season=season, date=date(2027, 3, 20), activity_type='Fertiliser application',
                area_covered_acres=Decimal('3'), labour_or_machinery='3 workers',
                linked_expense=e_topdress_labour, cost_split_mode='EVEN', status='COMPLETED',
            )
            act_fert.fields.set(fields[:3])
            InputUsage.objects.create(
                input_item=dap_item, date_used=date(2027, 3, 20),
                quantity_used=Decimal('75'), activity=act_fert,
            )
            InputUsage.objects.create(
                input_item=dan_item, date_used=date(2027, 3, 25),
                quantity_used=Decimal('30'), field=fields[0], notes='Top dressing Acre 1',
            )

            act_spray = FarmActivity.objects.create(
                season=season, field=fields[0], date=date(2027, 4, 10), activity_type='Spraying',
                area_covered_acres=Decimal('1'), labour_or_machinery='Knapsack sprayer',
                status='PLANNED',
            )
            act_spray.fields.set([fields[0]])
            InputUsage.objects.create(
                input_item=herb_item, date_used=date(2027, 4, 10),
                quantity_used=Decimal('1'), field=fields[0], activity=act_spray,
            )

            # 3. Harvests (per acre, including staged harvest on Acre 1)
            h1a = Harvest.objects.create(
                season=season, field=fields[0], date=date(2027, 7, 20),
                bags_harvested=Decimal('20'), bag_size_kg=Decimal('90'),
                moisture_percent=Decimal('13.5'), notes='First stage',
            )
            Harvest.objects.create(
                season=season, field=fields[0], date=date(2027, 7, 22),
                bags_harvested=Decimal('2'), bag_size_kg=Decimal('90'),
                moisture_percent=Decimal('13.2'), notes='Second stage',
            )
            Harvest.objects.create(
                season=season, field=fields[1], date=date(2027, 7, 20),
                bags_harvested=Decimal('18'), bag_size_kg=Decimal('90'),
                moisture_percent=Decimal('13.8'),
            )
            Harvest.objects.create(
                season=season, field=fields[2], date=date(2027, 7, 21),
                bags_harvested=Decimal('22'), bag_size_kg=Decimal('90'),
                moisture_percent=Decimal('13.4'),
            )

            # 4. EAML Delivery & Payment Instalment
            delivery = Delivery.objects.create(
                season=season, delivery_date=date(2027, 7, 25),
                reference_number='EAML-0001', bags_delivered=Decimal('20'),
                total_kg_delivered=Decimal('1800'), kg_accepted=Decimal('1755'),
                rejection_reason='Moisture above 13.5%', price_per_kg=Decimal('55'),
            )
            DeliveryBatch.objects.create(
                delivery=delivery, harvest=h1a,
                bags_allocated=Decimal('20'), kg_allocated=Decimal('1800'),
            )
            DeliveryPayment.objects.create(
                delivery=delivery, payment_date=date(2027, 7, 28),
                amount=Decimal('60000'), reference='EFT-2027-01',
                notes='First EAML instalment',
            )

        self.stdout.write(self.style.SUCCESS('Illustrative demo data loaded successfully.'))
