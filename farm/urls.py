from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('switch-season/', views.switch_season, name='switch_season'),

    # Expenses
    path('expenses/', views.expense_list, name='expense_list'),
    path('expenses/add/', views.expense_batch_add, name='expense_batch_add'),
    path('expenses/<int:pk>/edit/', views.expense_edit, name='expense_edit'),
    path('expenses/<int:pk>/delete/', views.expense_delete, name='expense_delete'),

    # Inputs Inventory
    path('inputs/', views.inputs_list, name='inputs_list'),
    path('inputs/purchase/<int:pk>/delete/', views.input_purchase_delete, name='input_purchase_delete'),
    path('inputs/usage/<int:pk>/edit/', views.input_usage_edit, name='input_usage_edit'),
    path('inputs/usage/<int:pk>/delete/', views.input_usage_delete, name='input_usage_delete'),

    # Farm Activities
    path('activities/', views.activity_list, name='activity_list'),
    path('activities/calendar/', views.activity_calendar, name='activity_calendar'),
    path('activities/<int:pk>/edit/', views.activity_edit, name='activity_edit'),
    path('activities/<int:pk>/delete/', views.activity_delete, name='activity_delete'),

    # Harvests
    path('harvests/', views.harvest_list, name='harvest_list'),
    path('harvests/<int:pk>/edit/', views.harvest_edit, name='harvest_edit'),
    path('harvests/<int:pk>/delete/', views.harvest_delete, name='harvest_delete'),

    # EAML Deliveries
    path('deliveries/', views.delivery_list, name='delivery_list'),
    path('deliveries/add/', views.delivery_add, name='delivery_add'),
    path('deliveries/<int:pk>/edit/', views.delivery_edit, name='delivery_edit'),
    path('deliveries/<int:pk>/delete/', views.delivery_delete, name='delivery_delete'),
    path('deliveries/<int:pk>/payments/', views.delivery_payments, name='delivery_payments'),
    path('deliveries/<int:pk>/payments/<int:payment_pk>/delete/', views.delivery_payment_delete, name='delivery_payment_delete'),

    # Payments Overview
    path('payments/', views.payments_overview, name='payments_overview'),

    # Reports & Exports
    path('reports/', views.reports, name='reports'),
    path('reports/export/xlsx/', views.export_xlsx, name='export_xlsx'),
    path('reports/export/csv/', views.export_csv, name='export_csv'),

    # Settings
    path('settings/', views.settings_page, name='settings_page'),
]
