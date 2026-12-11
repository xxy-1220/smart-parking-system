"""
Django 表单定义
所有表单使用 ModelForm + 自定义校验
"""
from django import forms
from parking.models import Vehicle, MonthlyCard, ParkingRecord, BillingRule, ParkingLot


class VehicleForm(forms.ModelForm):
    """车辆档案表单（新增/编辑共用）"""

    class Meta:
        model = Vehicle
        fields = ['plate_number', 'owner', 'phone', 'vehicle_type', 'photo', 'status']
        widgets = {
            'plate_number': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '例如：京A12345',
                'id': 'id_plate_number',
            }),
            'owner': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '车主姓名',
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '手机号',
            }),
            'vehicle_type': forms.Select(attrs={
                'class': 'form-select',
            }),
            'photo': forms.ClearableFileInput(attrs={
                'class': 'form-control',
            }),
            'status': forms.Select(attrs={
                'class': 'form-select',
            }),
        }

    def clean_plate_number(self):
        """标准化车牌号（转大写去空格）"""
        plate = self.cleaned_data.get('plate_number', '')
        from parking.utils.plate import normalize_plate, validate_plate_format
        plate = normalize_plate(plate)
        if not validate_plate_format(plate):
            raise forms.ValidationError('车牌号格式不正确，请输入有效的中国车牌号')
        return plate


class MonthlyCardForm(forms.ModelForm):
    """月卡表单"""

    class Meta:
        model = MonthlyCard
        fields = ['vehicle', 'start_date', 'end_date', 'amount', 'status']
        widgets = {
            'vehicle': forms.Select(attrs={
                'class': 'form-select',
            }),
            'start_date': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),
            'end_date': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),
            'amount': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
            }),
            'status': forms.Select(attrs={
                'class': 'form-select',
            }),
        }

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        if start_date and end_date and end_date < start_date:
            self.add_error('end_date', '到期日期不能早于生效日期')
        return cleaned_data


class MonthlyCardImportForm(forms.Form):
    """月卡 Excel 批量导入表单"""
    excel_file = forms.FileField(
        label='Excel 文件',
        help_text='支持 .xlsx 格式，表头：车牌号、生效日期、到期日期、金额',
        widget=forms.ClearableFileInput(attrs={
            'class': 'form-control',
            'accept': '.xlsx,.xls',
        })
    )


class ManualEntryForm(forms.Form):
    """人工补录入场时间表单"""
    plate_number = forms.CharField(label='车牌号', max_length=10)
    entry_time = forms.DateTimeField(
        label='入场时间',
        widget=forms.DateTimeInput(attrs={
            'type': 'datetime-local',
            'class': 'form-control',
        })
    )


class ManualConfirmPlateForm(forms.Form):
    """人工确认车牌表单"""
    plate_number = forms.CharField(label='车牌号', max_length=10)
    use_manual = forms.BooleanField(required=False, label='标记为人工录入')


class BillingRuleForm(forms.ModelForm):
    """计费规则表单"""

    class Meta:
        model = BillingRule
        fields = ['name', 'parking_lot', 'free_minutes', 'first_hour_price',
                  'following_price_per_hour', 'round_up_unit', 'daily_cap', 'is_default']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'parking_lot': forms.Select(attrs={'class': 'form-select'}),
            'free_minutes': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
            'first_hour_price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'following_price_per_hour': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'round_up_unit': forms.NumberInput(attrs={'class': 'form-control', 'min': '1'}),
            'daily_cap': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'is_default': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class ParkingLotForm(forms.ModelForm):
    """车场表单"""

    class Meta:
        model = ParkingLot
        fields = ['name', 'total_spots', 'address', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'total_spots': forms.NumberInput(attrs={'class': 'form-control', 'min': '1'}),
            'address': forms.TextInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
