from decimal import Decimal, ROUND_HALF_UP
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum


def quantize_2(value: Decimal) -> Decimal:
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


class Farm(models.Model):
    name = models.CharField(max_length=150)
    location = models.CharField(max_length=200, blank=True)
    total_acres = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('18.00'))
    overdue_days = models.PositiveIntegerField(default=30)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.total_acres} acres)"


class Field(models.Model):
    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name='fields')
    name = models.CharField(max_length=100)
    size_acres = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('1.00'))
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['id']
        unique_together = ('farm', 'name')

    def __str__(self):
        return f"{self.name} ({self.size_acres} ac)"


class Crop(models.Model):
    name = models.CharField(max_length=100, unique=True)
    default_bag_size_kg = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('90.00'))

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Season(models.Model):
    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name='seasons')
    crop = models.ForeignKey(Crop, on_delete=models.PROTECT, related_name='seasons')
    name = models.CharField(max_length=120)
    cultivated_acres = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('8.00'))
    target_buyer = models.CharField(max_length=150, default='East African Maltings Limited (EAML)')
    expected_price_per_kg = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-is_active', '-id']
        unique_together = ('farm', 'name')

    def __str__(self):
        return f"{self.name} — {self.crop.name}"


class ExpenseCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)
    is_input_category = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'name']
        verbose_name_plural = 'Expense categories'

    def __str__(self):
        return self.name


