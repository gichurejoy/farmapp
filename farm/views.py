import calendar
from decimal import Decimal, InvalidOperation
from datetime import date
from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group, User
from django.db import transaction
from django.db.models import Sum, Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .exports import export_expenses_csv, export_full_workbook_xlsx, restore_workbook_xlsx
from .forms import (
    CropForm, DeliveryForm, DeliveryPaymentForm, ExpenseForm, FarmActivityForm, FarmForm,
    FieldForm, HarvestForm, InputItemForm, InputPurchaseForm, InputUsageForm,
    SeasonForm,
)
from .models import (
    BackupLog, Crop, Delivery, DeliveryBatch, DeliveryPayment, Expense, ExpenseCategory,
    FarmActivity, Field, Harvest, InputItem, InputPurchase, InputUsage, Season,
    quantize_2,
)
from .services import get_active_season, get_dashboard_summary


def is_viewer_user(user) -> bool:
    return not user.is_superuser and user.groups.filter(name='Viewer').exists()


def editor_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if is_viewer_user(request.user):
            return HttpResponseForbidden('View-only account: editing or deleting records is not permitted.')
        return view_func(request, *args, **kwargs)
    return _wrapped


@login_required
@require_POST
def switch_season(request):
    season_id = request.POST.get('season_id')
    if season_id and Season.objects.filter(id=season_id).exists():
        request.session['active_season_id'] = int(season_id)
    return redirect(request.META.get('HTTP_REFERER') or 'dashboard')


@login_required
def dashboard(request):
    season = get_active_season(request)
    summary = get_dashboard_summary(season)
    return render(request, 'farm/dashboard.html', {
        'season': season,
        'summary': summary,
    })


# ---------------- EXPENSES ----------------

@login_required
def expense_list(request):
    season = get_active_season(request)
    expenses = Expense.objects.filter(season=season).select_related('category', 'field')

    q = request.GET.get('q', '').strip()
    cat_id = request.GET.get('category', '').strip()
    field_id = request.GET.get('field', '').strip()
    status = request.GET.get('status', '').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()

    if q:
        expenses = expenses.filter(Q(description__icontains=q) | Q(supplier__icontains=q) | Q(notes__icontains=q))
    if cat_id:
        expenses = expenses.filter(category_id=cat_id)
    if field_id:
        expenses = expenses.filter(field_id=field_id)
    if status:
        expenses = expenses.filter(payment_status=status)
    if date_from:
        expenses = expenses.filter(date__gte=date_from)
    if date_to:
        expenses = expenses.filter(date__lte=date_to)

    totals = expenses.aggregate(total=Sum('total_amount'), paid=Sum('amount_paid'))
    total_amount = quantize_2(totals['total'] or Decimal('0.00'))
    total_paid = quantize_2(totals['paid'] or Decimal('0.00'))

    return render(request, 'farm/expenses/list.html', {
        'season': season,
        'expenses': expenses,
        'categories': ExpenseCategory.objects.all(),
        'fields': Field.objects.filter(farm=season.farm, is_active=True),
        'total_amount': total_amount,
        'total_paid': total_paid,
        'total_unpaid': quantize_2(total_amount - total_paid),
        'filters': {
            'q': q, 'category': cat_id, 'field': field_id,
            'status': status, 'date_from': date_from, 'date_to': date_to,
        },
    })


