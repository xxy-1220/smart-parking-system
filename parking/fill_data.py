"""
填充测试数据脚本 - 大量模拟数据
运行: python manage.py shell < parking/fill_data.py
"""
import os, random, django
from datetime import datetime, timedelta, date

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.contrib.auth.models import User
from parking.models import (
    Vehicle, MonthlyCard, ParkingRecord, BillingRule,
    ParkingLot, Anomaly, OperationLog,
)

print('=== 开始填充测试数据 ===\n')

# 1. 扩展车场
pl, _ = ParkingLot.objects.get_or_create(name='主车场', defaults={'total_spots': 200, 'address': '校园南门'})
pl2, _ = ParkingLot.objects.get_or_create(name='东区车场', defaults={'total_spots': 150, 'address': '校园东门'})

# 2. 大量车辆
PROVINCES = ['京','沪','粤','浙','苏','鲁','豫','川','鄂','湘','闽','皖','冀','辽','黑','陕','津','渝']
LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ'
DIGITS = '0123456789'
TYPES = ['sedan','sedan','sedan','suv','suv','electric','truck','bus','other']
STATUSES = [('active','正常'),('active','正常'),('active','正常'),('disabled','禁用')]

OWNERS = ['张三','李四','王五','赵六','钱七','孙八','周九','吴十','郑十一','王十二',
          '陈明','刘洋','杨帆','黄磊','周涛','吴彦祖','刘德华','周杰伦','林俊杰','王力宏',
          '王思聪','马云','马化腾','张一鸣','雷军','李彦宏','丁磊','张朝阳','刘强东','黄峥']

random.seed(42)  # 固定种子方便复现

created_vehicles = 0
for i in range(100):
    while True:
        province = random.choice(PROVINCES)
        letter = random.choice(LETTERS)
        tail_len = random.choices([5, 6], weights=[0.85, 0.15])[0]
        tail = ''.join(random.choice(DIGITS + LETTERS) for _ in range(tail_len))
        plate = f'{province}{letter}{tail}'
        if not Vehicle.objects.filter(plate_number=plate).exists():
            break
    vtype = random.choice(TYPES)
    owner = random.choice(OWNERS)
    phone = f'138{random.randint(10000000, 99999999)}'
    Vehicle.objects.create(
        plate_number=plate,
        owner=owner,
        phone=phone,
        vehicle_type=vtype,
        status=random.choice(STATUSES)[0],
    )
    created_vehicles += 1

print(f'✓ 创建 {created_vehicles} 辆车辆')

# 3. 月卡
vehicles = list(Vehicle.objects.filter(status='active'))
created_cards = 0
for v in random.sample(vehicles, min(30, len(vehicles))):
    today = date.today()
    start = today - timedelta(days=random.randint(0, 30))
    end = start + timedelta(days=random.randint(30, 365))
    MonthlyCard.objects.create(
        vehicle=v,
        start_date=start,
        end_date=end,
        amount=random.choice([100, 150, 200, 300, 500]),
        status='active',
    )
    created_cards += 1

print(f'✓ 创建 {created_cards} 张月卡')

# 4. 停车记录（大量历史 + 在场）
now = datetime.now()
operators = list(User.objects.all())
rec_count = 0

# 在场车辆（今天入场未出场）
parking_now = random.sample(vehicles, min(15, len(vehicles)))
for v in parking_now:
    if ParkingRecord.objects.filter(vehicle=v, status='parking').exists():
        continue
    entry_time = now - timedelta(minutes=random.randint(15, 300))
    source = random.choice(['camera','camera','camera','manual'])
    ParkingRecord.objects.create(
        plate_number=v.plate_number,
        vehicle=v,
        parking_lot=random.choice([pl, pl2]),
        entry_time=entry_time,
        status='parking',
        entry_confidence=round(random.uniform(0.75, 0.99), 2),
        source=source,
        operator=random.choice(operators),
    )
    rec_count += 1

