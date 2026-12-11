"""
Parking 应用 URL 配置
按功能模块分组
"""
from django.urls import path
from . import views

urlpatterns = [
    # === 认证 ===
    path('login/', views.login_view, name='login'),
    path('login/captcha/', views.captcha, name='captcha'),
    path('logout/', views.logout_view, name='logout'),

    # === 首页/看板 ===
    path('', views.index_redirect, name='home'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('dashboard/api/stats/', views.dashboard_stats, name='dashboard_stats'),

    # === 车辆档案 ===
    path('vehicles/', views.vehicle_list, name='vehicle_list'),
    path('vehicles/api/list/', views.vehicle_api_list, name='vehicle_api_list'),
    path('vehicles/api/save/', views.vehicle_api_save, name='vehicle_api_save'),
    path('vehicles/api/delete/', views.vehicle_api_delete, name='vehicle_api_delete'),
    path('vehicles/api/<int:pk>/', views.vehicle_api_detail, name='vehicle_api_detail'),

    # === 月卡管理 ===
    path('monthly-cards/', views.monthly_card_list, name='monthly_card_list'),
    path('monthly-cards/api/list/', views.monthly_card_api_list, name='monthly_card_api_list'),
    path('monthly-cards/api/save/', views.monthly_card_api_save, name='monthly_card_api_save'),
    path('monthly-cards/api/delete/', views.monthly_card_api_delete, name='monthly_card_api_delete'),
    path('monthly-cards/api/import/', views.monthly_card_api_import, name='monthly_card_api_import'),

    # === 车场与计费规则 ===
    path('parking-lots/', views.parking_lot_list, name='parking_lot_list'),
    path('parking-lots/api/save/', views.parking_lot_api_save, name='parking_lot_api_save'),
    path('billing-rules/', views.billing_rule_list, name='billing_rule_list'),
    path('billing-rules/api/save/', views.billing_rule_api_save, name='billing_rule_api_save'),

    # === 车辆入场 ===
    path('entry/', views.entry_page, name='entry_page'),
    path('entry/api/recognize/', views.entry_api_recognize, name='entry_api_recognize'),
    path('entry/api/confirm/', views.entry_api_confirm, name='entry_api_confirm'),

    # === 车辆出场 ===
    path('exit/', views.exit_page, name='exit_page'),
    path('exit/api/recognize/', views.exit_api_recognize, name='exit_api_recognize'),
    path('exit/api/settle/', views.exit_api_settle, name='exit_api_settle'),

    # === 停车记录台账 ===
    path('records/', views.record_list, name='record_list'),
    path('records/api/list/', views.record_api_list, name='record_api_list'),
    path('records/api/export/', views.record_api_export, name='record_api_export'),
    path('records/api/<int:pk>/settle-manual/', views.record_api_settle_manual, name='record_api_settle_manual'),
    path('records/api/<int:pk>/delete/', views.record_api_delete, name='record_api_delete'),

    # === 异常台账 ===
    path('anomalies/', views.anomaly_list, name='anomaly_list'),
    path('anomalies/api/list/', views.anomaly_api_list, name='anomaly_api_list'),
    path('anomalies/api/resolve/', views.anomaly_api_resolve, name='anomaly_api_resolve'),

    # === 操作日志 ===
    path('logs/', views.log_list, name='log_list'),
    path('logs/api/list/', views.log_api_list, name='log_api_list'),
]
