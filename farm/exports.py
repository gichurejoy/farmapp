import csv
from io import BytesIO
from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment


from .models import (
    Delivery, Expense, ExpenseCategory, FarmActivity, Field,
    Harvest, InputItem, InputPurchase,
)


HEADER_FILL = PatternFill(start_color='15803D', end_color='15803D', fill_type='solid')
HEADER_FONT = Font(color='FFFFFF', bold=True)


def export_expenses_csv(expenses, season_name: str) -> HttpResponse:
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="expenses_{season_name.replace(" ", "_")}.csv"'
    writer = csv.writer(response)
    writer.writerow([
        'Date', 'Description', 'Category', 'Acre/Field', 'Quantity', 'Unit',
        'Package Size', 'Package Unit', 'Total Qty', 'Unit Price (KES)',
        'Total Amount (KES)', 'Supplier', 'Payment Status', 'Amount Paid', 'Notes',
    ])
    for e in expenses:
        writer.writerow([
            e.date.isoformat(), e.description, e.category.name,
            e.field.name if e.field else 'Whole Farm',
            e.quantity, e.unit, e.package_size, e.package_unit,
            e.total_quantity, e.unit_price, e.total_amount,
            e.supplier, e.get_payment_status_display(), e.amount_paid, e.notes,
        ])
    return response