class Expense(models.Model):
    UNIT_CHOICES = [
        ('bags', 'Bags'),
        ('kg', 'kg'),
        ('litres', 'Litres'),
        ('acres', 'Acres'),
        ('hours', 'Hours'),
        ('trips', 'Trips'),
        ('units', 'Units'),
    ]
    PAYMENT_STATUS_CHOICES = [
        ('PAID', 'Paid'),
        ('PARTIAL', 'Partially Paid'),
        ('UNPAID', 'Unpaid'),
    ]

    season = models.ForeignKey(Season, on_delete=models.CASCADE, related_name='expenses')
    field = models.ForeignKey(Field, on_delete=models.SET_NULL, null=True, blank=True, related_name='expenses')
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT, related_name='expenses')
    date = models.DateField()
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit = models.CharField(max_length=30, choices=UNIT_CHOICES, default='bags')
    package_size = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1.00'))
    package_unit = models.CharField(max_length=30, blank=True, default='kg')
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    total_quantity = models.DecimalField(max_digits=12, decimal_places=2, editable=False, default=Decimal('0.00'))
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, editable=False, default=Decimal('0.00'))
    supplier = models.CharField(max_length=150, blank=True)
    payment_status = models.CharField(max_length=15, choices=PAYMENT_STATUS_CHOICES, default='UNPAID')
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    add_to_inventory = models.BooleanField(default=False)
    stock_item = models.ForeignKey('InputItem', on_delete=models.PROTECT, null=True, blank=True, related_name='linked_expenses')
    receipt = models.FileField(upload_to='receipts/', null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', '-id']

    def clean(self):
        if self.quantity is not None and self.quantity <= 0:
            raise ValidationError({'quantity': 'Quantity must be greater than zero.'})
        if self.package_size is not None and self.package_size <= 0:
            raise ValidationError({'package_size': 'Package size must be greater than zero.'})
        if self.unit_price is not None and self.unit_price < 0:
            raise ValidationError({'unit_price': 'Unit price cannot be negative.'})
        if self.amount_paid is not None and self.amount_paid < 0:
            raise ValidationError({'amount_paid': 'Amount paid cannot be negative.'})
        if self.quantity is not None and self.unit_price is not None and self.amount_paid is not None:
            total = quantize_2(Decimal(self.quantity) * Decimal(self.unit_price))
            if self.amount_paid > total:
                raise ValidationError({'amount_paid': f'Amount paid ({self.amount_paid}) cannot exceed total cost ({total}).'})

        # If editing an existing expense that already has stock used, prevent reducing below used
        if self.pk:
            existing_purchase = InputPurchase.objects.filter(expense_id=self.pk).select_related('input_item').first()
            if existing_purchase:
                old_item = existing_purchase.input_item
                new_total_qty = quantize_2(Decimal(self.quantity or 0) * Decimal(self.package_size or 1))
                if not self.add_to_inventory or (self.stock_item_id and self.stock_item_id != old_item.id):
                    after_removal = old_item.remaining_stock - existing_purchase.total_quantity
                    if after_removal < 0:
                        raise ValidationError(
                            f"Cannot remove stock from '{old_item.name}': {old_item.total_used} {old_item.unit} has already been used."
                        )
                elif new_total_qty < existing_purchase.total_quantity:
                    diff = existing_purchase.total_quantity - new_total_qty
                    if old_item.remaining_stock - diff < 0:
                        raise ValidationError({
                            'quantity': f"Cannot reduce quantity: {old_item.total_used} {old_item.unit} of '{old_item.name}' is already used."
                        })

    def save(self, *args, **kwargs):
        pkg_size = self.package_size if self.package_size and self.package_size > 0 else Decimal('1.00')
        self.package_size = quantize_2(pkg_size)
        self.total_quantity = quantize_2(Decimal(self.quantity) * self.package_size)
        self.total_amount = quantize_2(Decimal(self.quantity) * Decimal(self.unit_price))

        paid = quantize_2(Decimal(self.amount_paid or '0.00'))
        if paid < 0:
            paid = Decimal('0.00')
        if paid > self.total_amount:
            paid = self.total_amount
        self.amount_paid = paid

        # Status comes from amount paid
        if self.total_amount > 0 and self.amount_paid >= self.total_amount:
            self.payment_status = 'PAID'
        elif self.amount_paid > 0:
            self.payment_status = 'PARTIAL'
        else:
            self.payment_status = 'UNPAID'

        super().save(*args, **kwargs)

        # Sync InputPurchase if add_to_inventory is enabled
        if self.add_to_inventory:
            if self.stock_item_id:
                input_item = self.stock_item
            else:
                base_unit = self.package_unit.strip() if self.package_unit and self.package_unit.strip() else self.unit
                input_name = self.description.strip()
                input_item, _ = InputItem.objects.get_or_create(
                    season=self.season,
                    name__iexact=input_name,
                    defaults={
                        'name': input_name,
                        'category': self.category,
                        'unit': base_unit,
                    },
                )
            InputPurchase.objects.update_or_create(
                expense=self,
                defaults={
                    'input_item': input_item,
                    'purchase_date': self.date,
                    'quantity_purchased': self.quantity,
                    'package_size': self.package_size,
                    'notes': self.notes,
                },
            )
        else:
            InputPurchase.objects.filter(expense=self).delete()

    @property
    def balance_due(self) -> Decimal:
        return quantize_2(self.total_amount - self.amount_paid)

    def __str__(self):
        return f"{self.date} - {self.description} (KES {self.total_amount:,.2f})"


class InputItem(models.Model):
    season = models.ForeignKey(Season, on_delete=models.CASCADE, related_name='input_items')
    name = models.CharField(max_length=150)
    category = models.ForeignKey(ExpenseCategory, on_delete=models.SET_NULL, null=True, blank=True)
    unit = models.CharField(max_length=30, default='kg')
    low_stock_threshold = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))

    class Meta:
        ordering = ['name']
        unique_together = ('season', 'name')

    @property
    def total_purchased(self) -> Decimal:
        total = self.purchases.aggregate(total=Sum('total_quantity'))['total']
        return quantize_2(total or Decimal('0.00'))

    @property
    def total_used(self) -> Decimal:
        total = self.usages.aggregate(total=Sum('quantity_used'))['total']
        return quantize_2(total or Decimal('0.00'))

    @property
    def remaining_stock(self) -> Decimal:
        return quantize_2(self.total_purchased - self.total_used)

    @property
    def is_low_stock(self) -> bool:
        return self.low_stock_threshold > 0 and self.remaining_stock <= self.low_stock_threshold

    def __str__(self):
        return f"{self.name} ({self.unit})"


