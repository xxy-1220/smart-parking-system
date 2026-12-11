"""
智慧停车管理系统 - 数据模型
7 张核心表：Vehicle, MonthlyCard, ParkingRecord, BillingRule, ParkingLot, Anomaly, OperationLog
"""
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import RegexValidator
from django.utils import timezone


# 车牌验证器（中国车牌格式）
PLATE_VALIDATOR = RegexValidator(
    regex=r'^[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼使领][A-Z][A-HJ-NP-Z0-9]{5,6}$',
    message='请输入有效的中国车牌号（如：京A12345）',
    code='invalid_plate',
)


class ParkingLot(models.Model):
    """车场信息"""
    name = models.CharField('车场名称', max_length=100)
    total_spots = models.IntegerField('总车位', default=100)
    address = models.CharField('地址', max_length=200, blank=True)
    is_active = models.BooleanField('启用', default=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '车场'
        verbose_name_plural = '车场管理'

    def __str__(self):
        return self.name


class Vehicle(models.Model):
    """车辆档案"""
    plate_number = models.CharField(
        '车牌号', max_length=10, unique=True, validators=[PLATE_VALIDATOR],
        help_text='例如：京A12345'
    )
    owner = models.CharField('车主姓名', max_length=50, blank=True)
    phone = models.CharField('手机号', max_length=20, blank=True)
    VEHICLE_TYPE_CHOICES = [
        ('sedan', '轿车'),
        ('suv', 'SUV'),
        ('truck', '货车'),
        ('bus', '客车'),
        ('electric', '电动车'),
        ('other', '其他'),
    ]
    vehicle_type = models.CharField('车型', max_length=20, choices=VEHICLE_TYPE_CHOICES, default='sedan')
    photo = models.ImageField('车辆照片', upload_to='vehicles/', blank=True, null=True)
    STATUS_CHOICES = [
        ('active', '正常'),
        ('disabled', '禁用'),
    ]
    status = models.CharField('状态', max_length=10, choices=STATUS_CHOICES, default='active')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '车辆'
        verbose_name_plural = '车辆档案'

    def __str__(self):
        return f'{self.plate_number} - {self.owner}'

    @property
    def has_valid_monthly_card(self):
        """是否有有效月卡"""
        today = timezone.now().date()
        return self.monthlycard_set.filter(
            status='active',
            start_date__lte=today,
            end_date__gte=today,
        ).exists()


class MonthlyCard(models.Model):
    """月卡管理"""
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, verbose_name='关联车辆')
    card_number = models.CharField('月卡号', max_length=30, unique=True, blank=True)
    start_date = models.DateField('生效日期')
    end_date = models.DateField('到期日期')
    amount = models.DecimalField('金额(元)', max_digits=10, decimal_places=2, default=0)
    STATUS_CHOICES = [
        ('active', '有效'),
        ('expired', '已过期'),
        ('disabled', '已停用'),
    ]
    status = models.CharField('状态', max_length=10, choices=STATUS_CHOICES, default='active')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    operator = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='经办人')

    class Meta:
        verbose_name = '月卡'
        verbose_name_plural = '月卡管理'
        ordering = ['-end_date']

    def __str__(self):
        return f'{self.card_number or self.vehicle.plate_number} ({self.start_date} ~ {self.end_date})'

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': '到期日期不能早于生效日期'})

    def save(self, *args, **kwargs):
        if not self.card_number:
            import uuid
            self.card_number = f'MC{uuid.uuid4().hex[:10].upper()}'
        super().save(*args, **kwargs)


