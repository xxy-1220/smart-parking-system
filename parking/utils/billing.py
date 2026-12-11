"""
计费逻辑纯函数模块
所有计费规则封装在此模块，视图层不应写死规则
"""
from datetime import datetime, timedelta, date


def calculate_parking_fee(
    entry_time,
    exit_time,
    free_minutes=15,
    first_hour_price=5.0,
    following_price_per_hour=2.0,
    round_up_unit=15,
    daily_cap=30.0,
):
    """
    计算停车费用

    规则：
    - 免费 15 分钟
    - 首小时 5 元
    - 之后 2 元/小时
    - 按 15 分钟向上取整
    - 单日封顶 30 元
    - 跨天按自然日分别计算

    Args:
        entry_time: 入场时间 datetime
        exit_time: 出场时间 datetime
        free_minutes: 免费时长（分钟）
        first_hour_price: 首小时单价（元）
        following_price_per_hour: 后续单价（元/小时）
        round_up_unit: 向上取整单位（分钟）
        daily_cap: 单日封顶金额（元）

    Returns:
        tuple: (total_amount_decimal, total_minutes_int, detail_str)
    """
    # 计算总分钟数
    if exit_time <= entry_time:
        total_minutes = 0
    else:
        total_minutes = int((exit_time - entry_time).total_seconds() / 60)

    # 免费时段
    if total_minutes <= free_minutes:
        return 0, total_minutes, f'免费停车 {total_minutes} 分钟（≤{free_minutes} 分钟免费）'

    # 跨天分段计算
    days_segments = _split_by_natural_days(entry_time, exit_time)
    total_amount = 0
    details = []

    for seg_start, seg_end in days_segments:
        seg_minutes = int((seg_end - seg_start).total_seconds() / 60)
        if seg_minutes <= 0:
            continue

        # 每天单独计费，每天内都有免费时段（简化处理：只有第一天免费，后续天数不免费）
        is_first_day = (seg_start.date() == entry_time.date())
        seg_free = free_minutes if is_first_day else 0

        seg_amount = _calculate_single_day_fee(
            seg_minutes, seg_free, first_hour_price,
            following_price_per_hour, round_up_unit, daily_cap
        )
        total_amount += seg_amount

        day_str = seg_start.strftime('%Y-%m-%d')
        details.append(f'{day_str}: {seg_minutes} 分钟 → ¥{seg_amount:.2f}')

    detail = f'停车 {total_minutes} 分钟\n' + '\n'.join(details)

    return round(total_amount, 2), total_minutes, detail


def _split_by_natural_days(entry_time, exit_time):
    """
    将时间段按自然日分割
    """
    segments = []
    current = entry_time

    while current.date() < exit_time.date():
        next_day = datetime.combine(current.date() + timedelta(days=1), datetime.min.time())
        segments.append((current, next_day))
        current = next_day

    if current < exit_time:
        segments.append((current, exit_time))

    return segments


def _calculate_single_day_fee(
    minutes, free_minutes, first_hour_price,
    following_price_per_hour, round_up_unit, daily_cap
):
    """
    计算单日费用
    """
    if minutes <= free_minutes:
        return 0.0

    billable_minutes = minutes - free_minutes

    # 向上取整
    if round_up_unit > 0:
        billable_minutes = ((billable_minutes + round_up_unit - 1) // round_up_unit) * round_up_unit

    # 计算费用
    if billable_minutes <= 60:
        # 首小时内
        amount = first_hour_price
    else:
        # 首小时 + 后续时间
        first_hour = first_hour_price
        remaining_minutes = billable_minutes - 60
        remaining_hours = remaining_minutes / 60
        amount = first_hour + remaining_hours * following_price_per_hour

    # 每日封顶
    if daily_cap and amount > daily_cap:
        amount = daily_cap

    return round(amount, 2)


def check_monthly_card_free(vehicle, exit_time=None):
    """
    检查车辆是否在月卡有效期内（免费）

    Args:
        vehicle: Vehicle 实例
        exit_time: 出场时间（默认当前时间）

    Returns:
        bool: 是否免费
    """
    if exit_time is None:
        exit_time = datetime.now()

    today = exit_time.date()

    return vehicle.monthlycard_set.filter(
        status='active',
        start_date__lte=today,
        end_date__gte=today,
    ).exists()


def format_duration(minutes):
    """
    格式化时长显示

    Args:
        minutes: 总分钟数

    Returns:
        str: 如 "2小时30分钟" 或 "45分钟"
    """
    if minutes < 60:
        return f'{minutes}分钟'
    hours = minutes // 60
    mins = minutes % 60
    if mins == 0:
        return f'{hours}小时'
    return f'{hours}小时{mins}分钟'
