from django import forms
from .models import (
    Farm, Field, Crop, Season,
    Expense, InputItem, InputPurchase, InputUsage,
    FarmActivity, Harvest, Delivery, DeliveryPayment,
)


INPUT_CLS = 'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-farm-600 bg-white'
CHECK_CLS = 'h-4 w-4 rounded border-slate-300 text-farm-600 focus:ring-farm-600'


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = [
            'date', 'description', 'category', 'field',
            'quantity', 'unit', 'package_size', 'package_unit',
            'unit_price', 'supplier', 'amount_paid',
            'add_to_inventory', 'stock_item', 'receipt', 'notes',
        ]
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': INPUT_CLS}),
            'description': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'e.g. DAN fertiliser'}),
            'category': forms.Select(attrs={'class': INPUT_CLS}),
            'field': forms.Select(attrs={'class': INPUT_CLS}),
            'quantity': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'unit': forms.Select(attrs={'class': INPUT_CLS}),
            'package_size': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'package_unit': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'kg / litres'}),
            'unit_price': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0'}),
            'supplier': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'Optional supplier'}),
            'amount_paid': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0'}),
            'add_to_inventory': forms.CheckboxInput(attrs={'class': CHECK_CLS}),
            'stock_item': forms.Select(attrs={'class': INPUT_CLS}),
            'notes': forms.Textarea(attrs={'class': INPUT_CLS, 'rows': 2}),
        }

    def __init__(self, *args, season=None, **kwargs):
        super().__init__(*args, **kwargs)
        if season:
            self.fields['field'].queryset = Field.objects.filter(farm=season.farm, is_active=True)
            self.fields['stock_item'].queryset = InputItem.objects.filter(season=season)
        self.fields['field'].required = False
        self.fields['field'].empty_label = 'Whole Farm / General'
        self.fields['stock_item'].required = False
        self.fields['stock_item'].empty_label = 'Auto-create / match by item name'


class InputItemForm(forms.ModelForm):
    class Meta:
        model = InputItem
        fields = ['name', 'category', 'unit', 'low_stock_threshold']
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'e.g. DAN, DAP, Barley seed'}),
            'category': forms.Select(attrs={'class': INPUT_CLS}),
            'unit': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'kg / litres'}),
            'low_stock_threshold': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0'}),
        }


class InputPurchaseForm(forms.ModelForm):
    class Meta:
        model = InputPurchase
        fields = ['input_item', 'purchase_date', 'quantity_purchased', 'package_size', 'notes']
        widgets = {
            'input_item': forms.Select(attrs={'class': INPUT_CLS}),
            'purchase_date': forms.DateInput(attrs={'type': 'date', 'class': INPUT_CLS}),
            'quantity_purchased': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'package_size': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'notes': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'Optional note'}),
        }

    def __init__(self, *args, season=None, **kwargs):
        super().__init__(*args, **kwargs)
        if season:
            self.fields['input_item'].queryset = InputItem.objects.filter(season=season)


class InputUsageForm(forms.ModelForm):
    class Meta:
        model = InputUsage
        fields = ['input_item', 'date_used', 'quantity_used', 'field', 'activity', 'notes']
        widgets = {
            'input_item': forms.Select(attrs={'class': INPUT_CLS}),
            'date_used': forms.DateInput(attrs={'type': 'date', 'class': INPUT_CLS}),
            'quantity_used': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'field': forms.Select(attrs={'class': INPUT_CLS}),
            'activity': forms.Select(attrs={'class': INPUT_CLS}),
            'notes': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'Optional note'}),
        }

    def __init__(self, *args, season=None, **kwargs):
        super().__init__(*args, **kwargs)
        if season:
            self.fields['input_item'].queryset = InputItem.objects.filter(season=season)
            self.fields['field'].queryset = Field.objects.filter(farm=season.farm, is_active=True)
            self.fields['activity'].queryset = FarmActivity.objects.filter(season=season)
        self.fields['field'].required = False
        self.fields['field'].empty_label = 'Whole Farm'
        self.fields['activity'].required = False
        self.fields['activity'].empty_label = 'None (Standalone)'