@login_required
@editor_required
def expense_batch_add(request):
    season = get_active_season(request)
    categories = ExpenseCategory.objects.all()
    fields = Field.objects.filter(farm=season.farm, is_active=True)
    stock_items = InputItem.objects.filter(season=season)

    if request.method == 'POST':
        dates = request.POST.getlist('date')
        descriptions = request.POST.getlist('description')
        cat_ids = request.POST.getlist('category')
        field_ids = request.POST.getlist('field')
        quantities = request.POST.getlist('quantity')
        units = request.POST.getlist('unit')
        pkg_sizes = request.POST.getlist('package_size')
        pkg_units = request.POST.getlist('package_unit')
        unit_prices = request.POST.getlist('unit_price')
        suppliers = request.POST.getlist('supplier')
        amounts_paid = request.POST.getlist('amount_paid')
        stock_item_ids = request.POST.getlist('stock_item')
        add_inv_flags = request.POST.getlist('add_to_inventory_row')

        created_count = 0
        errors = []

        with transaction.atomic():
            for idx in range(len(descriptions)):
                desc = (descriptions[idx] or '').strip()
                if not desc:
                    continue
                try:
                    qty = Decimal(quantities[idx] or '0')
                    pkg = Decimal(pkg_sizes[idx] or '1')
                    price = Decimal(unit_prices[idx] or '0')
                    paid_raw = amounts_paid[idx] if idx < len(amounts_paid) else ''
                    paid = Decimal(paid_raw) if str(paid_raw).strip() != '' else Decimal('0.00')
                    if qty <= 0 or pkg <= 0 or price < 0:
                        raise ValueError('Quantity and package size must be > 0, price >= 0.')
                    total_amt = quantize_2(qty * price)
                    if paid < 0 or paid > total_amt:
                        raise ValueError(f'Amount paid ({paid}) must be between 0 and total cost ({total_amt}).')

                    row_date = dates[idx] or date.today().isoformat()
                    cat = ExpenseCategory.objects.get(id=cat_ids[idx])
                    fld_id = field_ids[idx] if idx < len(field_ids) and field_ids[idx] else None
                    stk_id = stock_item_ids[idx] if idx < len(stock_item_ids) and stock_item_ids[idx] else None
                    add_inv = str(idx) in add_inv_flags

                    Expense.objects.create(
                        season=season,
                        date=row_date,
                        description=desc,
                        category=cat,
                        field_id=fld_id,
                        quantity=qty,
                        unit=units[idx] or 'bags',
                        package_size=pkg,
                        package_unit=pkg_units[idx] if idx < len(pkg_units) else 'kg',
                        unit_price=price,
                        supplier=suppliers[idx] if idx < len(suppliers) else '',
                        amount_paid=paid,
                        add_to_inventory=add_inv,
                        stock_item_id=stk_id,
                    )
                    created_count += 1
                except (InvalidOperation, ValueError, ExpenseCategory.DoesNotExist) as exc:
                    errors.append(f"Row {idx + 1} ({desc}): {exc}")

        if errors:
            for err in errors:
                messages.error(request, err)
        if created_count:
            messages.success(request, f"Saved {created_count} expense record(s).")
            if not errors:
                return redirect('expense_list')

    return render(request, 'farm/expenses/batch_add.html', {
        'season': season,
        'categories': categories,
        'fields': fields,
        'stock_items': stock_items,
        'today': date.today().isoformat(),
        'unit_choices': Expense.UNIT_CHOICES,
    })


@login_required
@editor_required
def expense_edit(request, pk):
    season = get_active_season(request)
    expense = get_object_or_404(Expense, pk=pk, season=season)
    if request.method == 'POST':
        form = ExpenseForm(request.POST, request.FILES, instance=expense, season=season)
        if form.is_valid():
            form.save()
            messages.success(request, 'Expense updated.')
            return redirect('expense_list')
    else:
        form = ExpenseForm(instance=expense, season=season)
    return render(request, 'farm/expenses/edit.html', {'form': form, 'expense': expense})


@login_required
@editor_required
@require_POST
def expense_delete(request, pk):
    season = get_active_season(request)
    expense = get_object_or_404(Expense, pk=pk, season=season)

    # Rule 8: Block delete if linked to activities or if stock has already been used
    linked_acts = list(expense.activities.all())
    if linked_acts:
        act_names = ', '.join(f"{a.activity_type} ({a.date:%d/%m/%Y})" for a in linked_acts[:3])
        messages.error(request, f"Cannot delete '{expense.description}': it is used by farm activity/activities ({act_names}).")
        return redirect('expense_list')

    purchase = InputPurchase.objects.filter(expense=expense).select_related('input_item').first()
    if purchase:
        item = purchase.input_item
        if item.remaining_stock - purchase.total_quantity < 0:
            messages.error(
                request,
                f"Cannot delete '{expense.description}': {item.total_used} {item.unit} of '{item.name}' has already been used in Inputs Inventory / Activities.",
            )
            return redirect('expense_list')

    expense.delete()
    messages.success(request, 'Expense deleted.')
    return redirect('expense_list')


# ---------------- INPUTS INVENTORY ----------------