# 历史记录（过去 30 天）
for day_offset in range(30):
    day = now - timedelta(days=day_offset)
    daily_count = random.randint(15, 40)
    for _ in range(daily_count):
        v = random.choice(vehicles)
        # 避免重复在场
        if ParkingRecord.objects.filter(vehicle=v, entry_time__date=day.date(), exit_time__isnull=True).exists():
            continue

        entry_hour = random.randint(7, 22)
        entry_min = random.choice([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55])
        entry_time = day.replace(hour=entry_hour, minute=entry_min, second=random.randint(0, 59))

        stay_minutes = random.choice(list(range(5, 720, 5)))
        exit_time = entry_time + timedelta(minutes=stay_minutes)

        # 计算费用（使用默认规则）
        from parking.utils.billing import calculate_parking_fee, check_monthly_card_free
        is_monthly = check_monthly_card_free(v, exit_time)
        if is_monthly:
            amount = 0
            detail = '月卡免费'
            status = 'monthly'
        else:
            amount, minutes, detail = calculate_parking_fee(entry_time, exit_time)
            status = 'free' if amount == 0 else 'charged'

        source = random.choice(['camera','camera','camera','camera','manual'])
        ParkingRecord.objects.create(
            plate_number=v.plate_number,
            vehicle=v,
            parking_lot=random.choice([pl, pl2]),
            entry_time=entry_time,
            exit_time=exit_time,
            duration_minutes=minutes if not is_monthly else stay_minutes,
            amount=amount,
            billing_detail=detail,
            status=status,
            entry_confidence=round(random.uniform(0.55, 0.99), 2),
            exit_confidence=round(random.uniform(0.55, 0.99), 2),
            source=source,
            operator=random.choice(operators),
        )
        rec_count += 1

print(f'✓ 创建 {rec_count} 条停车记录')

# 5. 异常数据
anomaly_types = ['no_entry','duplicate_entry','lot_full','low_confidence','timeout_exit']
recorded = ParkingRecord.objects.all()
created_anomalies = 0

for _ in range(15):
    plate_v = random.choice(vehicles)
    a_type = random.choice(anomaly_types)
    if a_type == 'no_entry':
        desc = f'出场识别 {plate_v.plate_number}，未找到入场记录'
    elif a_type == 'duplicate_entry':
        desc = f'{plate_v.plate_number} 已在场，再次入场'
    elif a_type == 'lot_full':
        desc = f'车位已满，拒绝 {plate_v.plate_number} 入场'
    elif a_type == 'low_confidence':
        desc = f'{plate_v.plate_number} 识别置信度过低'
    else:
        desc = f'{plate_v.plate_number} 已在场超过24小时未出场'

    record = random.choice(recorded) if recorded.exists() else None
    resolved = random.choice([True, False, False, False])

    Anomaly.objects.create(
        record=record,
        plate_number=plate_v.plate_number,
        anomaly_type=a_type,
        description=desc,
        is_resolved=resolved,
        resolver=random.choice(operators) if resolved else None,
        resolved_at=now - timedelta(days=random.randint(0, 7)) if resolved else None,
        created_at=now - timedelta(days=random.randint(0, 10)),
    )
    created_anomalies += 1

print(f'✓ 创建 {created_anomalies} 条异常记录')

# 6. 操作日志（从现有记录生成一些）
actions = ['创建车辆','编辑车辆','删除车辆','创建月卡','删除月卡','车辆入场','车辆出场','导出记录','处理异常','登录系统']
for _ in range(50):
    OperationLog.objects.create(
        operator=random.choice(operators),
        action=random.choice(actions),
        target_type=random.choice(['Vehicle','MonthlyCard','ParkingRecord','Anomaly']),
        target_id=str(random.randint(1, 100)),
        detail='自动生成的测试日志',
        ip_address=f'192.168.1.{random.randint(1, 254)}',
        created_at=now - timedelta(hours=random.randint(0, 200)),
    )

print('✓ 创建 50 条操作日志')

print(f'\n=== 数据填充完成 ===')
print(f'车辆总数: {Vehicle.objects.count()}')
print(f'月卡总数: {MonthlyCard.objects.count()}')
print(f'停车记录: {ParkingRecord.objects.count()}')
print(f'在场车辆: {ParkingRecord.objects.filter(status="parking").count()}')
print(f'异常总数: {Anomaly.objects.count()}')
print(f'待处理异常: {Anomaly.objects.filter(is_resolved=False).count()}')