class InputPurchase(models.Model):
    input_item = models.ForeignKey(InputItem, on_delete=models.CASCADE, related_name='purchases')
    expense = models.OneToOneField(Expense, on_delete=models.CASCADE, null=True, blank=True, related_name='input_purchase')
    purchase_date = models.DateField()
    quantity_purchased = models.DecimalField(max_digits=12, decimal_places=2)
    package_size = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1.00'))
    total_quantity = models.DecimalField(max_digits=12, decimal_places=2, editable=False, default=Decimal('0.00'))
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-purchase_date', '-id']

    def clean(self):
        if self.quantity_purchased is not None and self.quantity_purchased <= 0:
            raise ValidationError({'quantity_purchased': 'Quantity purchased must be greater than zero.'})
        if self.package_size is not None and self.package_size <= 0:
            raise ValidationError({'package_size': 'Package size must be greater than zero.'})

    def save(self, *args, **kwargs):
        pkg = self.package_size if self.package_size and self.package_size > 0 else Decimal('1.00')
        self.package_size = quantize_2(pkg)
        self.total_quantity = quantize_2(Decimal(self.quantity_purchased) * self.package_size)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.purchase_date} - {self.input_item.name}: +{self.total_quantity} {self.input_item.unit}"


class FarmActivity(models.Model):
    ACTIVITY_CHOICES = [
        ('Ploughing', 'Ploughing'),
        ('Harrowing', 'Harrowing'),
        ('Planting', 'Planting'),
        ('Fertiliser application', 'Fertiliser application'),
        ('Spraying', 'Spraying'),
        ('Weeding', 'Weeding'),
        ('Disease monitoring', 'Disease monitoring'),
        ('Harvesting', 'Harvesting'),
        ('Other', 'Other'),
    ]
    STATUS_CHOICES = [
        ('PLANNED', 'Planned'),
        ('IN_PROGRESS', 'In Progress'),
        ('COMPLETED', 'Completed'),
    ]
    COST_SPLIT_CHOICES = [
        ('EVEN', 'Split evenly across acres'),
        ('AREA', 'Split by acre size'),
    ]

    season = models.ForeignKey(Season, on_delete=models.CASCADE, related_name='activities')
    field = models.ForeignKey(Field, on_delete=models.SET_NULL, null=True, blank=True, related_name='activities')
    fields = models.ManyToManyField(Field, blank=True, related_name='multi_activities')
    date = models.DateField()
    activity_type = models.CharField(max_length=80, choices=ACTIVITY_CHOICES)
    area_covered_acres = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    labour_or_machinery = models.CharField(max_length=150, blank=True)
    linked_expense = models.ForeignKey(Expense, on_delete=models.PROTECT, null=True, blank=True, related_name='activities')
    cost_split_mode = models.CharField(max_length=10, choices=COST_SPLIT_CHOICES, default='EVEN')
    cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='COMPLETED')
    photo = models.FileField(upload_to='activity_photos/', null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']
        verbose_name_plural = 'Farm activities'

    @property
    def covered_fields_list(self):
        qs = list(self.fields.all())
        if qs:
            return qs
        return [self.field] if self.field else []

    @property
    def acres_summary(self) -> str:
        flds = self.covered_fields_list
        if not flds:
            return 'All Acres'
        return ', '.join(f.name for f in flds)

    @property
    def effective_cost(self) -> Decimal:
        if self.linked_expense_id:
            return self.linked_expense.total_amount
        return quantize_2(self.cost or Decimal('0.00'))

    @property
    def per_acre_breakdown(self):
        flds = self.covered_fields_list
        total = self.effective_cost
        if not flds or total <= 0:
            return []
        if self.cost_split_mode == 'AREA':
            total_area = sum(f.size_acres for f in flds) or Decimal('1.00')
            return [(f, quantize_2(total * (f.size_acres / total_area))) for f in flds]
        per_field = quantize_2(total / Decimal(len(flds)))
        return [(f, per_field) for f in flds]

    @property
    def inputs_used_summary(self) -> str:
        usages = self.input_usages.select_related('input_item').all()
        if not usages:
            return '—'
        parts = []
        for u in usages:
            qty = str(int(u.quantity_used)) if u.quantity_used == u.quantity_used.to_integral_value() else f"{u.quantity_used.normalize()}"
            parts.append(f"{u.input_item.name} {qty} {u.input_item.unit}")
        return ', '.join(parts)

    def __str__(self):
        field_label = self.field.name if self.field else 'Whole Farm'
        return f"{self.date} - {self.activity_type} ({field_label})"


class InputUsage(models.Model):
    input_item = models.ForeignKey(InputItem, on_delete=models.CASCADE, related_name='usages')
    date_used = models.DateField()
    quantity_used = models.DecimalField(max_digits=12, decimal_places=2)
    field = models.ForeignKey(Field, on_delete=models.SET_NULL, null=True, blank=True, related_name='input_usages')
    activity = models.ForeignKey(FarmActivity, on_delete=models.SET_NULL, null=True, blank=True, related_name='input_usages')
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-date_used', '-id']

    def clean(self):
        if self.quantity_used is not None and self.quantity_used <= 0:
            raise ValidationError({'quantity_used': 'Quantity used must be greater than zero.'})
        if self.input_item_id and self.quantity_used is not None:
            available = self.input_item.remaining_stock
            if self.pk:
                prev = InputUsage.objects.filter(pk=self.pk).values_list('quantity_used', flat=True).first()
                if prev:
                    available += prev
            if self.quantity_used > available:
                raise ValidationError({
                    'quantity_used': f"Cannot use {self.quantity_used} {self.input_item.unit} of {self.input_item.name}: only {available} {self.input_item.unit} available in stock."
                })

    def __str__(self):
        return f"{self.date_used} - {self.input_item.name}: -{self.quantity_used} {self.input_item.unit}"


class Harvest(models.Model):
    season = models.ForeignKey(Season, on_delete=models.CASCADE, related_name='harvests')
    field = models.ForeignKey(Field, on_delete=models.PROTECT, related_name='harvests')
    date = models.DateField()
    bags_harvested = models.DecimalField(max_digits=10, decimal_places=2)
    bag_size_kg = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('90.00'))
    total_kg = models.DecimalField(max_digits=12, decimal_places=2, editable=False, default=Decimal('0.00'))
    moisture_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']

    def clean(self):
        if self.bags_harvested is not None and self.bags_harvested <= 0:
            raise ValidationError({'bags_harvested': 'Bags harvested must be greater than zero.'})
        if self.bag_size_kg is not None and self.bag_size_kg <= 0:
            raise ValidationError({'bag_size_kg': 'Bag size must be greater than zero.'})

    def save(self, *args, **kwargs):
        self.bags_harvested = quantize_2(Decimal(self.bags_harvested))
        self.bag_size_kg = quantize_2(Decimal(self.bag_size_kg))
        self.total_kg = quantize_2(self.bags_harvested * self.bag_size_kg)
        super().save(*args, **kwargs)

    @property
    def equivalent_90kg_bags(self) -> Decimal:
        return quantize_2(self.total_kg / Decimal('90.00'))

    def __str__(self):
        return f"{self.date} - {self.field.name}: {self.bags_harvested} bags ({self.total_kg} kg)"