@login_required
def inputs_list(request):
    season = get_active_season(request)
    items = InputItem.objects.filter(season=season).select_related('category').prefetch_related('purchases', 'usages')
    purchases = InputPurchase.objects.filter(input_item__season=season).select_related('input_item', 'expense')
    usages = InputUsage.objects.filter(input_item__season=season).select_related('input_item', 'field', 'activity')

    item_form = InputItemForm(prefix='item')
    purchase_form = InputPurchaseForm(prefix='purchase', season=season, initial={'purchase_date': date.today()})
    usage_form = InputUsageForm(prefix='usage', season=season, initial={'date_used': date.today()})

    if request.method == 'POST':
        if is_viewer_user(request.user):
            return HttpResponseForbidden('View-only account: cannot modify records.')
        action = request.POST.get('action')
        if action == 'create_item':
            item_form = InputItemForm(request.POST, prefix='item')
            if item_form.is_valid():
                obj = item_form.save(commit=False)
                obj.season = season
                obj.save()
                messages.success(request, f"Added input '{obj.name}'.")
                return redirect('inputs_list')
        elif action == 'add_purchase':
            purchase_form = InputPurchaseForm(request.POST, prefix='purchase', season=season)
            if purchase_form.is_valid():
                purchase_form.save()
                messages.success(request, 'Input purchase recorded.')
                return redirect('inputs_list')
        elif action == 'add_usage':
            usage_form = InputUsageForm(request.POST, prefix='usage', season=season)
            if usage_form.is_valid():
                usage_form.save()
                messages.success(request, 'Input usage recorded.')
                return redirect('inputs_list')

    return render(request, 'farm/inputs/list.html', {
        'season': season,
        'items': items,
        'purchases': purchases[:50],
        'usages': usages[:50],
        'item_form': item_form,
        'purchase_form': purchase_form,
        'usage_form': usage_form,
    })


@login_required
@editor_required
@require_POST
def input_purchase_delete(request, pk):
    season = get_active_season(request)
    purchase = get_object_or_404(InputPurchase, pk=pk, input_item__season=season)
    item = purchase.input_item
    if item.remaining_stock - purchase.total_quantity < 0:
        messages.error(
            request,
            f"Cannot delete purchase of {item.name}: {item.total_used} {item.unit} has already been used.",
        )
        return redirect('inputs_list')
    purchase.delete()
    messages.success(request, 'Purchase record removed.')
    return redirect('inputs_list')


@login_required
@editor_required
def input_usage_edit(request, pk):
    season = get_active_season(request)
    usage = get_object_or_404(InputUsage, pk=pk, input_item__season=season)
    if request.method == 'POST':
        form = InputUsageForm(request.POST, instance=usage, season=season)
        if form.is_valid():
            form.save()
            messages.success(request, 'Input usage updated.')
            return redirect('inputs_list')
    else:
        form = InputUsageForm(instance=usage, season=season)
    return render(request, 'farm/inputs/usage_edit.html', {'form': form, 'usage': usage})


@login_required
@editor_required
@require_POST
def input_usage_delete(request, pk):
    season = get_active_season(request)
    usage = get_object_or_404(InputUsage, pk=pk, input_item__season=season)
    usage.delete()
    messages.success(request, 'Usage record removed.')
    return redirect('inputs_list')


# ---------------- FARM ACTIVITIES ----------------

def _attach_activity_input(form, act):
    input_item = form.cleaned_data.get('input_item')
    qty_used = form.cleaned_data.get('input_quantity_used')
    if input_item and qty_used:
        flds = act.covered_fields_list
        InputUsage.objects.create(
            input_item=input_item,
            date_used=act.date,
            quantity_used=qty_used,
            field=flds[0] if len(flds) == 1 else None,
            activity=act,
            notes=f"Used in {act.activity_type} ({act.acres_summary})",
        )