class FarmActivityForm(forms.ModelForm):
    input_item = forms.ModelChoiceField(
        queryset=InputItem.objects.none(),
        required=False,
        empty_label='None',
        label='Input used (from stock)',
        widget=forms.Select(attrs={'class': INPUT_CLS}),
    )
    input_quantity_used = forms.DecimalField(
        required=False,
        min_value=0.01,
        decimal_places=2,
        label='Input qty used',
        widget=forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01', 'placeholder': 'e.g. 75'}),
    )

    class Meta:
        model = FarmActivity
        fields = [
            'date', 'activity_type', 'fields', 'area_covered_acres',
            'labour_or_machinery', 'linked_expense', 'cost_split_mode',
            'status', 'photo', 'notes',
        ]
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': INPUT_CLS}),
            'activity_type': forms.Select(attrs={'class': INPUT_CLS}),
            'fields': forms.SelectMultiple(attrs={'class': INPUT_CLS, 'size': '4'}),
            'area_covered_acres': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0'}),
            'labour_or_machinery': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'e.g. Tractor hire, 3 workers'}),
            'linked_expense': forms.Select(attrs={'class': INPUT_CLS}),
            'cost_split_mode': forms.Select(attrs={'class': INPUT_CLS}),
            'status': forms.Select(attrs={'class': INPUT_CLS}),
            'notes': forms.Textarea(attrs={'class': INPUT_CLS, 'rows': 2}),
        }

    def __init__(self, *args, season=None, **kwargs):
        super().__init__(*args, **kwargs)
        if season:
            self.fields['fields'].queryset = Field.objects.filter(farm=season.farm, is_active=True)
            self.fields['input_item'].queryset = InputItem.objects.filter(season=season)
            self.fields['linked_expense'].queryset = Expense.objects.filter(season=season)
        self.fields['fields'].required = False
        self.fields['fields'].label = 'Acres covered (hold Ctrl for multiple)'
        self.fields['linked_expense'].required = False
        self.fields['linked_expense'].empty_label = 'No linked expense'
        self.fields['linked_expense'].label = 'Labour / machinery expense'

    def clean(self):
        cleaned = super().clean()
        item = cleaned.get('input_item')
        qty = cleaned.get('input_quantity_used')
        if item and not qty:
            self.add_error('input_quantity_used', 'Enter quantity used for the selected input.')
        elif qty and not item:
            self.add_error('input_item', 'Select an input item from stock.')
        elif item and qty and qty > item.remaining_stock:
            self.add_error(
                'input_quantity_used',
                f"Cannot use {qty} {item.unit} of {item.name}: only {item.remaining_stock} {item.unit} available in stock.",
            )
        return cleaned


class HarvestForm(forms.ModelForm):
    class Meta:
        model = Harvest
        fields = ['date', 'field', 'bags_harvested', 'bag_size_kg', 'moisture_percent', 'notes']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': INPUT_CLS}),
            'field': forms.Select(attrs={'class': INPUT_CLS}),
            'bags_harvested': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'bag_size_kg': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'moisture_percent': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.1', 'min': '0', 'max': '100', 'placeholder': 'Optional %'}),
            'notes': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'e.g. First harvest stage'}),
        }

    def __init__(self, *args, season=None, **kwargs):
        super().__init__(*args, **kwargs)
        if season:
            self.fields['field'].queryset = Field.objects.filter(farm=season.farm, is_active=True)
            if not self.instance.pk:
                self.fields['bag_size_kg'].initial = season.crop.default_bag_size_kg


class DeliveryPaymentForm(forms.ModelForm):
    class Meta:
        model = DeliveryPayment
        fields = ['payment_date', 'amount', 'reference', 'notes']
        widgets = {
            'payment_date': forms.DateInput(attrs={'type': 'date', 'class': INPUT_CLS}),
            'amount': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'reference': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'e.g. EFT / MPESA ref'}),
            'notes': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'Optional note'}),
        }


class DeliveryForm(forms.ModelForm):
    class Meta:
        model = Delivery
        fields = [
            'delivery_date', 'reference_number', 'bags_delivered',
            'total_kg_delivered', 'kg_accepted', 'rejection_reason',
            'price_per_kg', 'amount_paid', 'notes',
        ]
        widgets = {
            'delivery_date': forms.DateInput(attrs={'type': 'date', 'class': INPUT_CLS}),
            'reference_number': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'EAML Receipt / Waybill No.'}),
            'bags_delivered': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0'}),
            'total_kg_delivered': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'kg_accepted': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0'}),
            'rejection_reason': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'e.g. High moisture, foreign matter'}),
            'price_per_kg': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0'}),
            'amount_paid': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0'}),
            'notes': forms.Textarea(attrs={'class': INPUT_CLS, 'rows': 2}),
        }


class FarmForm(forms.ModelForm):
    class Meta:
        model = Farm
        fields = ['name', 'location', 'total_acres', 'overdue_days']
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CLS}),
            'location': forms.TextInput(attrs={'class': INPUT_CLS}),
            'total_acres': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'overdue_days': forms.NumberInput(attrs={'class': INPUT_CLS, 'min': '1'}),
        }


class FieldForm(forms.ModelForm):
    class Meta:
        model = Field
        fields = ['name', 'size_acres', 'notes', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'e.g. Acre 9'}),
            'size_acres': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'notes': forms.TextInput(attrs={'class': INPUT_CLS}),
            'is_active': forms.CheckboxInput(attrs={'class': CHECK_CLS}),
        }


class SeasonForm(forms.ModelForm):
    class Meta:
        model = Season
        fields = ['crop', 'name', 'cultivated_acres', 'target_buyer', 'expected_price_per_kg', 'start_date', 'end_date', 'is_active']
        widgets = {
            'crop': forms.Select(attrs={'class': INPUT_CLS}),
            'name': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'e.g. 2027 Short Rains'}),
            'cultivated_acres': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0.01'}),
            'target_buyer': forms.TextInput(attrs={'class': INPUT_CLS}),
            'expected_price_per_kg': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '0'}),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': INPUT_CLS}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': INPUT_CLS}),
            'is_active': forms.CheckboxInput(attrs={'class': CHECK_CLS}),
        }


class CropForm(forms.ModelForm):
    class Meta:
        model = Crop
        fields = ['name', 'default_bag_size_kg']
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CLS, 'placeholder': 'e.g. Wheat'}),
            'default_bag_size_kg': forms.NumberInput(attrs={'class': INPUT_CLS, 'step': '0.01', 'min': '1'}),
        }
