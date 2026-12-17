from decimal import Decimal
from django.db.models import Sum, Count
from .models import (
    Season, Field, Expense, InputItem, InputPurchase,
    FarmActivity, Harvest, Delivery, quantize_2,
)
from .management.commands.seed_farm import ensure_initial_data


def get_active_season(request) -> Season:
    season_id = request.session.get('active_season_id')
    if season_id:
        season = Season.objects.select_related('farm', 'crop').filter(id=season_id).first()
        if season:
            return season

    season = Season.objects.select_related('farm', 'crop').filter(is_active=True).first()
    if not season:
        ensure_initial_data()
        season = Season.objects.select_related('farm', 'crop').first()
    return season


def get_dashboard_summary(season: Season) -> dict:
    expenses_qs = Expense.objects.filter(season=season)
    harvests_qs = Harvest.objects.filter(season=season)
    deliveries_qs = Delivery.objects.filter(season=season)
    activities_qs = FarmActivity.objects.filter(season=season)

    total_expenses = expenses_qs.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    total_expenses_paid = expenses_qs.aggregate(total=Sum('amount_paid'))['total'] or Decimal('0.00')
    expenses_unpaid = quantize_2(total_expenses - total_expenses_paid)

    # Inputs purchased (sum of total_quantity across InputPurchase for this season, plus count of items)
    input_items = InputItem.objects.filter(season=season).prefetch_related('purchases', 'usages')
    total_inputs_purchased_qty = (
        InputPurchase.objects.filter(input_item__season=season).aggregate(total=Sum('total_quantity'))['total']
        or Decimal('0.00')
    )
    total_inputs_cost = (
        expenses_qs.filter(category__is_input_category=True).aggregate(total=Sum('total_amount'))['total']
        or Decimal('0.00')
    )
    low_stock_items = [item for item in input_items if item.is_low_stock]

    # Harvests
    total_kg_harvested = harvests_qs.aggregate(total=Sum('total_kg'))['total'] or Decimal('0.00')
    bag_size = season.crop.default_bag_size_kg or Decimal('90.00')
    total_90kg_bags = quantize_2(total_kg_harvested / bag_size) if total_kg_harvested > 0 else Decimal('0.00')

    # Harvest per acre (for chart & table)
    fields = Field.objects.filter(farm=season.farm, is_active=True).order_by('id')
    harvest_by_field = []
    for field in fields:
        agg = harvests_qs.filter(field=field).aggregate(
            total_kg=Sum('total_kg'),
            total_bags=Sum('bags_harvested'),
            entries=Count('id'),
        )
        kg = quantize_2(agg['total_kg'] or Decimal('0.00'))
        bags = quantize_2(agg['total_bags'] or Decimal('0.00'))
        harvest_by_field.append({
            'field_id': field.id,
            'field_name': field.name,
            'size_acres': field.size_acres,
            'total_kg': kg,
            'total_bags': bags,
            'eq_90kg_bags': quantize_2(kg / Decimal('90.00')) if kg > 0 else Decimal('0.00'),
            'entries': agg['entries'] or 0,
        })

    cultivated = season.cultivated_acres if season.cultivated_acres > 0 else Decimal('1.00')
    avg_yield_per_acre_kg = quantize_2(total_kg_harvested / cultivated)

    # Deliveries & Sales
    del_agg = deliveries_qs.aggregate(
        delivered_kg=Sum('total_kg_delivered'),
        accepted_kg=Sum('kg_accepted'),
        rejected_kg=Sum('kg_rejected'),
        gross_revenue=Sum('gross_sales_amount'),
        amount_paid=Sum('amount_paid'),
        outstanding=Sum('outstanding_balance'),
    )
    total_kg_delivered = quantize_2(del_agg['delivered_kg'] or Decimal('0.00'))
    grain_on_hand_kg = quantize_2(total_kg_harvested - total_kg_delivered)
    total_kg_accepted = quantize_2(del_agg['accepted_kg'] or Decimal('0.00'))
    total_kg_rejected = quantize_2(del_agg['rejected_kg'] or Decimal('0.00'))
    total_revenue = quantize_2(del_agg['gross_revenue'] or Decimal('0.00'))
    total_payments_received = quantize_2(del_agg['amount_paid'] or Decimal('0.00'))
    outstanding_payments = quantize_2(del_agg['outstanding'] or Decimal('0.00'))

    # Profit calculations
    actual_profit = quantize_2(total_revenue - total_expenses)
    # Estimated profit: if expected_price_per_kg > 0, value remaining un-delivered accepted harvest at expected price
    undelivered_kg = max(Decimal('0.00'), total_kg_harvested - total_kg_delivered)
    if season.expected_price_per_kg > 0:
        estimated_revenue = quantize_2(total_revenue + (undelivered_kg * season.expected_price_per_kg))
    else:
        # Fallback: if deliveries exist, use average accepted price/kg; else 0
        avg_price = quantize_2(total_revenue / total_kg_accepted) if total_kg_accepted > 0 else Decimal('0.00')
        estimated_revenue = quantize_2(total_revenue + (undelivered_kg * avg_price))
    estimated_profit = quantize_2(estimated_revenue - total_expenses)

    # Per-acre metrics
    cost_per_acre = quantize_2(total_expenses / cultivated)
    revenue_per_acre = quantize_2(total_revenue / cultivated)
    profit_per_acre = quantize_2(actual_profit / cultivated)

    # Upcoming / Planned activities
    planned_activities_count = activities_qs.filter(status__in=['PLANNED', 'IN_PROGRESS']).count()

    return {
        'farm_size': season.farm.total_acres,
        'cultivated_area': season.cultivated_acres,
        'season_name': season.name,
        'total_expenses': quantize_2(total_expenses),
        'expenses_unpaid': expenses_unpaid,
        'total_inputs_purchased_qty': quantize_2(total_inputs_purchased_qty),
        'total_inputs_cost': quantize_2(total_inputs_cost),
        'total_kg_harvested': quantize_2(total_kg_harvested),
        'total_90kg_bags': total_90kg_bags,
        'avg_yield_per_acre_kg': avg_yield_per_acre_kg,
        'total_kg_delivered': total_kg_delivered,
        'grain_on_hand_kg': grain_on_hand_kg,
        'total_kg_accepted': total_kg_accepted,
        'total_kg_rejected': total_kg_rejected,
        'total_revenue': total_revenue,
        'total_payments_received': total_payments_received,
        'outstanding_payments': outstanding_payments,
        'actual_profit': actual_profit,
        'estimated_profit': estimated_profit,
        'estimated_revenue': estimated_revenue,
        'cost_per_acre': cost_per_acre,
        'revenue_per_acre': revenue_per_acre,
        'profit_per_acre': profit_per_acre,
        'harvest_by_field': harvest_by_field,
        'low_stock_items': low_stock_items,
        'planned_activities_count': planned_activities_count,
    }