@login_required
def activity_list(request):
    season = get_active_season(request)
    if request.method == 'POST':
        if is_viewer_user(request.user):
            return HttpResponseForbidden('View-only account: cannot modify records.')
        form = FarmActivityForm(request.POST, request.FILES, season=season)
        if form.is_valid():
            with transaction.atomic():
                act = form.save(commit=False)
                act.season = season
                act.save()
                form.save_m2m()
                selected_fields = list(act.fields.all())
                if len(selected_fields) == 1:
                    act.field = selected_fields[0]
                    act.save(update_fields=['field'])
                _attach_activity_input(form, act)
            messages.success(request, 'Farm activity recorded.')
            return redirect('activity_list')
    else:
        form = FarmActivityForm(season=season, initial={'date': date.today()})

    activities = (
        FarmActivity.objects.filter(season=season)
        .select_related('field', 'linked_expense')
        .prefetch_related('fields', 'input_usages__input_item')
    )
    q = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()
    field_id = request.GET.get('field', '').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()

    if q:
        activities = activities.filter(
            Q(activity_type__icontains=q)
            | Q(labour_or_machinery__icontains=q)
            | Q(notes__icontains=q)
            | Q(input_usages__input_item__name__icontains=q)
        ).distinct()
    if status:
        activities = activities.filter(status=status)
    if field_id:
        activities = activities.filter(Q(field_id=field_id) | Q(fields__id=field_id)).distinct()
    if date_from:
        activities = activities.filter(date__gte=date_from)
    if date_to:
        activities = activities.filter(date__lte=date_to)

    return render(request, 'farm/activities/list.html', {
        'season': season,
        'activities': activities,
        'form': form,
        'fields': Field.objects.filter(farm=season.farm, is_active=True),
        'status_choices': FarmActivity.STATUS_CHOICES,
        'filters': {
            'q': q, 'status': status, 'field': field_id,
            'date_from': date_from, 'date_to': date_to,
        },
    })


@login_required
def activity_calendar(request):
    season = get_active_season(request)
    today = date.today()
    try:
        year = int(request.GET.get('year', today.year))
        month = int(request.GET.get('month', today.month))
        if not (1 <= month <= 12):
            raise ValueError
    except ValueError:
        year, month = today.year, today.month

    if 'year' not in request.GET and 'month' not in request.GET:
        has_this_month = FarmActivity.objects.filter(season=season, date__year=year, date__month=month).exists()
        if not has_this_month:
            first_act = FarmActivity.objects.filter(season=season).order_by('date').first()
            if first_act:
                year, month = first_act.date.year, first_act.date.month

    activities = (
        FarmActivity.objects.filter(season=season, date__year=year, date__month=month)
        .select_related('field')
        .prefetch_related('fields')
        .order_by('date', 'id')
    )
    by_day = {}
    for a in activities:
        by_day.setdefault(a.date.day, []).append(a)

    cal = calendar.Calendar(firstweekday=0)
    weeks = []
    for week in cal.monthdayscalendar(year, month):
        row = []
        for day_num in week:
            row.append({
                'day': day_num,
                'activities': by_day.get(day_num, []) if day_num else [],
            })
        weeks.append(row)

    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)

    return render(request, 'farm/activities/calendar.html', {
        'season': season,
        'year': year,
        'month': month,
        'month_name': calendar.month_name[month],
        'weeks': weeks,
        'prev_year': prev_year,
        'prev_month': prev_month,
        'next_year': next_year,
        'next_month': next_month,
    })


@login_required
@editor_required
def activity_edit(request, pk):
    season = get_active_season(request)
    activity = get_object_or_404(FarmActivity, pk=pk, season=season)
    if request.method == 'POST':
        form = FarmActivityForm(request.POST, request.FILES, instance=activity, season=season)
        if form.is_valid():
            with transaction.atomic():
                act = form.save()
                selected_fields = list(act.fields.all())
                act.field = selected_fields[0] if len(selected_fields) == 1 else None
                act.save(update_fields=['field'])
                _attach_activity_input(form, act)
            messages.success(request, 'Activity updated.')
            return redirect('activity_list')
    else:
        form = FarmActivityForm(instance=activity, season=season)
    return render(request, 'farm/activities/edit.html', {'form': form, 'activity': activity})


@login_required
@editor_required
@require_POST
def activity_delete(request, pk):
    season = get_active_season(request)
    activity = get_object_or_404(FarmActivity, pk=pk, season=season)
    activity.delete()
    messages.success(request, 'Activity deleted.')
    return redirect('activity_list')


# ---------------- HARVEST TRACKING ----------------

@login_required
def harvest_list(request):
    season = get_active_season(request)
    if request.method == 'POST':
        if is_viewer_user(request.user):
            return HttpResponseForbidden('View-only account: cannot modify records.')
        form = HarvestForm(request.POST, season=season)
        if form.is_valid():
            h = form.save(commit=False)
            h.season = season
            h.save()
            messages.success(request, f"Recorded {h.bags_harvested} bags ({h.total_kg} kg) for {h.field.name}.")
            return redirect('harvest_list')
    else:
        form = HarvestForm(season=season, initial={'date': date.today()})

    harvests = Harvest.objects.filter(season=season).select_related('field')
    field_id = request.GET.get('field', '').strip()
    if field_id:
        harvests = harvests.filter(field_id=field_id)

    summary = get_dashboard_summary(season)
    return render(request, 'farm/harvests/list.html', {
        'season': season,
        'form': form,
        'harvests': harvests,
        'summary': summary,
        'fields': Field.objects.filter(farm=season.farm, is_active=True),
        'selected_field': field_id,
    })


