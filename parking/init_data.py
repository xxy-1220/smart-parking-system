"""
初始化脚本 - 创建默认用户、车场、计费规则
运行: python manage.py shell < parking/init_data.py
或: 复制下面内容到 python manage.py shell 中执行
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.contrib.auth.models import User
from parking.models import ParkingLot, BillingRule, Vehicle

# 创建超级用户
if not User.objects.filter(username='admin').exists():
    User.objects.create_superuser('admin', 'admin@example.com', 'admin123')
    print('✓ 创建超级用户: admin / admin123')
else:
    print('✓ admin 用户已存在')

# 创建收费员
if not User.objects.filter(username='operator').exists():
    User.objects.create_user('operator', 'operator@example.com', 'operator123')
    print('✓ 创建收费员: operator / operator123')

# 创建默认车场
if not ParkingLot.objects.filter(name='主车场').exists():
    pl = ParkingLot.objects.create(name='主车场', total_spots=200, address='校园/园区停车场', is_active=True)
    print('✓ 创建默认车场: 主车场 (200车位)')
else:
    pl = ParkingLot.objects.filter(name='主车场').first()
    print('✓ 主车场已存在')

# 创建默认计费规则
if not BillingRule.objects.filter(is_default=True).exists():
    rule = BillingRule.objects.create(
        name='默认计费规则',
        parking_lot=pl,
        free_minutes=15,
        first_hour_price=5.0,
        following_price_per_hour=2.0,
        round_up_unit=15,
        daily_cap=30.0,
        is_default=True,
    )
    print('✓ 创建默认计费规则')
else:
    print('✓ 默认计费规则已存在')

# 创建示例车辆
sample_plates = [
    ('京A12345', '张三', '13800138001', 'sedan'),
    ('沪B88888', '李四', '13900139002', 'suv'),
    ('粤C22222', '王五', '13700137003', 'electric'),
    ('浙D66666', '赵六', '13600136004', 'sedan'),
]
for plate, owner, phone, vtype in sample_plates:
    if not Vehicle.objects.filter(plate_number=plate).exists():
        Vehicle.objects.create(plate_number=plate, owner=owner, phone=phone, vehicle_type=vtype, status='active')
        print(f'✓ 创建示例车辆: {plate} ({owner})')

print('\n✅ 初始化完成！可用账号:')
print('  管理员: admin / admin123')
print('  收费员: operator / operator123')