class BillingRule(models.Model):
    """计费规则"""
    name = models.CharField('规则名称', max_length=50, default='默认规则')
    parking_lot = models.ForeignKey(ParkingLot, on_delete=models.CASCADE, verbose_name='适用车场', null=True, blank=True)
    free_minutes = models.IntegerField('免费时长(分钟)', default=15)
    first_hour_price = models.DecimalField('首小时单价(元)', max_digits=6, decimal_places=2, default=5)
    following_price_per_hour = models.DecimalField('后续单价(元/小时)', max_digits=6, decimal_places=2, default=2)
    round_up_unit = models.IntegerField('向上取整单位(分钟)', default=15)
    daily_cap = models.DecimalField('单日封顶(元)', max_digits=6, decimal_places=2, default=30)
    is_default = models.BooleanField('是否默认', default=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '计费规则'
        verbose_name_plural = '计费规则管理'

    def __str__(self):
        return self.name


class ParkingRecord(models.Model):
    """停车记录"""
    STATUS_CHOICES = [
        ('parking', '在场'),
        ('charged', '已收费'),
        ('free', '免费'),
        ('monthly', '月卡'),
        ('anomaly', '异常'),
    ]
    plate_number = models.CharField('车牌号', max_length=10, validators=[PLATE_VALIDATOR])
    vehicle = models.ForeignKey(Vehicle, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='关联车辆')
    parking_lot = models.ForeignKey(ParkingLot, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='车场')
    entry_time = models.DateTimeField('入场时间')
    exit_time = models.DateTimeField('出场时间', null=True, blank=True)
    duration_minutes = models.IntegerField('停车时长(分钟)', default=0)
    amount = models.DecimalField('应收金额(元)', max_digits=10, decimal_places=2, default=0)
    billing_detail = models.TextField('计费明细', blank=True)
    status = models.CharField('状态', max_length=10, choices=STATUS_CHOICES, default='parking')
    entry_image = models.ImageField('入口抓拍图', upload_to='captures/', blank=True, null=True)
    exit_image = models.ImageField('出口抓拍图', upload_to='captures/', blank=True, null=True)
    entry_confidence = models.FloatField('入场识别置信度', default=0)
    exit_confidence = models.FloatField('出场识别置信度', default=0)
    SOURCE_CHOICES = [
        ('camera', '摄像头识别'),
        ('manual', '人工录入'),
    ]
    source = models.CharField('来源', max_length=10, choices=SOURCE_CHOICES, default='camera')
    operator = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='操作员')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '停车记录'
        verbose_name_plural = '停车记录台账'
        ordering = ['-entry_time']

    def __str__(self):
        return f'{self.plate_number} - {self.entry_time.strftime("%Y-%m-%d %H:%M")}'

    @property
    def status_display_cn(self):
        return dict(self.STATUS_CHOICES).get(self.status, self.status)


class Anomaly(models.Model):
    """异常台账"""
    ANOMALY_TYPES = [
        ('no_entry', '无入场记录'),
        ('duplicate_entry', '重复入场'),
        ('timeout_exit', '超时未出场'),
        ('low_confidence', '识别低置信度'),
        ('lot_full', '车位已满'),
    ]
    record = models.ForeignKey(ParkingRecord, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='关联记录')
    plate_number = models.CharField('车牌号', max_length=10, validators=[PLATE_VALIDATOR])
    anomaly_type = models.CharField('异常类型', max_length=20, choices=ANOMALY_TYPES)
    description = models.TextField('说明', blank=True)
    is_resolved = models.BooleanField('是否已处理', default=False)
    resolver = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='处理人')
    resolved_at = models.DateTimeField('处理时间', null=True, blank=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '异常'
        verbose_name_plural = '异常台账'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.plate_number} - {dict(self.ANOMALY_TYPES).get(self.anomaly_type, self.anomaly_type)}'


class OperationLog(models.Model):
    """操作日志"""
    operator = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name='操作人')
    action = models.CharField('动作', max_length=50)
    target_type = models.CharField('对象类型', max_length=50, blank=True)
    target_id = models.CharField('对象ID', max_length=50, blank=True)
    detail = models.TextField('明细', blank=True)
    ip_address = models.GenericIPAddressField('IP地址', null=True, blank=True)
    created_at = models.DateTimeField('时间', auto_now_add=True)

    class Meta:
        verbose_name = '操作日志'
        verbose_name_plural = '操作日志'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.operator} - {self.action} - {self.created_at}'