def export_full_workbook_xlsx(season, summary, expenses, inputs, activities, harvests, deliveries) -> HttpResponse:
    wb = Workbook()

    # 1. Summary Sheet
    ws_sum = wb.active
    ws_sum.title = 'Summary'
    ws_sum.append(['Mau Narok Farm - Financial & Production Summary'])
    ws_sum['A1'].font = Font(size=14, bold=True, color='15803D')
    ws_sum.append(['Season', season.name, 'Crop', season.crop.name])
    ws_sum.append(['Farm Size (acres)', float(summary['farm_size']), 'Cultivated (acres)', float(summary['cultivated_area'])])
    ws_sum.append([])
    summary_rows = [
        ('Total Expenses (KES)', float(summary['total_expenses'])),
        ('Unpaid Expenses (KES)', float(summary['expenses_unpaid'])),
        ('Total Harvested (kg)', float(summary['total_kg_harvested'])),
        ('Total 90kg Bags', float(summary['total_90kg_bags'])),
        ('Average Yield (kg/acre)', float(summary['avg_yield_per_acre_kg'])),
        ('Delivered to EAML (kg)', float(summary['total_kg_delivered'])),
        ('Accepted by EAML (kg)', float(summary['total_kg_accepted'])),
        ('Rejected (kg)', float(summary['total_kg_rejected'])),
        ('Total Revenue (KES)', float(summary['total_revenue'])),
        ('Payments Received (KES)', float(summary['total_payments_received'])),
        ('Outstanding Payments (KES)', float(summary['outstanding_payments'])),
        ('Actual Profit / Loss (KES)', float(summary['actual_profit'])),
        ('Cost per Acre (KES)', float(summary['cost_per_acre'])),
        ('Revenue per Acre (KES)', float(summary['revenue_per_acre'])),
        ('Profit per Acre (KES)', float(summary['profit_per_acre'])),
    ]
    for label, val in summary_rows:
        ws_sum.append([label, val])

    # 2. Expenses Sheet
    ws_exp = wb.create_sheet('Expenses')
    exp_headers = [
        'Date', 'Description', 'Category', 'Acre/Field', 'Qty', 'Unit',
        'Pkg Size', 'Total Qty', 'Unit Price', 'Total Amount', 'Supplier', 'Status', 'Paid', 'Notes',
    ]
    ws_exp.append(exp_headers)
    _style_header_row(ws_exp)
    for e in expenses:
        ws_exp.append([
            e.date.isoformat(), e.description, e.category.name,
            e.field.name if e.field else 'Whole Farm',
            float(e.quantity), e.unit, float(e.package_size), float(e.total_quantity),
            float(e.unit_price), float(e.total_amount), e.supplier,
            e.get_payment_status_display(), float(e.amount_paid), e.notes,
        ])

    # 3. Inputs Sheet
    ws_inp = wb.create_sheet('Inputs Inventory')
    ws_inp.append(['Input Name', 'Category', 'Unit', 'Purchased', 'Used', 'Remaining'])
    _style_header_row(ws_inp)
    for item in inputs:
        ws_inp.append([
            item.name,
            item.category.name if item.category else '',
            item.unit,
            float(item.total_purchased),
            float(item.total_used),
            float(item.remaining_stock),
        ])

    # 4. Farm Activities Sheet
    ws_act = wb.create_sheet('Farm Activities')
    ws_act.append(['Date', 'Activity', 'Acre/Field', 'Area (ac)', 'Labour or Machinery', 'Cost (KES)', 'Status', 'Notes'])
    _style_header_row(ws_act)
    for a in activities:
        ws_act.append([
            a.date.isoformat(), a.activity_type,
            a.field.name if a.field else 'All Acres',
            float(a.area_covered_acres) if a.area_covered_acres is not None else '',
            a.labour_or_machinery, float(a.cost), a.get_status_display(), a.notes,
        ])

    # 5. Harvests Sheet
    ws_har = wb.create_sheet('Harvests')
    ws_har.append(['Date', 'Acre/Field', 'Bags Harvested', 'Bag Size (kg)', 'Total KG', 'Notes'])
    _style_header_row(ws_har)
    for h in harvests:
        ws_har.append([
            h.date.isoformat(), h.field.name, float(h.bags_harvested),
            float(h.bag_size_kg), float(h.total_kg), h.notes,
        ])

    # 5. EAML Deliveries Sheet
    ws_del = wb.create_sheet('EAML Deliveries')
    ws_del.append([
        'Delivery Date', 'Reference', 'Batches/Acres', 'Bags', 'Delivered (kg)',
        'Accepted (kg)', 'Rejected (kg)', 'Rejection Reason', 'Price/kg',
        'Gross Sales (KES)', 'Amount Paid (KES)', 'Outstanding (KES)',
    ])
    _style_header_row(ws_del)
    for d in deliveries:
        ws_del.append([
            d.delivery_date.isoformat(), d.reference_number, d.batches_summary,
            float(d.bags_delivered), float(d.total_kg_delivered),
            float(d.kg_accepted), float(d.kg_rejected), d.rejection_reason,
            float(d.price_per_kg), float(d.gross_sales_amount),
            float(d.amount_paid), float(d.outstanding_balance),
        ])

    for ws in wb.worksheets:
        for col in ws.columns:
            max_len = max((len(str(c.value or '')) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 36)

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    response = HttpResponse(
        output.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename="mau_narok_farm_{season.name.replace(" ", "_")}.xlsx"'
    return response


def _style_header_row(ws):
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal='left')


def restore_workbook_xlsx(season, file_obj) -> dict:
    from datetime import date as dt_date
    from decimal import Decimal
    from django.db import transaction
    from openpyxl import load_workbook

    wb = load_workbook(file_obj, data_only=True)
    fields_by_name = {f.name.lower(): f for f in Field.objects.filter(farm=season.farm)}
    cats_by_name = {c.name.lower(): c for c in ExpenseCategory.objects.all()}
    default_cat = ExpenseCategory.objects.filter(name='Other expenses').first() or ExpenseCategory.objects.first()

    status_map = {'Paid': 'PAID', 'Partially Paid': 'PARTIAL', 'Unpaid': 'UNPAID'}
    act_status_map = {'Planned': 'PLANNED', 'In Progress': 'IN_PROGRESS', 'Completed': 'COMPLETED'}

    counts = {'expenses': 0, 'activities': 0, 'harvests': 0, 'deliveries': 0}

    with transaction.atomic():
        # Clear current season records before restoring
        Delivery.objects.filter(season=season).delete()
        Harvest.objects.filter(season=season).delete()
        FarmActivity.objects.filter(season=season).delete()
        Expense.objects.filter(season=season).delete()
        InputItem.objects.filter(season=season).delete()

        if 'Expenses' in wb.sheetnames:
            ws = wb['Expenses']
            for row in ws.iter_rows(min_row=2, values_only=True):
                if not row or not row[0] or not row[1]:
                    continue
                row_date = dt_date.fromisoformat(str(row[0])[:10])
                desc = str(row[1])
                cat_name = str(row[2] or '').lower()
                cat = cats_by_name.get(cat_name, default_cat)
                fld_name = str(row[3] or '').lower()
                fld = fields_by_name.get(fld_name)
                qty = Decimal(str(row[4] or '1'))
                unit = str(row[5] or 'units')
                pkg = Decimal(str(row[6] or '1'))
                price = Decimal(str(row[8] or '0'))
                supplier = str(row[10] or '')
                p_status = status_map.get(str(row[11] or 'Paid'), 'PAID')
                paid = Decimal(str(row[12] or '0'))
                notes = str(row[13] or '')
                Expense.objects.create(
                    season=season, date=row_date, description=desc, category=cat,
                    field=fld, quantity=qty, unit=unit, package_size=pkg,
                    unit_price=price, supplier=supplier, payment_status=p_status,
                    amount_paid=paid, add_to_inventory=cat.is_input_category, notes=notes,
                )
                counts['expenses'] += 1

        if 'Farm Activities' in wb.sheetnames:
            ws = wb['Farm Activities']
            for row in ws.iter_rows(min_row=2, values_only=True):
                if not row or not row[0] or not row[1]:
                    continue
                row_date = dt_date.fromisoformat(str(row[0])[:10])
                fld = fields_by_name.get(str(row[2] or '').lower())
                area = Decimal(str(row[3])) if row[3] not in (None, '') else None
                FarmActivity.objects.create(
                    season=season, date=row_date, activity_type=str(row[1]),
                    field=fld, area_covered_acres=area,
                    labour_or_machinery=str(row[4] or ''),
                    cost=Decimal(str(row[5] or '0')),
                    status=act_status_map.get(str(row[6] or 'Completed'), 'COMPLETED'),
                    notes=str(row[7] or ''),
                )
                counts['activities'] += 1

        if 'Harvests' in wb.sheetnames:
            ws = wb['Harvests']
            for row in ws.iter_rows(min_row=2, values_only=True):
                if not row or not row[0] or not row[1]:
                    continue
                fld = fields_by_name.get(str(row[1]).lower())
                if not fld:
                    continue
                Harvest.objects.create(
                    season=season,
                    date=dt_date.fromisoformat(str(row[0])[:10]),
                    field=fld,
                    bags_harvested=Decimal(str(row[2] or '0')),
                    bag_size_kg=Decimal(str(row[3] or '90')),
                    notes=str(row[5] or ''),
                )
                counts['harvests'] += 1

        if 'EAML Deliveries' in wb.sheetnames:
            ws = wb['EAML Deliveries']
            for row in ws.iter_rows(min_row=2, values_only=True):
                if not row or not row[0]:
                    continue
                Delivery.objects.create(
                    season=season,
                    delivery_date=dt_date.fromisoformat(str(row[0])[:10]),
                    reference_number=str(row[1] or ''),
                    bags_delivered=Decimal(str(row[3] or '0')),
                    total_kg_delivered=Decimal(str(row[4] or '0')),
                    kg_accepted=Decimal(str(row[5] or '0')),
                    rejection_reason=str(row[7] or ''),
                    price_per_kg=Decimal(str(row[8] or '0')),
                    amount_paid=Decimal(str(row[10] or '0')),
                )
                counts['deliveries'] += 1

    return counts
