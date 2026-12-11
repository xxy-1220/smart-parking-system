from django.contrib import admin
from parking.models import (
    Vehicle, MonthlyCard, ParkingRecord, BillingRule,
    ParkingLot, Anomaly, OperationLog,
)


@admin.register(ParkingLot)
class ParkingLotAdmin(admin.ModelAdmin):
    list_display = ('name', 'total_spots', 'address', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('name', 'address')


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ('plate_number', 'owner', 'phone', 'get_vehicle_type_display', 'status', 'created_at')
    list_filter = ('status', 'vehicle_type')
    search_fields = ('plate_number', 'owner', 'phone')
    list_per_page = 20


@admin.register(MonthlyCard)
class MonthlyCardAdmin(admin.ModelAdmin):
    list_display = ('card_number', 'vehicle', 'start_date', 'end_date', 'amount', 'status', 'operator')
    list_filter = ('status',)
    search_fields = ('card_number', 'vehicle__plate_number')
    autocomplete_fields = ('vehicle', 'operator')
    raw_id_fields = ('vehicle',)


@admin.register(BillingRule)
class BillingRuleAdmin(admin.ModelAdmin):
    list_display = ('name', 'parking_lot', 'free_minutes', 'first_hour_price', 'daily_cap', 'is_default')
    list_filter = ('is_default', 'parking_lot')


@admin.register(ParkingRecord)
class ParkingRecordAdmin(admin.ModelAdmin):
    list_display = ('plate_number', 'vehicle', 'entry_time', 'exit_time', 'duration_minutes', 'amount', 'status', 'operator')
    list_filter = ('status', 'source')
    search_fields = ('plate_number', 'vehicle__plate_number')
    date_hierarchy = 'entry_time'
    raw_id_fields = ('vehicle', 'operator')
    readonly_fields = ('created_at',)


@admin.register(Anomaly)
class AnomalyAdmin(admin.ModelAdmin):
    list_display = ('plate_number', 'anomaly_type', 'is_resolved', 'resolver', 'created_at')
    list_filter = ('anomaly_type', 'is_resolved')
    search_fields = ('plate_number', 'description')


@admin.register(OperationLog)
class OperationLogAdmin(admin.ModelAdmin):
    list_display = ('operator', 'action', 'target_type', 'target_id', 'ip_address', 'created_at')
    search_fields = ('action', 'operator__username', 'detail')
    date_hierarchy = 'created_at'