@login_required
@editor_required
def harvest_edit(request, pk):
    season = get_active_season(request)
    harvest = get_object_or_404(Harvest, pk=pk, season=season)
    if request.method == 'POST':
        form = HarvestForm(request.POST, instance=harvest, season=season)
        if form.is_valid():
            form.save()
            messages.success(request, 'Harvest entry updated.')
            return redirect('harvest_list')
    else:
        form = HarvestForm(instance=harvest, season=season)
    return render(request, 'farm/harvests/edit.html', {'form': form, 'harvest': harvest})


@login_required
@editor_required
@require_POST
def harvest_delete(request, pk):
    season = get_active_season(request)
    harvest = get_object_or_404(Harvest, pk=pk, season=season)
    allocs = list(harvest.delivery_allocations.select_related('delivery').all())
    if allocs:
        refs = ', '.join(
            a.delivery.reference_number or f"Delivery on {a.delivery.delivery_date:%d/%m/%Y}"
            for a in allocs[:3]
        )
        messages.error(request, f"Cannot delete harvest ({harvest.field.name}, {harvest.date:%d/%m/%Y}): it is linked to EAML delivery ({refs}).")
        return redirect('harvest_list')
    harvest.delete()
    messages.success(request, 'Harvest entry deleted.')
    return redirect('harvest_list')


# ---------------- EAML DELIVERIES ----------------

@login_required
def delivery_list(request):
    season = get_active_season(request)
    deliveries = Delivery.objects.filter(season=season).prefetch_related('batches__harvest__field', 'payments')
    summary = get_dashboard_summary(season)
    return render(request, 'farm/deliveries/list.html', {
        'season': season,
        'deliveries': deliveries,
        'summary': summary,
    })


@login_required
@editor_required
def delivery_add(request):
    season = get_active_season(request)
    harvests = Harvest.objects.filter(season=season).select_related('field')
    if request.method == 'POST':
        form = DeliveryForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                delivery = form.save(commit=False)
                delivery.season = season
                initial_paid = delivery.amount_paid
                delivery.save()
                if initial_paid and initial_paid > 0:
                    DeliveryPayment.objects.create(
                        delivery=delivery,
                        payment_date=delivery.delivery_date,
                        amount=initial_paid,
                        reference=delivery.reference_number,
                        notes='Initial payment on delivery',
                    )
                _save_delivery_batches(request, delivery, season)
            messages.success(request, 'EAML delivery recorded.')
            return redirect('delivery_list')
    else:
        form = DeliveryForm(initial={'delivery_date': date.today()})
    return render(request, 'farm/deliveries/form.html', {
        'form': form,
        'harvests': harvests,
        'existing_batches': [],
        'is_edit': False,
    })


@login_required
@editor_required
def delivery_edit(request, pk):
    season = get_active_season(request)
    delivery = get_object_or_404(Delivery, pk=pk, season=season)
    harvests = Harvest.objects.filter(season=season).select_related('field')
    if request.method == 'POST':
        form = DeliveryForm(request.POST, instance=delivery)
        if form.is_valid():
            with transaction.atomic():
                delivery = form.save()
                delivery.batches.all().delete()
                _save_delivery_batches(request, delivery, season)
            messages.success(request, 'EAML delivery updated.')
            return redirect('delivery_list')
    else:
        form = DeliveryForm(instance=delivery)
    return render(request, 'farm/deliveries/form.html', {
        'form': form,
        'delivery': delivery,
        'harvests': harvests,
        'existing_batches': delivery.batches.select_related('harvest__field').all(),
        'is_edit': True,
    })


def _save_delivery_batches(request, delivery: Delivery, season: Season):
    harvest_ids = request.POST.getlist('batch_harvest')
    bags_list = request.POST.getlist('batch_bags')
    kg_list = request.POST.getlist('batch_kg')
    for idx, h_id in enumerate(harvest_ids):
        if not h_id:
            continue
        harvest = Harvest.objects.filter(id=h_id, season=season).first()
        if not harvest:
            continue
        try:
            bags = Decimal(bags_list[idx] or '0') if idx < len(bags_list) else Decimal('0')
            kg = Decimal(kg_list[idx] or '0') if idx < len(kg_list) else Decimal('0')
        except InvalidOperation:
            bags, kg = Decimal('0'), Decimal('0')
        DeliveryBatch.objects.create(
            delivery=delivery,
            harvest=harvest,
            bags_allocated=quantize_2(bags),
            kg_allocated=quantize_2(kg),
        )


