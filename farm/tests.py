from datetime import date
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .management.commands.seed_farm import ensure_initial_data
from .models import (
    Delivery, DeliveryBatch, Expense, ExpenseCategory,
    FarmActivity, Field, Harvest, InputItem, InputUsage, Season,
)
from .services import get_dashboard_summary


class FarmCalculationsAndViewsTests(TestCase):
    def setUp(self):
        ensure_initial_data()
        self.user = User.objects.create_user(username='farmer', password='password123')
        self.client.force_login(self.user)
        self.season = Season.objects.get(name='2027 Long Rains')
        self.fields = list(Field.objects.filter(farm=self.season.farm).order_by('id'))
        self.fert_cat = ExpenseCategory.objects.get(name='Fertilisers')
        self.seed_cat = ExpenseCategory.objects.get(name='Seeds')

    def test_expense_and_inventory_calculations(self):
        dan = Expense.objects.create(
            season=self.season,
            category=self.fert_cat,
            date=date(2027, 2, 10),
            description='DAN fertiliser',
            quantity=Decimal('5'),
            unit='bags',
            package_size=Decimal('10'),
            package_unit='kg',
            unit_price=Decimal('1500'),
            add_to_inventory=True,
        )
        dap = Expense.objects.create(
            season=self.season,
            category=self.fert_cat,
            date=date(2027, 2, 11),
            description='DAP fertiliser',
            quantity=Decimal('4'),
            unit='bags',
            package_size=Decimal('50'),
            package_unit='kg',
            unit_price=Decimal('3800'),
            add_to_inventory=True,
        )
        seed = Expense.objects.create(
            season=self.season,
            category=self.seed_cat,
            date=date(2027, 2, 12),
            description='Barley seed',
            quantity=Decimal('2'),
            unit='bags',
            package_size=Decimal('50'),
            package_unit='kg',
            unit_price=Decimal('5500'),
            add_to_inventory=True,
        )

        self.assertEqual(dan.total_quantity, Decimal('50.00'))
        self.assertEqual(dan.total_amount, Decimal('7500.00'))
        self.assertEqual(dap.total_quantity, Decimal('200.00'))
        self.assertEqual(dap.total_amount, Decimal('15200.00'))
        self.assertEqual(seed.total_quantity, Decimal('100.00'))
        self.assertEqual(seed.total_amount, Decimal('11000.00'))

        # Record usage
        dan_item = InputItem.objects.get(season=self.season, name='DAN fertiliser')
        dap_item = InputItem.objects.get(season=self.season, name='DAP fertiliser')
        seed_item = InputItem.objects.get(season=self.season, name='Barley seed')

        InputUsage.objects.create(input_item=dan_item, date_used=date(2027, 3, 1), quantity_used=Decimal('30'), field=self.fields[0])
        InputUsage.objects.create(input_item=dap_item, date_used=date(2027, 3, 1), quantity_used=Decimal('150'), field=self.fields[0])
        InputUsage.objects.create(input_item=seed_item, date_used=date(2027, 3, 1), quantity_used=Decimal('80'), field=self.fields[0])

        self.assertEqual(dan_item.remaining_stock, Decimal('20.00'))
        self.assertEqual(dap_item.remaining_stock, Decimal('50.00'))
        self.assertEqual(seed_item.remaining_stock, Decimal('20.00'))

    def test_harvest_deliveries_and_dashboard_aggregation(self):
        # Expenses = 33,700
        Expense.objects.create(
            season=self.season, category=self.fert_cat, date=date(2027, 2, 10),
            description='DAN', quantity=Decimal('5'), unit='bags', package_size=Decimal('10'),
            unit_price=Decimal('1500'), add_to_inventory=True,
        )
        Expense.objects.create(
            season=self.season, category=self.fert_cat, date=date(2027, 2, 11),
            description='DAP', quantity=Decimal('4'), unit='bags', package_size=Decimal('50'),
            unit_price=Decimal('3800'), add_to_inventory=True,
        )
        Expense.objects.create(
            season=self.season, category=self.seed_cat, date=date(2027, 2, 12),
            description='Barley seed', quantity=Decimal('2'), unit='bags', package_size=Decimal('50'),
            unit_price=Decimal('5500'), add_to_inventory=True,
        )

        # Staged harvests on Acre 1, plus Acre 2 & Acre 3
        h1a = Harvest.objects.create(season=self.season, field=self.fields[0], date=date(2027, 7, 20), bags_harvested=Decimal('20'), bag_size_kg=Decimal('90'))
        h1b = Harvest.objects.create(season=self.season, field=self.fields[0], date=date(2027, 7, 22), bags_harvested=Decimal('2'), bag_size_kg=Decimal('90'))
        h2 = Harvest.objects.create(season=self.season, field=self.fields[1], date=date(2027, 7, 20), bags_harvested=Decimal('18'), bag_size_kg=Decimal('90'))
        h3 = Harvest.objects.create(season=self.season, field=self.fields[2], date=date(2027, 7, 21), bags_harvested=Decimal('22'), bag_size_kg=Decimal('90'))

        self.assertEqual(h1a.total_kg, Decimal('1800.00'))
        self.assertEqual(h1b.total_kg, Decimal('180.00'))
        self.assertEqual(h2.total_kg, Decimal('1620.00'))
        self.assertEqual(h3.total_kg, Decimal('1980.00'))

        # Multi-batch delivery
        delivery = Delivery.objects.create(
            season=self.season,
            delivery_date=date(2027, 7, 25),
            reference_number='EAML-001',
            bags_delivered=Decimal('55'),
            total_kg_delivered=Decimal('5000'),
            kg_accepted=Decimal('4800'),
            rejection_reason='High moisture',
            price_per_kg=Decimal('55'),
            amount_paid=Decimal('200000'),
        )
        DeliveryBatch.objects.create(delivery=delivery, harvest=h1a, bags_allocated=Decimal('20'), kg_allocated=Decimal('1800'))
        DeliveryBatch.objects.create(delivery=delivery, harvest=h2, bags_allocated=Decimal('18'), kg_allocated=Decimal('1620'))
        DeliveryBatch.objects.create(delivery=delivery, harvest=h3, bags_allocated=Decimal('17'), kg_allocated=Decimal('1580'))

        self.assertEqual(delivery.kg_rejected, Decimal('200.00'))
        self.assertEqual(delivery.gross_sales_amount, Decimal('264000.00'))
        self.assertEqual(delivery.outstanding_balance, Decimal('64000.00'))

        summary = get_dashboard_summary(self.season)
        self.assertEqual(summary['total_expenses'], Decimal('33700.00'))
        self.assertEqual(summary['total_kg_harvested'], Decimal('5580.00'))
        self.assertEqual(summary['total_90kg_bags'], Decimal('62.00'))
        self.assertEqual(summary['total_kg_delivered'], Decimal('5000.00'))
        self.assertEqual(summary['total_kg_accepted'], Decimal('4800.00'))
        self.assertEqual(summary['total_revenue'], Decimal('264000.00'))
        self.assertEqual(summary['outstanding_payments'], Decimal('64000.00'))
        self.assertEqual(summary['actual_profit'], Decimal('230300.00'))

    def test_all_pages_render_and_exports_work(self):
        FarmActivity.objects.create(
            season=self.season, field=self.fields[0], date=date(2027, 2, 1),
            activity_type='Ploughing', area_covered_acres=Decimal('8'), cost=Decimal('12000'), status='COMPLETED',
        )
        urls = [
            'dashboard', 'expense_list', 'expense_batch_add',
            'inputs_list', 'activity_list', 'harvest_list',
            'delivery_list', 'delivery_add', 'reports', 'settings_page',
            'export_xlsx', 'export_csv',
        ]
        for name in urls:
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 200, f"Failed on {name}")

    def test_activity_inputs_report_tabs_and_backup_restore(self):
        # Create an input and an activity using it
        seed_item = InputItem.objects.create(season=self.season, name='Barley seed', unit='kg')
        act = FarmActivity.objects.create(
            season=self.season, field=self.fields[0], date=date(2027, 2, 14),
            activity_type='Planting', area_covered_acres=Decimal('1'),
            labour_or_machinery='3 workers', cost=Decimal('2400'), status='COMPLETED',
        )
        InputUsage.objects.create(
            input_item=seed_item, date_used=date(2027, 2, 14),
            quantity_used=Decimal('10'), field=self.fields[0], activity=act,
        )
        self.assertEqual(act.inputs_used_summary, 'Barley seed 10 kg')

        act_resp = self.client.get(reverse('activity_list'), {'q': 'Barley'})
        self.assertEqual(act_resp.status_code, 200)
        self.assertContains(act_resp, 'Barley seed 10 kg')

        # Test all report tabs
        for tab in ['profitability', 'expenses', 'harvest', 'sales', 'compare', 'whatif']:
            r = self.client.get(reverse('reports'), {'tab': tab})
            self.assertEqual(r.status_code, 200, f"Failed on report tab {tab}")

        # Export Excel and restore it
        Expense.objects.create(
            season=self.season, category=self.fert_cat, date=date(2027, 2, 10),
            description='DAN', quantity=Decimal('5'), unit='bags', package_size=Decimal('10'),
            unit_price=Decimal('1500'), add_to_inventory=True,
        )
        xlsx_resp = self.client.get(reverse('export_xlsx'))
        self.assertEqual(xlsx_resp.status_code, 200)

        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile
        upload = SimpleUploadedFile('backup.xlsx', xlsx_resp.content, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        restore_resp = self.client.post(reverse('settings_page'), {'action': 'restore_xlsx', 'backup_file': upload})
        self.assertEqual(restore_resp.status_code, 302)
        self.assertEqual(Expense.objects.filter(season=self.season).count(), 1)
        self.assertEqual(FarmActivity.objects.filter(season=self.season).count(), 1)

    def test_all_eight_rules_and_illustrative_data(self):
        from django.core.exceptions import ValidationError
        from .models import DeliveryPayment

        # Rule 1: Expense status derived from amount_paid
        e_unpaid = Expense.objects.create(
            season=self.season, category=self.fert_cat, date=date(2027, 2, 10),
            description='DAN fertiliser', quantity=Decimal('5'), unit='bags',
            package_size=Decimal('10'), unit_price=Decimal('1500'),
            amount_paid=Decimal('0'), add_to_inventory=True,
        )
        self.assertEqual(e_unpaid.total_amount, Decimal('7500.00'))
        self.assertEqual(e_unpaid.total_quantity, Decimal('50.00'))
        self.assertEqual(e_unpaid.payment_status, 'UNPAID')

        e_partial = Expense.objects.create(
            season=self.season, category=self.fert_cat, date=date(2027, 2, 11),
            description='DAP fertiliser', quantity=Decimal('4'), unit='bags',
            package_size=Decimal('50'), unit_price=Decimal('3800'),
            amount_paid=Decimal('10000'), add_to_inventory=True,
        )
        self.assertEqual(e_partial.total_amount, Decimal('15200.00'))
        self.assertEqual(e_partial.total_quantity, Decimal('200.00'))
        self.assertEqual(e_partial.payment_status, 'PARTIAL')

        # Rule 3: Block input usage above available stock
        dap_item = InputItem.objects.get(season=self.season, name='DAP fertiliser')
        with self.assertRaises(ValidationError):
            bad_usage = InputUsage(
                input_item=dap_item, date_used=date(2027, 3, 20),
                quantity_used=Decimal('250'), field=self.fields[0],
            )
            bad_usage.full_clean()

        # Valid usage (75 kg) -> remaining 125 kg
        InputUsage.objects.create(
            input_item=dap_item, date_used=date(2027, 3, 20),
            quantity_used=Decimal('75'), field=self.fields[0],
        )
        self.assertEqual(dap_item.remaining_stock, Decimal('125.00'))

        # Rule 2 & 8: Deleting DAP expense is blocked because stock is used
        del_resp = self.client.post(reverse('expense_delete', args=[e_partial.pk]), follow=True)
        self.assertTrue(Expense.objects.filter(pk=e_partial.pk).exists())
        self.assertContains(del_resp, 'already been used')

        # Rule 4: Activity linked to expense (1,200 over 3 acres = 400 each)
        labour_cat = ExpenseCategory.objects.get(name='Labour')
        labour_exp = Expense.objects.create(
            season=self.season, category=labour_cat, date=date(2027, 3, 20),
            description='Labour, 3 workers', quantity=Decimal('1'), unit='units',
            package_size=Decimal('1'), unit_price=Decimal('1200'), amount_paid=Decimal('1200'),
        )
        act = FarmActivity.objects.create(
            season=self.season, date=date(2027, 3, 20),
            activity_type='Fertiliser application', linked_expense=labour_exp,
            cost_split_mode='EVEN', status='COMPLETED',
        )
        act.fields.set(self.fields[:3])
        self.assertEqual(act.effective_cost, Decimal('1200.00'))
        breakdown = act.per_acre_breakdown
        self.assertEqual(len(breakdown), 3)
        self.assertEqual(breakdown[0][1], Decimal('400.00'))

        # Rule 8: Deleting labour_exp is blocked while linked to activity
        self.client.post(reverse('expense_delete', args=[labour_exp.pk]))
        self.assertTrue(Expense.objects.filter(pk=labour_exp.pk).exists())

        # Rule 5, 6, 7: Harvest (with moisture), Delivery (1,800 delivered, 1,755 accepted @ 55 = 96,525), Payment instalments, Grain on hand
        h1 = Harvest.objects.create(
            season=self.season, field=self.fields[0], date=date(2027, 7, 20),
            bags_harvested=Decimal('20'), bag_size_kg=Decimal('90'), moisture_percent=Decimal('13.5'),
        )
        h2 = Harvest.objects.create(
            season=self.season, field=self.fields[1], date=date(2027, 7, 20),
            bags_harvested=Decimal('18'), bag_size_kg=Decimal('90'),
        )
        h3 = Harvest.objects.create(
            season=self.season, field=self.fields[2], date=date(2027, 7, 21),
            bags_harvested=Decimal('22'), bag_size_kg=Decimal('90'),
        )
        self.assertEqual(h1.total_kg, Decimal('1800.00'))
        self.assertEqual(h2.total_kg, Decimal('1620.00'))
        self.assertEqual(h3.total_kg, Decimal('1980.00'))

        delivery = Delivery.objects.create(
            season=self.season, delivery_date=date(2027, 7, 25),
            reference_number='EAML-0001', bags_delivered=Decimal('20'),
            total_kg_delivered=Decimal('1800'), kg_accepted=Decimal('1755'),
            rejection_reason='Moisture', price_per_kg=Decimal('55'),
        )
        DeliveryBatch.objects.create(delivery=delivery, harvest=h1, bags_allocated=Decimal('20'), kg_allocated=Decimal('1800'))
        DeliveryPayment.objects.create(delivery=delivery, payment_date=date(2027, 7, 28), amount=Decimal('60000'), reference='EFT-1')
        delivery.refresh_from_db()

        self.assertEqual(delivery.kg_rejected, Decimal('45.00'))
        self.assertEqual(delivery.gross_sales_amount, Decimal('96525.00'))
        self.assertEqual(delivery.amount_paid, Decimal('60000.00'))
        self.assertEqual(delivery.outstanding_balance, Decimal('36525.00'))

        summary = get_dashboard_summary(self.season)
        # Total harvested = 1800 + 1620 + 1980 = 5400; delivered = 1800 -> grain on hand = 3600
        self.assertEqual(summary['grain_on_hand_kg'], Decimal('3600.00'))

        # Rule 8: Deleting h1 is blocked because it's linked to delivery
        self.client.post(reverse('harvest_delete', args=[h1.pk]))
        self.assertTrue(Harvest.objects.filter(pk=h1.pk).exists())

    def test_payments_calendar_usage_edit_and_viewer_role(self):
        from django.contrib.auth.models import Group

        # Unpaid expense + old unpaid delivery (> 30 days ago)
        Expense.objects.create(
            season=self.season, category=self.seed_cat, date=date(2027, 2, 12),
            description='Barley seed', quantity=Decimal('2'), unit='bags',
            package_size=Decimal('50'), unit_price=Decimal('5500'),
            amount_paid=Decimal('0'), add_to_inventory=True,
        )
        Delivery.objects.create(
            season=self.season, delivery_date=date(2020, 1, 1),
            reference_number='EAML-OLD', bags_delivered=Decimal('10'),
            total_kg_delivered=Decimal('900'), kg_accepted=Decimal('900'),
            price_per_kg=Decimal('55'),
        )
        pmt_resp = self.client.get(reverse('payments_overview'))
        self.assertEqual(pmt_resp.status_code, 200)
        self.assertContains(pmt_resp, 'Barley seed')
        self.assertContains(pmt_resp, 'Overdue')

        # Activity calendar
        FarmActivity.objects.create(
            season=self.season, field=self.fields[0], date=date(2027, 3, 10),
            activity_type='Weeding', status='COMPLETED',
        )
        cal_resp = self.client.get(reverse('activity_calendar'), {'year': 2027, 'month': 3})
        self.assertEqual(cal_resp.status_code, 200)
        self.assertContains(cal_resp, 'Weeding')

        # In-place InputUsage edit
        seed_item = InputItem.objects.get(season=self.season, name='Barley seed')
        usage = InputUsage.objects.create(
            input_item=seed_item, date_used=date(2027, 3, 1),
            quantity_used=Decimal('20'), field=self.fields[0],
        )
        edit_resp = self.client.post(reverse('input_usage_edit', args=[usage.pk]), {
            'input_item': seed_item.id,
            'date_used': '2027-03-01',
            'quantity_used': '35',
            'field': self.fields[0].id,
        })
        self.assertEqual(edit_resp.status_code, 302)
        usage.refresh_from_db()
        self.assertEqual(usage.quantity_used, Decimal('35.00'))

        # View-only family user
        viewer_group, _ = Group.objects.get_or_create(name='Viewer')
        viewer = User.objects.create_user(username='family_viewer', password='password123')
        viewer.groups.add(viewer_group)
        self.client.force_login(viewer)

        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
        self.assertEqual(self.client.get(reverse('payments_overview')).status_code, 200)
        self.assertEqual(self.client.get(reverse('activity_calendar')).status_code, 200)
        self.assertEqual(self.client.get(reverse('expense_batch_add')).status_code, 403)
        self.assertEqual(self.client.post(reverse('input_usage_delete', args=[usage.pk])).status_code, 403)