class Delivery(models.Model):
    season = models.ForeignKey(Season, on_delete=models.CASCADE, related_name='deliveries')
    delivery_date = models.DateField()
    reference_number = models.CharField(max_length=100, blank=True)
    bags_delivered = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    total_kg_delivered = models.DecimalField(max_digits=12, decimal_places=2)
    kg_accepted = models.DecimalField(max_digits=12, decimal_places=2)
    kg_rejected = models.DecimalField(max_digits=12, decimal_places=2, editable=False, default=Decimal('0.00'))
    rejection_reason = models.CharField(max_length=255, blank=True)
    price_per_kg = models.DecimalField(max_digits=10, decimal_places=2)
    gross_sales_amount = models.DecimalField(max_digits=12, decimal_places=2, editable=False, default=Decimal('0.00'))
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    outstanding_balance = models.DecimalField(max_digits=12, decimal_places=2, editable=False, default=Decimal('0.00'))
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-delivery_date', '-id']
        verbose_name_plural = 'Deliveries'

    def clean(self):
        if self.total_kg_delivered is not None and self.total_kg_delivered <= 0:
            raise ValidationError({'total_kg_delivered': 'Delivered kg must be greater than zero.'})
        if self.kg_accepted is not None and self.kg_accepted < 0:
            raise ValidationError({'kg_accepted': 'Accepted kg cannot be negative.'})
        if (
            self.total_kg_delivered is not None
            and self.kg_accepted is not None
            and self.kg_accepted > self.total_kg_delivered
        ):
            raise ValidationError({'kg_accepted': 'Accepted kg cannot exceed total delivered kg.'})
        if self.price_per_kg is not None and self.price_per_kg < 0:
            raise ValidationError({'price_per_kg': 'Price per kg cannot be negative.'})
        if self.amount_paid is not None and self.amount_paid < 0:
            raise ValidationError({'amount_paid': 'Amount paid cannot be negative.'})

    def save(self, *args, **kwargs):
        self.total_kg_delivered = quantize_2(Decimal(self.total_kg_delivered))
        self.kg_accepted = quantize_2(Decimal(self.kg_accepted))
        self.kg_rejected = quantize_2(max(Decimal('0.00'), self.total_kg_delivered - self.kg_accepted))
        self.price_per_kg = quantize_2(Decimal(self.price_per_kg))
        self.gross_sales_amount = quantize_2(self.kg_accepted * self.price_per_kg)
        self.amount_paid = quantize_2(Decimal(self.amount_paid or '0.00'))
        self.outstanding_balance = quantize_2(self.gross_sales_amount - self.amount_paid)
        super().save(*args, **kwargs)

    @property
    def batches_summary(self) -> str:
        batches = self.batches.select_related('harvest__field').all()
        if not batches:
            return 'Unassigned'
        return ', '.join(
            f"{b.harvest.field.name} ({b.kg_allocated} kg)" if b.kg_allocated else b.harvest.field.name
            for b in batches
        )

    def __str__(self):
        ref = self.reference_number or f"DEL-{self.id}"
        return f"{self.delivery_date} - {ref} ({self.kg_accepted} kg accepted)"