@login_required
@editor_required
@require_POST
def delivery_delete(request, pk):
    season = get_active_season(request)
    delivery = get_object_or_404(Delivery, pk=pk, season=season)
    if delivery.payments.exists():
        messages.error(
            request,
            f"Cannot delete delivery ({delivery.reference_number or delivery.delivery_date}): it has {delivery.payments.count()} recorded payment instalment(s). Delete the payments first.",
        )
        return redirect('delivery_list')
    delivery.delete()
    messages.success(request, 'Delivery deleted.')
    return redirect('delivery_list')


@login_required
def delivery_payments(request, pk):
    season = get_active_season(request)
    delivery = get_object_or_404(Delivery, pk=pk, season=season)
    if request.method == 'POST':
        if is_viewer_user(request.user):
            return HttpResponseForbidden('View-only account: cannot modify records.')
        form = DeliveryPaymentForm(request.POST)
        if form.is_valid():
            pmt = form.save(commit=False)
            pmt.delivery = delivery
            pmt.save()
            messages.success(request, f"Recorded payment of KES {pmt.amount:,.2f}.")
            return redirect('delivery_payments', pk=delivery.pk)
    else:
        form = DeliveryPaymentForm(initial={'payment_date': date.today()})
    return render(request, 'farm/deliveries/payments.html', {
        'delivery': delivery,
        'payments': delivery.payments.all(),
        'form': form,
    })


@login_required
@editor_required
@require_POST
def delivery_payment_delete(request, pk, payment_pk):
    season = get_active_season(request)
    delivery = get_object_or_404(Delivery, pk=pk, season=season)
    pmt = get_object_or_404(DeliveryPayment, pk=payment_pk, delivery=delivery)
    pmt.delete()
    messages.success(request, 'Payment instalment removed.')
    return redirect('delivery_payments', pk=delivery.pk)


@login_required
def payments_overview(request):
    season = get_active_season(request)
    overdue_days = season.farm.overdue_days
    today = date.today()

    supplier_expenses = (
        Expense.objects.filter(season=season)
        .exclude(payment_status='PAID')
        .select_related('category')
        .order_by('date')
    )
    you_owe_total = quantize_2(sum((e.balance_due for e in supplier_expenses), Decimal('0.00')))

    pending_deliveries = []
    eaml_owes_total = Decimal('0.00')
    overdue_count = 0
    for d in Delivery.objects.filter(season=season, outstanding_balance__gt=0).order_by('delivery_date'):
        days_waiting = max(0, (today - d.delivery_date).days)
        is_overdue = days_waiting > overdue_days
        if is_overdue:
            overdue_count += 1
        eaml_owes_total += d.outstanding_balance
        pending_deliveries.append({
            'delivery': d,
            'days_waiting': days_waiting,
            'is_overdue': is_overdue,
        })

    return render(request, 'farm/payments.html', {
        'season': season,
        'overdue_days': overdue_days,
        'supplier_expenses': supplier_expenses,
        'you_owe_total': you_owe_total,
        'pending_deliveries': pending_deliveries,
        'eaml_owes_total': quantize_2(eaml_owes_total),
        'overdue_count': overdue_count,
    })


# ---------------- REPORTS & EXPORTS ----------------

def _pct_diff(a: Decimal, b: Decimal):
    if a == 0:
        return None
    return quantize_2(((b - a) / abs(a)) * Decimal('100'))


