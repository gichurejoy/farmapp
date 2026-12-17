from django.contrib import admin
from .models import (
    Farm, Field, Crop, Season,
    ExpenseCategory, Expense,
    InputItem, InputPurchase, InputUsage,
    FarmActivity, Harvest, Delivery, DeliveryBatch,
)


@admin.register(Farm)
class FarmAdmin(admin.ModelAdmin):
    list_display = ('name', 'location', 'total_acres', 'created_at')


@admin.register(Field)
class FieldAdmin(admin.ModelAdmin):
    list_display = ('name', 'farm', 'size_acres', 'is_active')
    list_filter = ('farm', 'is_active')


@admin.register(Crop)
class CropAdmin(admin.ModelAdmin):
    list_display = ('name', 'default_bag_size_kg')


@admin.register(Season)
class SeasonAdmin(admin.ModelAdmin):
    list_display = ('name', 'farm', 'crop', 'cultivated_acres', 'target_buyer', 'is_active')
    list_filter = ('farm', 'crop', 'is_active')


@admin.register(ExpenseCategory)
class ExpenseCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_input_category', 'sort_order')
    list_editable = ('is_input_category', 'sort_order')


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ('date', 'description', 'category', 'quantity', 'unit', 'unit_price', 'total_amount', 'payment_status', 'season')
    list_filter = ('season', 'category', 'payment_status')
    search_fields = ('description', 'supplier', 'notes')


@admin.register(InputItem)
class InputItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'season', 'category', 'unit', 'total_purchased', 'total_used', 'remaining_stock')
    list_filter = ('season', 'category')


@admin.register(InputPurchase)
class InputPurchaseAdmin(admin.ModelAdmin):
    list_display = ('purchase_date', 'input_item', 'quantity_purchased', 'package_size', 'total_quantity')


@admin.register(InputUsage)
class InputUsageAdmin(admin.ModelAdmin):
    list_display = ('date_used', 'input_item', 'quantity_used', 'field', 'activity')


@admin.register(FarmActivity)
class FarmActivityAdmin(admin.ModelAdmin):
    list_display = ('date', 'activity_type', 'field', 'area_covered_acres', 'cost', 'status', 'season')
    list_filter = ('season', 'activity_type', 'status')


@admin.register(Harvest)
class HarvestAdmin(admin.ModelAdmin):
    list_display = ('date', 'field', 'bags_harvested', 'bag_size_kg', 'total_kg', 'season')
    list_filter = ('season', 'field')


class DeliveryBatchInline(admin.TabularInline):
    model = DeliveryBatch
    extra = 1


@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):
    list_display = ('delivery_date', 'reference_number', 'total_kg_delivered', 'kg_accepted', 'kg_rejected', 'gross_sales_amount', 'amount_paid', 'outstanding_balance')
    list_filter = ('season',)
    inlines = [DeliveryBatchInline]