class DeliveryBatch(models.Model):
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE, related_name='batches')
    harvest = models.ForeignKey(Harvest, on_delete=models.PROTECT, related_name='delivery_allocations')
    bags_allocated = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    kg_allocated = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f"{self.delivery} <- {self.harvest.field.name} ({self.kg_allocated} kg)"


class DeliveryPayment(models.Model):
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE, related_name='payments')
    payment_date = models.DateField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['payment_date', 'id']

    def clean(self):
        if self.amount is not None and self.amount <= 0:
            raise ValidationError({'amount': 'Payment amount must be greater than zero.'})

    def save(self, *args, **kwargs):
        self.amount = quantize_2(Decimal(self.amount))
        super().save(*args, **kwargs)
        self._sync_delivery_totals()

    def delete(self, *args, **kwargs):
        delivery = self.delivery
        super().delete(*args, **kwargs)
        total_paid = delivery.payments.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')
        delivery.amount_paid = quantize_2(total_paid)
        delivery.save()

    def _sync_delivery_totals(self):
        total_paid = self.delivery.payments.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')
        self.delivery.amount_paid = quantize_2(total_paid)
        self.delivery.save()

    def __str__(self):
        return f"{self.payment_date} - KES {self.amount:,.2f}"


class BackupLog(models.Model):
    TYPE_CHOICES = [
        ('MANUAL_XLSX', 'Manual Excel download'),
        ('PRE_RESTORE', 'Pre-restore safety backup'),
        ('RESTORE', 'Restored from Excel'),
    ]
    season = models.ForeignKey(Season, on_delete=models.CASCADE, related_name='backup_logs')
    backup_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='MANUAL_XLSX')
    status = models.CharField(max_length=30, default='Complete')
    filename = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.created_at:%d/%m/%Y %H:%M} - {self.get_backup_type_display()}"