@login_required
def reports(request):
    season = get_active_season(request)
    summary = get_dashboard_summary(season)
    all_seasons = list(Season.objects.select_related('farm', 'crop').all())

    tab = request.GET.get('tab', 'profitability').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()
    cat_id = request.GET.get('category', '').strip()
    field_id = request.GET.get('field', '').strip()

    expenses = Expense.objects.filter(season=season).select_related('category', 'field')
    harvests = Harvest.objects.filter(season=season).select_related('field')
    deliveries = Delivery.objects.filter(season=season).prefetch_related('batches__harvest__field')

    if date_from:
        expenses = expenses.filter(date__gte=date_from)
        harvests = harvests.filter(date__gte=date_from)
        deliveries = deliveries.filter(delivery_date__gte=date_from)
    if date_to:
        expenses = expenses.filter(date__lte=date_to)
        harvests = harvests.filter(date__lte=date_to)
        deliveries = deliveries.filter(delivery_date__lte=date_to)
    if cat_id:
        expenses = expenses.filter(category_id=cat_id)
    if field_id:
        expenses = expenses.filter(field_id=field_id)
        harvests = harvests.filter(field_id=field_id)

    filtered_expense_total = quantize_2(expenses.aggregate(t=Sum('total_amount'))['t'] or Decimal('0.00'))
    by_category_raw = list(
        expenses.values('category__name')
        .annotate(total=Sum('total_amount'))
        .order_by('-total')
    )
    max_cat = max((r['total'] for r in by_category_raw), default=Decimal('1.00')) or Decimal('1.00')
    by_category = [
        {
            'name': r['category__name'],
            'total': quantize_2(r['total']),
            'pct': round((float(r['total']) / float(max_cat)) * 100, 1),
        }
        for r in by_category_raw
    ]
    by_field = (
        expenses.values('field__name')
        .annotate(total=Sum('total_amount'))
        .order_by('field__name')
    )

    # Compare Seasons
    season_a_id = request.GET.get('season_a')
    season_b_id = request.GET.get('season_b')
    season_a = Season.objects.filter(id=season_a_id).first() if season_a_id else season
    season_b = Season.objects.filter(id=season_b_id).first() if season_b_id else (
        all_seasons[1] if len(all_seasons) > 1 else season
    )
    sum_a = get_dashboard_summary(season_a)
    sum_b = get_dashboard_summary(season_b)

    comparison_rows = []
    for label, key, unit in [
        ('Cost per acre (KES)', 'cost_per_acre', 'KES'),
        ('Yield per acre (kg)', 'avg_yield_per_acre_kg', 'kg'),
        ('Revenue per acre (KES)', 'revenue_per_acre', 'KES'),
        ('Profit per acre (KES)', 'profit_per_acre', 'KES'),
    ]:
        val_a = sum_a[key]
        val_b = sum_b[key]
        max_val = max(abs(val_a), abs(val_b), Decimal('1.00'))
        comparison_rows.append({
            'label': label,
            'unit': unit,
            'val_a': val_a,
            'val_b': val_b,
            'pct_a': round((float(max(val_a, Decimal('0'))) / float(max_val)) * 100, 1),
            'pct_b': round((float(max(val_b, Decimal('0'))) / float(max_val)) * 100, 1),
            'diff_pct': _pct_diff(val_a, val_b),
        })

    # What-if price metrics
    accepted_kg = summary['total_kg_accepted']
    avg_price = quantize_2(summary['total_revenue'] / accepted_kg) if accepted_kg > 0 else (
        season.expected_price_per_kg if season.expected_price_per_kg > 0 else Decimal('55.00')
    )
    breakeven_price = quantize_2(summary['total_expenses'] / accepted_kg) if accepted_kg > 0 else Decimal('0.00')

    return render(request, 'farm/reports.html', {
        'season': season,
        'summary': summary,
        'tab': tab,
        'expenses': expenses,
        'harvests': harvests,
        'deliveries': deliveries,
        'by_category': by_category,
        'by_field': by_field,
        'filtered_expense_total': filtered_expense_total,
        'categories': ExpenseCategory.objects.all(),
        'fields': Field.objects.filter(farm=season.farm, is_active=True),
        'all_seasons': all_seasons,
        'season_a': season_a,
        'season_b': season_b,
        'comparison_rows': comparison_rows,
        'avg_price': avg_price,
        'breakeven_price': breakeven_price,
        'filters': {
            'date_from': date_from, 'date_to': date_to,
            'category': cat_id, 'field': field_id,
        },
    })


@login_required
def export_xlsx(request):
    season = get_active_season(request)
    summary = get_dashboard_summary(season)
    expenses = Expense.objects.filter(season=season).select_related('category', 'field')
    inputs = InputItem.objects.filter(season=season).select_related('category').prefetch_related('purchases', 'usages')
    activities = FarmActivity.objects.filter(season=season).select_related('field')
    harvests = Harvest.objects.filter(season=season).select_related('field')
    deliveries = Delivery.objects.filter(season=season).prefetch_related('batches__harvest__field')
    filename = f"mau_narok_farm_{season.name.replace(' ', '_')}.xlsx"
    BackupLog.objects.create(season=season, backup_type='MANUAL_XLSX', status='Complete', filename=filename)
    return export_full_workbook_xlsx(season, summary, expenses, inputs, activities, harvests, deliveries)


@login_required
def export_csv(request):
    season = get_active_season(request)
    expenses = Expense.objects.filter(season=season).select_related('category', 'field')
    return export_expenses_csv(expenses, season.name)


# ---------------- SETTINGS ----------------

@login_required
def settings_page(request):
    season = get_active_season(request)
    farm = season.farm

    farm_form = FarmForm(instance=farm, prefix='farm')
    field_form = FieldForm(prefix='field')
    season_form = SeasonForm(prefix='season')
    crop_form = CropForm(prefix='crop')

    if request.method == 'POST':
        if is_viewer_user(request.user):
            return HttpResponseForbidden('View-only account: cannot modify settings.')
        action = request.POST.get('action')
        if action == 'update_farm':
            farm_form = FarmForm(request.POST, instance=farm, prefix='farm')
            if farm_form.is_valid():
                farm_form.save()
                messages.success(request, 'Farm details updated.')
                return redirect('settings_page')
        elif action == 'add_field':
            field_form = FieldForm(request.POST, prefix='field')
            if field_form.is_valid():
                f = field_form.save(commit=False)
                f.farm = farm
                f.save()
                messages.success(request, f"Added field '{f.name}'.")
                return redirect('settings_page')
        elif action == 'add_season':
            season_form = SeasonForm(request.POST, prefix='season')
            if season_form.is_valid():
                s = season_form.save(commit=False)
                s.farm = farm
                s.save()
                request.session['active_season_id'] = s.id
                messages.success(request, f"Added season '{s.name}'.")
                return redirect('settings_page')
        elif action == 'add_crop':
            crop_form = CropForm(request.POST, prefix='crop')
            if crop_form.is_valid():
                c = crop_form.save()
                messages.success(request, f"Added crop '{c.name}'.")
                return redirect('settings_page')
        elif action == 'restore_xlsx':
            uploaded = request.FILES.get('backup_file')
            if not uploaded:
                messages.error(request, 'Please select an Excel (.xlsx) backup file to restore.')
            else:
                try:
                    BackupLog.objects.create(
                        season=season,
                        backup_type='PRE_RESTORE',
                        status='Complete',
                        filename=f"pre_restore_{season.name.replace(' ', '_')}.xlsx",
                    )
                    counts = restore_workbook_xlsx(season, uploaded)
                    BackupLog.objects.create(
                        season=season,
                        backup_type='RESTORE',
                        status='Complete',
                        filename=uploaded.name,
                    )
                    messages.success(
                        request,
                        f"Restored {counts['expenses']} expenses, {counts['activities']} activities, "
                        f"{counts['harvests']} harvests, and {counts['deliveries']} deliveries.",
                    )
                    return redirect('settings_page')
                except Exception as exc:
                    messages.error(request, f"Could not restore backup: {exc}")
        elif action == 'add_family_user':
            username = (request.POST.get('username') or '').strip()
            password = request.POST.get('password') or ''
            role = request.POST.get('role', 'VIEWER')
            if not username or not password:
                messages.error(request, 'Username and password are required.')
            elif User.objects.filter(username=username).exists():
                messages.error(request, f"Username '{username}' already exists.")
            else:
                new_user = User.objects.create_user(username=username, password=password)
                if role == 'VIEWER':
                    viewer_group, _ = Group.objects.get_or_create(name='Viewer')
                    new_user.groups.add(viewer_group)
                messages.success(request, f"Added user '{username}' ({'View Only' if role == 'VIEWER' else 'Full Access'}).")
                return redirect('settings_page')

    family_users = [
        {
            'user': u,
            'is_viewer': is_viewer_user(u),
        }
        for u in User.objects.all().order_by('username')
    ]

    return render(request, 'farm/settings.html', {
        'season': season,
        'farm': farm,
        'fields': Field.objects.filter(farm=farm).order_by('id'),
        'seasons': Season.objects.filter(farm=farm).select_related('crop'),
        'crops': Crop.objects.all(),
        'backup_logs': BackupLog.objects.filter(season=season)[:20],
        'family_users': family_users,
        'farm_form': farm_form,
        'field_form': field_form,
        'season_form': season_form,
        'crop_form': crop_form,
    })
