"""
智慧停车管理系统 - 视图层
所有业务逻辑，通过 utils 模块和 models 模块实现
"""
import os
import io
import uuid
import base64
import logging
from datetime import datetime, timedelta, date
from io import BytesIO

from django.conf import settings
from django.http import HttpResponse, JsonResponse, FileResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Count, Sum, Avg
from django.utils import timezone
from django.core.paginator import Paginator
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.core.files.base import ContentFile

from parking.models import (
    Vehicle, MonthlyCard, ParkingRecord, BillingRule,
    ParkingLot, Anomaly, OperationLog,
)
from parking.forms import (
    VehicleForm, MonthlyCardForm, MonthlyCardImportForm,
    ManualEntryForm, ManualConfirmPlateForm, BillingRuleForm, ParkingLotForm,
)
from parking.utils.response import api_success, api_error
from parking.utils.plate import recognize_plate, validate_plate_format, normalize_plate
from parking.utils.billing import (
    calculate_parking_fee, check_monthly_card_free, format_duration,
)
from parking.utils.logger_utils import log_operation

logger = logging.getLogger('parking')


# ============================================================
# 首页跳转
# ============================================================

def index_redirect(request):
    """根路径跳转到看板或登录页"""
    if request.user.is_authenticated:
        return redirect('dashboard')
    return redirect('login')


# ============================================================
# 用户认证
# ============================================================

def captcha(request):
    """生成图片验证码"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        # 简化版：用简单字符串代替图片
        import random
        import string
        code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
        request.session['captcha'] = code
        img = Image.new('RGB', (120, 40), color=(240, 240, 240))
        d = ImageDraw.Draw(img)
        d.text((30, 10), code, fill=(0, 100, 200))
        buf = BytesIO()
        img.save(buf, format='PNG')
        buf.seek(0)
        return HttpResponse(buf.getvalue(), content_type='image/png')

    import random
    import string

    # 生成4位验证码
    code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
    request.session['captcha'] = code

    # 创建验证码图片
    width, height = 120, 40
    img = Image.new('RGB', (width, height), color=(230, 230, 230))
    draw = ImageDraw.Draw(img)

    # 绘制字符
    colors = [(0, 0, 0), (50, 50, 150), (150, 50, 50), (50, 150, 50)]
    for i, ch in enumerate(code):
        x = 15 + i * 25
        y = random.randint(5, 15)
        draw.text((x, y), ch, fill=random.choice(colors))

    # 添加干扰线
    for _ in range(5):
        x1, y1 = random.randint(0, width), random.randint(0, height)
        x2, y2 = random.randint(0, width), random.randint(0, height)
        draw.line([(x1, y1), (x2, y2)], fill=(180, 180, 180), width=1)

    # 添加干扰点
    for _ in range(30):
        x, y = random.randint(0, width), random.randint(0, height)
        draw.point((x, y), fill=random.choice(colors))

    buf = BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return HttpResponse(buf.getvalue(), content_type='image/png')


def login_view(request):
    """登录页"""
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        captcha_input = request.POST.get('captcha', '').strip().upper()

        # 验证验证码
        session_captcha = request.session.get('captcha', '')
        if captcha_input != session_captcha:
            return render(request, 'auth/login.html', {
                'error': '验证码错误',
                'username': username,
            })

        # 验证用户
        user = authenticate(request, username=username, password=password)
        if user is None:
            return render(request, 'auth/login.html', {
                'error': '用户名或密码错误',
                'username': username,
            })

        login(request, user)
        log_operation(user, '登录', ip_address=request.META.get('REMOTE_ADDR'))
        return redirect('dashboard')

    return render(request, 'auth/login.html')


def logout_view(request):
    """注销"""
    if request.user.is_authenticated:
        log_operation(request.user, '注销', ip_address=request.META.get('REMOTE_ADDR'))
    logout(request)
    return redirect('login')


# ============================================================
# 数据统计看板
# ============================================================

@login_required
def dashboard(request):
    """看板页面"""
    return render(request, 'parking/dashboard.html')


@login_required
def dashboard_stats(request):
    """看板数据 API - 单次查询优化版"""
    today = timezone.now().date()
    now = timezone.now()
    start_30 = today - timedelta(days=30)
    start_7 = today - timedelta(days=6)

    # 一次查出所有近 30 天的记录（覆盖趋势 + 车型 + 指标卡）
    all_recent = list(ParkingRecord.objects.filter(
        entry_time__date__gte=start_30,
    ).only('id', 'entry_time', 'exit_time', 'amount', 'status', 'vehicle_id'))

    # 停车场数量
    parking_lot = ParkingLot.objects.filter(is_active=True).first()
    total_spots = parking_lot.total_spots if parking_lot else 100

    # 待处理异常
    pending_anomalies = Anomaly.objects.filter(is_resolved=False).count()

    # ------- 指标卡（从 all_recent 中筛选） -------
    today_entry_count = sum(1 for r in all_recent if r.entry_time.date() == today)
    today_exit_count = sum(1 for r in all_recent if r.exit_time and r.exit_time.date() == today)
    parking_count = ParkingRecord.objects.filter(status='parking').count()
    today_income = sum(float(r.amount or 0) for r in all_recent
                       if r.exit_time and r.exit_time.date() == today)
    occupancy_rate = round(parking_count / total_spots * 100, 1) if total_spots > 0 else 0

    # ------- 近7日趋势（在内存中按日期分组） -------
    # 先按 entry_date 和 exit_date 分别计数
    entry_by_day = {}
    exit_by_day = {}
    income_by_day = {}
    for r in all_recent:
        d_e = r.entry_time.date()
        d_x = r.exit_time.date() if r.exit_time else None
        entry_by_day[d_e] = entry_by_day.get(d_e, 0) + 1
        if d_x:
            exit_by_day[d_x] = exit_by_day.get(d_x, 0) + 1
            if r.amount:
                income_by_day[d_x] = income_by_day.get(d_x, 0) + float(r.amount)

    income_trend = []
    for i in range(6, -1, -1):
        day = today - timedelta(days=i)
        income_trend.append({
            'date': day.strftime('%m-%d'),
            'income': round(income_by_day.get(day, 0), 2),
            'entry_count': entry_by_day.get(day, 0),
            'exit_count': exit_by_day.get(day, 0),
        })

    # ------- 车型分布 -------
    # 需要 join vehicle_type，单独查一次
    from django.db.models import Count
    vehicle_type_stats = dict(ParkingRecord.objects.filter(
        entry_time__date__gte=start_30,
    ).exclude(vehicle__isnull=True).values_list('vehicle__vehicle_type').annotate(
        count=Count('id'),
    ).order_by('-count'))

    type_choices = dict(Vehicle.VEHICLE_TYPE_CHOICES)
    vehicle_type_dist = []
    for vt, cnt in vehicle_type_stats.items():
        if vt:
            vehicle_type_dist.append({
                'name': type_choices.get(vt, vt),
                'value': cnt,
            })

    # ------- 24小时分布 -------
    hourly_data = [0] * 24
    for r in all_recent:
        if r.entry_time.date() == today:
            h = r.entry_time.hour
            hourly_data[h] += 1

    return api_success({
        'metrics': {
            'today_entry': today_entry_count,
            'today_exit': today_exit_count,
            'parking_count': parking_count,
            'total_spots': total_spots,
            'occupancy_rate': occupancy_rate,
            'today_income': round(today_income, 2),
            'pending_anomalies': pending_anomalies,
        },
        'income_trend': income_trend,
        'vehicle_type_dist': vehicle_type_dist,
        'hourly_distribution': hourly_data,
    })


# ============================================================
# 车辆档案管理
# ============================================================

@login_required
def vehicle_list(request):
    return render(request, 'parking/vehicle_list.html')


@login_required
def vehicle_api_list(request):
    """车辆列表 JSON 接口（带搜索和分页）"""
    keyword = request.GET.get('keyword', '').strip()
    page = request.GET.get('page', 1)
    page_size = request.GET.get('page_size', 10)

    qs = Vehicle.objects.all().order_by('-created_at')

    if keyword:
        qs = qs.filter(
            Q(plate_number__icontains=keyword) |
            Q(owner__icontains=keyword) |
            Q(phone__icontains=keyword)
        )

    paginator = Paginator(qs, page_size)
    try:
        page_obj = paginator.page(page)
    except Exception:
        page_obj = paginator.page(1)

    # 批量查有效月卡，避免 N+1
    today = timezone.now().date()
    ids_on_page = [v.id for v in page_obj.object_list]
    card_ids = set(MonthlyCard.objects.filter(
        vehicle_id__in=ids_on_page,
        status='active',
        start_date__lte=today,
        end_date__gte=today,
    ).values_list('vehicle_id', flat=True))

    type_choices = dict(Vehicle.VEHICLE_TYPE_CHOICES)
    status_choices = dict(Vehicle.STATUS_CHOICES)

    data = [{
        'id': v.id,
        'plate_number': v.plate_number,
        'owner': v.owner,
        'phone': v.phone,
        'vehicle_type': type_choices.get(v.vehicle_type, v.vehicle_type),
        'status': status_choices.get(v.status, v.status),
        'photo_url': v.photo.url if v.photo else '',
        'has_monthly_card': v.id in card_ids,
        'created_at': v.created_at.strftime('%Y-%m-%d %H:%M'),
    } for v in page_obj.object_list]

    return api_success({
        'list': data,
        'total': paginator.count,
        'page': page_obj.number,
        'page_size': page_size,
        'total_pages': paginator.num_pages,
    })


@login_required
def vehicle_api_detail(request, pk):
    """单个车辆详情"""
    try:
        v = Vehicle.objects.get(pk=pk)
    except Vehicle.DoesNotExist:
        return api_error('车辆不存在')

    data = {
        'id': v.id,
        'plate_number': v.plate_number,
        'owner': v.owner,
        'phone': v.phone,
        'vehicle_type': v.vehicle_type,
        'status': v.status,
        'photo_url': v.photo.url if v.photo else '',
    }
    return api_success(data)


@login_required
@require_http_methods(['POST'])
def vehicle_api_save(request):
    """新增/编辑车辆"""
    data = request.POST.copy()
    photo_file = request.FILES.get('photo')
    vehicle_id = request.POST.get('id')

    if vehicle_id:
        # 编辑模式
        try:
            instance = Vehicle.objects.get(pk=int(vehicle_id))
        except Vehicle.DoesNotExist:
            return api_error('车辆不存在')
        form = VehicleForm(data, request.FILES, instance=instance)
    else:
        # 新增模式
        form = VehicleForm(data, request.FILES)

    if form.is_valid():
        vehicle = form.save()
        action = '编辑车辆' if vehicle_id else '新增车辆'
        log_operation(request.user, action, 'Vehicle', vehicle.id,
                     f'车牌: {vehicle.plate_number}',
                     ip_address=request.META.get('REMOTE_ADDR'))
        return api_success({'id': vehicle.id}, action + '成功')
    else:
        errors = {f: [str(e) for e in errs] for f, errs in form.errors.items()}
        return api_error('表单校验失败', errors=errors)


@login_required
@require_http_methods(['POST'])
def vehicle_api_delete(request):
    """删除车辆"""
    vehicle_id = request.POST.get('id')
    if not vehicle_id:
        return api_error('参数错误')

    try:
        vehicle = Vehicle.objects.get(pk=int(vehicle_id))
    except Vehicle.DoesNotExist:
        return api_error('车辆不存在')

    plate = vehicle.plate_number
    vehicle.delete()
    log_operation(request.user, '删除车辆', 'Vehicle', vehicle_id,
                  f'车牌: {plate}',
                  ip_address=request.META.get('REMOTE_ADDR'))
    return api_success(message='删除成功')


# ============================================================
# 月卡管理
# ============================================================

@login_required
def monthly_card_list(request):
    vehicles = Vehicle.objects.filter(status='active').order_by('plate_number')
    return render(request, 'parking/monthly_card_list.html', {'vehicles': vehicles})


@login_required
def monthly_card_api_list(request):
    """月卡列表"""
    keyword = request.GET.get('keyword', '').strip()
    page = request.GET.get('page', 1)
    page_size = request.GET.get('page_size', 10)

    qs = MonthlyCard.objects.select_related('vehicle').all().order_by('-created_at')

    if keyword:
        qs = qs.filter(
            Q(card_number__icontains=keyword) |
            Q(vehicle__plate_number__icontains=keyword)
        )

    paginator = Paginator(qs, page_size)
    try:
        page_obj = paginator.page(page)
    except Exception:
        page_obj = paginator.page(1)

    today = timezone.now().date()
    data = []
    for mc in page_obj.object_list:
        # 自动更新过期状态
        if mc.status == 'active' and mc.end_date < today:
            mc.status = 'expired'
            mc.save(update_fields=['status'])

        data.append({
            'id': mc.id,
            'card_number': mc.card_number,
            'plate_number': mc.vehicle.plate_number,
            'vehicle_id': mc.vehicle.id,
            'start_date': mc.start_date.strftime('%Y-%m-%d'),
            'end_date': mc.end_date.strftime('%Y-%m-%d'),
            'amount': float(mc.amount),
            'status': mc.get_status_display(),
            'status_code': mc.status,
            'is_valid': mc.start_date <= today <= mc.end_date,
        })

    return api_success({
        'list': data,
        'total': paginator.count,
        'page': page_obj.number,
        'total_pages': paginator.num_pages,
    })


@login_required
@require_http_methods(['POST'])
def monthly_card_api_save(request):
    """新增/编辑月卡"""
    data = request.POST.copy()
    card_id = request.POST.get('id')

    if card_id:
        try:
            instance = MonthlyCard.objects.get(pk=int(card_id))
        except MonthlyCard.DoesNotExist:
            return api_error('月卡不存在')
        form = MonthlyCardForm(data, instance=instance)
    else:
        form = MonthlyCardForm(data)

    if form.is_valid():
        card = form.save(commit=False)
        card.operator = request.user
        card.save()

        action = '编辑月卡' if card_id else '新增月卡'
        log_operation(request.user, action, 'MonthlyCard', card.id,
                      f'车牌: {card.vehicle.plate_number}',
                      ip_address=request.META.get('REMOTE_ADDR'))
        return api_success({'id': card.id}, action + '成功')
    else:
        errors = {f: [str(e) for e in errs] for f, errs in form.errors.items()}
        return api_error('表单校验失败', errors=errors)


@login_required
@require_http_methods(['POST'])
def monthly_card_api_delete(request):
    """删除月卡"""
    card_id = request.POST.get('id')
    if not card_id:
        return api_error('参数错误')

    try:
        card = MonthlyCard.objects.get(pk=int(card_id))
    except MonthlyCard.DoesNotExist:
        return api_error('月卡不存在')

    card_number = card.card_number
    card.delete()
    log_operation(request.user, '删除月卡', 'MonthlyCard', card_id,
                  f'月卡号: {card_number}',
                  ip_address=request.META.get('REMOTE_ADDR'))
    return api_success(message='删除成功')


@login_required
@require_http_methods(['POST'])
def monthly_card_api_import(request):
    """Excel 批量导入月卡"""
    import openpyxl

    form = MonthlyCardImportForm(request.POST, request.FILES)
    if not form.is_valid():
        return api_error('请上传 Excel 文件')

    excel_file = request.FILES['excel_file']
    if not excel_file.name.endswith(('.xlsx', '.xls')):
        return api_error('仅支持 .xlsx 格式')

    try:
        wb = openpyxl.load_workbook(excel_file, read_only=True)
        ws = wb.active
    except Exception as e:
        return api_error(f'文件解析失败: {str(e)}')

    # 读取表头（从第二行开始，假设第一行是表头）
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    if not rows:
        return api_error('文件中没有数据行')

    success_count = 0
    skip_count = 0
    skip_reasons = []
    errors = []

    for idx, row in enumerate(rows, start=2):
        try:
            if len(row) < 4:
                skip_count += 1
                skip_reasons.append(f'第{idx}行: 字段不足')
                continue

            plate_number = str(row[0] or '').strip().upper()
            start_date = row[1]
            end_date = row[2]
            amount = float(row[3] or 0)

            # 标准化日期
            if isinstance(start_date, datetime):
                start_date = start_date.date()
            elif isinstance(start_date, str):
                start_date = datetime.strptime(start_date, '%Y-%m-%d').date()

            if isinstance(end_date, datetime):
                end_date = end_date.date()
            elif isinstance(end_date, str):
                end_date = datetime.strptime(end_date, '%Y-%m-%d').date()

            # 验证车牌
            if not validate_plate_format(plate_number):
                skip_count += 1
                skip_reasons.append(f'第{idx}行: 车牌格式无效({plate_number})')
                continue

            # 查找车辆
            vehicle = Vehicle.objects.filter(plate_number=plate_number).first()
            if not vehicle:
                # 自动创建车辆档案
                vehicle = Vehicle.objects.create(
                    plate_number=plate_number,
                    owner='',
                    vehicle_type='other',
                    status='active',
                )

            # 检查是否已有有效月卡
            today = date.today()
            existing = MonthlyCard.objects.filter(
                vehicle=vehicle,
                status='active',
                start_date__lte=today,
                end_date__gte=today,
            ).first()

            if existing:
                skip_count += 1
                skip_reasons.append(f'第{idx}行 {plate_number}: 已有有效月卡')
                continue

            # 创建月卡
            MonthlyCard.objects.create(
                vehicle=vehicle,
                start_date=start_date,
                end_date=end_date,
                amount=amount,
                status='active',
                operator=request.user,
            )
            success_count += 1

        except Exception as e:
            errors.append(f'第{idx}行: {str(e)}')
            skip_count += 1

    log_operation(request.user, '批量导入月卡', 'MonthlyCard', '',
                  f'成功{success_count}条，跳过{skip_count}条',
                  ip_address=request.META.get('REMOTE_ADDR'))

    return api_success({
        'success_count': success_count,
        'skip_count': skip_count,
        'skip_reasons': skip_reasons[:20],  # 限制返回条数
        'errors': errors[:10],
    }, f'导入完成：成功 {success_count} 条，跳过 {skip_count} 条')


# ============================================================
# 车场与计费规则管理
# ============================================================

@login_required
def parking_lot_list(request):
    parking_lots = ParkingLot.objects.all()
    total_spots = sum(pl.total_spots for pl in parking_lots) or 100
    parking_count = ParkingRecord.objects.filter(status='parking').count()
    # 计算占用率和颜色
    if total_spots > 0:
        occupancy_rate = int(parking_count * 100 / total_spots)
    else:
        occupancy_rate = 0
    if occupancy_rate > 80:
        rate_color = 'danger'
    elif occupancy_rate > 50:
        rate_color = 'warning'
    else:
        rate_color = 'success'
    return render(request, 'parking/parking_lot_list.html', {
        'parking_lots': parking_lots,
        'total_spots': total_spots,
        'parking_count': parking_count,
        'occupancy_rate': occupancy_rate,
        'rate_color': rate_color,
    })


@login_required
@require_http_methods(['POST'])
def parking_lot_api_save(request):
    lot_id = request.POST.get('id')
    data = request.POST.copy()

    if lot_id:
        try:
            instance = ParkingLot.objects.get(pk=int(lot_id))
        except ParkingLot.DoesNotExist:
            return api_error('车场不存在')
        form = ParkingLotForm(data, instance=instance)
    else:
        form = ParkingLotForm(data)

    if form.is_valid():
        pl = form.save()
        return api_success({'id': pl.id})
    else:
        errors = {f: [str(e) for e in errs] for f, errs in form.errors.items()}
        return api_error('表单校验失败', errors=errors)


@login_required
def billing_rule_list(request):
    rules = BillingRule.objects.select_related('parking_lot').all()
    return render(request, 'parking/billing_rule_list.html', {'rules': rules})


@login_required
@require_http_methods(['POST'])
def billing_rule_api_save(request):
    rule_id = request.POST.get('id')
    data = request.POST.copy()

    if rule_id:
        try:
            instance = BillingRule.objects.get(pk=int(rule_id))
        except BillingRule.DoesNotExist:
            return api_error('规则不存在')
        form = BillingRuleForm(data, instance=instance)
    else:
        form = BillingRuleForm(data)

    if form.is_valid():
        rule = form.save()
        return api_success({'id': rule.id})
    else:
        errors = {f: [str(e) for e in errs] for f, errs in form.errors.items()}
        return api_error('表单校验失败', errors=errors)


# ============================================================
# 车辆入场
# ============================================================

@login_required
def entry_page(request):
    return render(request, 'parking/entry.html')


@login_required
def entry_api_recognize(request):
    """
    入场识别 API
    上传图片 -> 识别 -> 判定进场/异常
    """
    image_file = request.FILES.get('image')
    manual_plate = request.POST.get('manual_plate', '').strip()

    # 保存图片
    if image_file:
        # 保存到 media/captures/
        filename = f'entry_{datetime.now().strftime("%Y%m%d_%H%M%S")}_{uuid.uuid4().hex[:6]}.jpg'
        save_path = os.path.join(settings.MEDIA_ROOT, 'captures', filename)
        os.makedirs(os.path.dirname(save_path), exist_ok=True)

        with open(save_path, 'wb+') as f:
            for chunk in image_file.chunks():
                f.write(chunk)

        image_url = f'/media/captures/{filename}'

        # 调用车牌识别
        result = recognize_plate(save_path)
        plate = manual_plate if manual_plate else result.get('plate', '')
        confidence = result.get('confidence', 0)
        method = result.get('method', 'unknown')
        elapsed = result.get('elapsed', 0)
    else:
        return api_error('请上传图片')

    # 标准化车牌
    plate = normalize_plate(plate)

    # 如果置信度低或用户手动确认，标记来源
    confidence_threshold = settings.BUSINESS_CONFIG.get('PLATE_CONFIDENCE_THRESHOLD', 0.5)
    use_manual = bool(manual_plate) or confidence < confidence_threshold

    if not plate or not validate_plate_format(plate):
        return api_error({
            'message': '识别失败，请人工确认车牌号',
            'recognize_result': result,
            'image_url': image_url,
            'confidence': confidence,
        })

    # 判定是否已有在场记录
    now = timezone.now()
    dedup_seconds = settings.BUSINESS_CONFIG.get('SAME_PLATE_DEDUP_SECONDS', 60)

    # 同车牌60秒内重复请求幂等判断
    recent_entry = ParkingRecord.objects.filter(
        plate_number=plate,
        entry_time__gte=now - timedelta(seconds=dedup_seconds),
        entry_time__lte=now + timedelta(seconds=10),  # 允许少量时差
        status='parking',
    ).first()

    if recent_entry:
        # 幂等返回
        return api_success({
            'plate': plate,
            'confidence': confidence,
            'elapsed': elapsed,
            'box': result.get('box'),
            'image_url': image_url,
            'action': 'already_entered',  # 幂等
            'record_id': recent_entry.id,
            'message': f'{plate} 在 {dedup_seconds}s 内已入场，幂等返回',
        })

    # 检查车位
    parking_lot = ParkingLot.objects.filter(is_active=True).first()
    total_spots = parking_lot.total_spots if parking_lot else 100
    parking_count = ParkingRecord.objects.filter(status='parking').count()

    if parking_count >= total_spots:
        Anomaly.objects.create(
            plate_number=plate,
            anomaly_type='lot_full',
            description=f'车位已满，拒绝入场。在场{parking_count}个/总{total_spots}个',
        )
        return api_error({
            'message': '车位已满，拒绝入场',
            'recognize_result': result,
            'plate': plate,
        })

    # 检查是否已有在场记录（重复入场）
    existing_parking = ParkingRecord.objects.filter(
        plate_number=plate,
        status='parking',
    ).first()

    if existing_parking:
        Anomaly.objects.create(
            record=existing_parking,
            plate_number=plate,
            anomaly_type='duplicate_entry',
            description=f'车辆已在场：入场时间 {existing_parking.entry_time}',
        )
        return api_error({
            'message': f'{plate} 已有在场记录（{existing_parking.entry_time.strftime("%Y-%m-%d %H:%M")}），判定为重复入场',
            'recognize_result': result,
            'plate': plate,
        })

    # 创建入场记录
    vehicle, _ = Vehicle.objects.get_or_create(
        plate_number=plate,
        defaults={'owner': '', 'vehicle_type': 'other', 'status': 'active'},
    )

    record = ParkingRecord.objects.create(
        plate_number=plate,
        vehicle=vehicle,
        parking_lot=parking_lot,
        entry_time=now,
        status='parking',
        entry_image=f'captures/{filename}',
        entry_confidence=confidence,
        source='manual' if use_manual else 'camera',
        operator=request.user,
    )

    log_operation(request.user, '车辆入场', 'ParkingRecord', record.id,
                  f'车牌: {plate}, 识别: {method}, 置信度: {confidence}',
                  ip_address=request.META.get('REMOTE_ADDR'))

    return api_success({
        'plate': plate,
        'confidence': confidence,
        'elapsed': elapsed,
        'box': result.get('box'),
        'image_url': image_url,
        'action': 'entry_success',
        'record_id': record.id,
        'entry_time': now.strftime('%Y-%m-%d %H:%M:%S'),
        'message': f'{plate} 入场成功',
    })


@login_required
@require_http_methods(['POST'])
def entry_api_confirm(request):
    """人工确认后完成入场"""
    plate = normalize_plate(request.POST.get('plate', ''))
    entry_time_str = request.POST.get('entry_time')

    if not plate or not validate_plate_format(plate):
        return api_error('请输入有效的车牌号')

    entry_time = timezone.now()
    if entry_time_str:
        try:
            entry_time = datetime.strptime(entry_time_str, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            pass

    parking_lot = ParkingLot.objects.filter(is_active=True).first()
    vehicle, _ = Vehicle.objects.get_or_create(
        plate_number=plate,
        defaults={'owner': '', 'vehicle_type': 'other', 'status': 'active'},
    )

    # 检查是否已有在场记录
    existing = ParkingRecord.objects.filter(plate_number=plate, status='parking').first()
    if existing:
        return api_error(f'{plate} 已有在场记录')

    record = ParkingRecord.objects.create(
        plate_number=plate,
        vehicle=vehicle,
        parking_lot=parking_lot,
        entry_time=entry_time,
        status='parking',
        source='manual',
        operator=request.user,
    )

    log_operation(request.user, '人工补录入场', 'ParkingRecord', record.id,
                  f'车牌: {plate}',
                  ip_address=request.META.get('REMOTE_ADDR'))

    return api_success({'record_id': record.id, 'plate': plate, 'entry_time': entry_time.strftime('%Y-%m-%d %H:%M:%S')})


# ============================================================
# 车辆出场与计费
# ============================================================

@login_required
def exit_page(request):
    return render(request, 'parking/exit.html')


@login_required
def exit_api_recognize(request):
    """
    出场识别 API
    上传图片 -> 识别 -> 配对入场记录 -> 计算费用
    """
    image_file = request.FILES.get('image')
    manual_plate = request.POST.get('manual_plate', '').strip()

    # 保存图片
    if image_file:
        filename = f'exit_{datetime.now().strftime("%Y%m%d_%H%M%S")}_{uuid.uuid4().hex[:6]}.jpg'
        save_path = os.path.join(settings.MEDIA_ROOT, 'captures', filename)
        os.makedirs(os.path.dirname(save_path), exist_ok=True)

        with open(save_path, 'wb+') as f:
            for chunk in image_file.chunks():
                f.write(chunk)

        image_url = f'/media/captures/{filename}'

        # 调用识别
        result = recognize_plate(save_path)
        plate = manual_plate if manual_plate else result.get('plate', '')
        confidence = result.get('confidence', 0)
        elapsed = result.get('elapsed', 0)
    else:
        return api_error('请上传图片')

    plate = normalize_plate(plate)

    if not plate or not validate_plate_format(plate):
        return api_error({
            'message': '识别失败，请人工确认车牌号',
            'image_url': image_url,
            'confidence': confidence,
        })

    # 查找在场记录
    record = ParkingRecord.objects.filter(
        plate_number=plate,
        status='parking',
    ).order_by('-entry_time').first()

    if not record:
        # 无入场记录异常
        Anomaly.objects.create(
            plate_number=plate,
            anomaly_type='no_entry',
            description='出场识别但未找到入场记录',
        )
        return api_error({
            'message': f'未找到 {plate} 的入场记录，已记录异常，请补录入场时间后结算',
            'plate': plate,
            'exit_image_url': image_url,
            'confidence': confidence,
            'elapsed': elapsed,
        })

    # 检查月卡免费
    vehicle = record.vehicle
    is_monthly_free = False
    if vehicle and check_monthly_card_free(vehicle):
        is_monthly_free = True

    # 计算停车费用
    now = timezone.now()
    record.exit_time = now
    record.exit_image = f'captures/{filename}'
    record.exit_confidence = confidence

    billing_config = settings.BUSINESS_CONFIG
    if is_monthly_free:
        amount = 0
        detail = '月卡有效期内，免费停车'
        record.status = 'monthly'
    else:
        # 获取计费规则
        rule = BillingRule.objects.filter(
            parking_lot=record.parking_lot, is_default=True
        ).first() or BillingRule.objects.filter(is_default=True).first()

        if rule:
            amount, total_minutes, detail = calculate_parking_fee(
                record.entry_time, now,
                free_minutes=rule.free_minutes,
                first_hour_price=float(rule.first_hour_price),
                following_price_per_hour=float(rule.following_price_per_hour),
                round_up_unit=rule.round_up_unit,
                daily_cap=float(rule.daily_cap),
            )
        else:
            # 回退到默认配置
            amount, total_minutes, detail = calculate_parking_fee(
                record.entry_time, now,
                free_minutes=billing_config['FREE_MINUTES'],
                first_hour_price=billing_config['FIRST_HOUR_PRICE'],
                following_price_per_hour=billing_config['FOLLOWING_PRICE_PER_HOUR'],
                round_up_unit=billing_config['ROUND_UP_UNIT'],
                daily_cap=billing_config['DAILY_CAP'],
            )
        record.duration_minutes = total_minutes
        record.amount = amount
        record.billing_detail = detail
        record.status = 'free' if amount == 0 else 'charged'

    record.save()

    log_operation(request.user, '车辆出场', 'ParkingRecord', record.id,
                  f'车牌: {plate}, 时长: {record.duration_minutes}分钟, 金额: ¥{amount}',
                  ip_address=request.META.get('REMOTE_ADDR'))

    return api_success({
        'plate': plate,
        'confidence': confidence,
        'elapsed': elapsed,
        'exit_image_url': image_url,
        'record_id': record.id,
        'entry_time': record.entry_time.strftime('%Y-%m-%d %H:%M:%S'),
        'exit_time': now.strftime('%Y-%m-%d %H:%M:%S'),
        'duration': format_duration(record.duration_minutes),
        'amount': float(record.amount),
        'is_monthly_free': is_monthly_free,
        'status': record.get_status_display(),
        'billing_detail': record.billing_detail,
        'message': f'{plate} 出场结算完成',
    })


@login_required
@require_http_methods(['POST'])
def exit_api_settle(request):
    """人工确认车牌后完成结算"""
    record_id = request.POST.get('record_id')
    manual_plate = normalize_plate(request.POST.get('manual_plate', ''))

    # 首先尝试按记录ID结算
    if record_id:
        try:
            record = ParkingRecord.objects.get(pk=int(record_id))
        except ParkingRecord.DoesNotExist:
            return api_error('记录不存在')

        if record.status != 'parking':
            return api_error(f'记录状态为 {record.get_status_display()}，无需重复结算')

        record.exit_time = timezone.now()

        # 计算费用
        vehicle = record.vehicle
        if vehicle and check_monthly_card_free(vehicle):
            record.amount = 0
            record.status = 'monthly'
            record.billing_detail = '月卡免费（人工结算）'
        else:
            billing_config = settings.BUSINESS_CONFIG
            amount, minutes, detail = calculate_parking_fee(
                record.entry_time, record.exit_time,
                free_minutes=billing_config['FREE_MINUTES'],
                first_hour_price=billing_config['FIRST_HOUR_PRICE'],
                following_price_per_hour=billing_config['FOLLOWING_PRICE_PER_HOUR'],
                round_up_unit=billing_config['ROUND_UP_UNIT'],
                daily_cap=billing_config['DAILY_CAP'],
            )
            record.duration_minutes = minutes
            record.amount = amount
            record.billing_detail = detail
            record.status = 'free' if amount == 0 else 'charged'

        record.source = 'manual'
        record.save()

        log_operation(request.user, '人工结算出场', 'ParkingRecord', record.id,
                      f'车牌: {record.plate_number}, 金额: ¥{record.amount}',
                      ip_address=request.META.get('REMOTE_ADDR'))

        return api_success({
            'plate': record.plate_number,
            'entry_time': record.entry_time.strftime('%Y-%m-%d %H:%M:%S'),
            'exit_time': record.exit_time.strftime('%Y-%m-%d %H:%M:%S'),
            'duration': format_duration(record.duration_minutes),
            'amount': float(record.amount),
            'status': record.get_status_display(),
            'billing_detail': record.billing_detail,
        })

    # 按车牌查找在场记录
    if manual_plate and validate_plate_format(manual_plate):
        record = ParkingRecord.objects.filter(
            plate_number=manual_plate, status='parking',
        ).order_by('-entry_time').first()

        if not record:
            return api_error(f'未找到 {manual_plate} 的在场记录')

        # 递归调用处理
        request.POST = request.POST.copy()
        request.POST['record_id'] = str(record.id)
        return exit_api_settle(request)

    return api_error('参数错误')


# ============================================================
# 停车记录台账
# ============================================================

@login_required
def record_list(request):
    return render(request, 'parking/record_list.html')


@login_required
def record_api_list(request):
    """停车记录列表（支持车牌、状态、日期区间筛选）"""
    plate = request.GET.get('plate', '').strip()
    status = request.GET.get('status', '').strip()
    start_date = request.GET.get('start_date', '').strip()
    end_date = request.GET.get('end_date', '').strip()
    page = request.GET.get('page', 1)
    page_size = request.GET.get('page_size', 15)

    qs = ParkingRecord.objects.select_related('vehicle').all()

    if plate:
        qs = qs.filter(plate_number__icontains=plate)
    if status:
        qs = qs.filter(status=status)
    if start_date:
        try:
            qs = qs.filter(entry_time__date__gte=datetime.strptime(start_date, '%Y-%m-%d').date())
        except ValueError:
            pass
    if end_date:
        try:
            qs = qs.filter(entry_time__date__lte=datetime.strptime(end_date, '%Y-%m-%d').date())
        except ValueError:
            pass

    paginator = Paginator(qs, page_size)
    try:
        page_obj = paginator.page(page)
    except Exception:
        page_obj = paginator.page(1)

    data = [{
        'id': r.id,
        'plate_number': r.plate_number,
        'owner': r.vehicle.owner if r.vehicle else '',
        'status': r.status,
        'status_display': r.get_status_display(),
        'entry_time': r.entry_time.strftime('%Y-%m-%d %H:%M:%S'),
        'exit_time': r.exit_time.strftime('%Y-%m-%d %H:%M:%S') if r.exit_time else '',
        'duration': format_duration(r.duration_minutes),
        'amount': float(r.amount),
        'entry_image_url': r.entry_image.url if r.entry_image else '',
        'exit_image_url': r.exit_image.url if r.exit_image else '',
        'source': r.get_source_display(),
        'operator': r.operator.username if r.operator else '',
    } for r in page_obj.object_list]

    return api_success({
        'list': data,
        'total': paginator.count,
        'page': page_obj.number,
        'total_pages': paginator.num_pages,
    })


@login_required
def record_api_export(request):
    """按当前筛选条件导出 Excel"""
    import openpyxl
    from openpyxl.styles import Font, Alignment, PatternFill

    plate = request.GET.get('plate', '').strip()
    status = request.GET.get('status', '').strip()
    start_date = request.GET.get('start_date', '').strip()
    end_date = request.GET.get('end_date', '').strip()

    qs = ParkingRecord.objects.select_related('vehicle').all()

    if plate:
        qs = qs.filter(plate_number__icontains=plate)
    if status:
        qs = qs.filter(status=status)
    if start_date:
        try:
            qs = qs.filter(entry_time__date__gte=datetime.strptime(start_date, '%Y-%m-%d').date())
        except ValueError:
            pass
    if end_date:
        try:
            qs = qs.filter(entry_time__date__lte=datetime.strptime(end_date, '%Y-%m-%d').date())
        except ValueError:
            pass

    # 创建 Excel
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = '停车记录台账'

    # 表头
    headers = ['ID', '车牌号', '车主', '状态', '入场时间', '出场时间', '时长(分钟)', '金额(元)', '来源', '操作员', '创建时间']
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')

    for col, h in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center')

    # 数据行
    for row_idx, r in enumerate(qs, start=2):
        ws.cell(row=row_idx, column=1, value=r.id)
        ws.cell(row=row_idx, column=2, value=r.plate_number)
        ws.cell(row=row_idx, column=3, value=r.vehicle.owner if r.vehicle else '')
        ws.cell(row=row_idx, column=4, value=r.get_status_display())
        ws.cell(row=row_idx, column=5, value=r.entry_time.strftime('%Y-%m-%d %H:%M:%S'))
        ws.cell(row=row_idx, column=6, value=r.exit_time.strftime('%Y-%m-%d %H:%M:%S') if r.exit_time else '')
        ws.cell(row=row_idx, column=7, value=r.duration_minutes)
        ws.cell(row=row_idx, column=8, value=float(r.amount))
        ws.cell(row=row_idx, column=9, value=r.get_source_display())
        ws.cell(row=row_idx, column=10, value=r.operator.username if r.operator else '')
        ws.cell(row=row_idx, column=11, value=r.created_at.strftime('%Y-%m-%d %H:%M:%S'))

    # 调整列宽
    for col in range(1, len(headers) + 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = 16

    # 保存到内存
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    log_operation(request.user, '导出停车记录', 'ParkingRecord', '',
                  f'导出{qs.count()}条记录',
                  ip_address=request.META.get('REMOTE_ADDR'))

    filename = f'停车记录_{timezone.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required
@require_http_methods(['POST'])
def record_api_settle_manual(request, pk):
    """人工补录入场时间后结算"""
    try:
        record = ParkingRecord.objects.get(pk=pk)
    except ParkingRecord.DoesNotExist:
        return api_error('记录不存在')

    entry_time_str = request.POST.get('entry_time')
    exit_time_str = request.POST.get('exit_time')

    try:
        if entry_time_str:
            record.entry_time = datetime.strptime(entry_time_str, '%Y-%m-%d %H:%M:%S')
        if exit_time_str:
            record.exit_time = datetime.strptime(exit_time_str, '%Y-%m-%d %H:%M:%S')
        elif not record.exit_time:
            record.exit_time = timezone.now()
    except ValueError:
        return api_error('时间格式错误')

    if record.exit_time <= record.entry_time:
        return api_error('出场时间必须晚于入场时间')

    billing_config = settings.BUSINESS_CONFIG
    amount, minutes, detail = calculate_parking_fee(
        record.entry_time, record.exit_time,
        free_minutes=billing_config['FREE_MINUTES'],
        first_hour_price=billing_config['FIRST_HOUR_PRICE'],
        following_price_per_hour=billing_config['FOLLOWING_PRICE_PER_HOUR'],
        round_up_unit=billing_config['ROUND_UP_UNIT'],
        daily_cap=billing_config['DAILY_CAP'],
    )

    record.duration_minutes = minutes
    record.amount = amount
    record.billing_detail = detail
    record.status = 'free' if amount == 0 else 'charged'
    record.source = 'manual'
    record.save()

    log_operation(request.user, '补录结算', 'ParkingRecord', record.id,
                  f'车牌: {record.plate_number}, 金额: ¥{amount}',
                  ip_address=request.META.get('REMOTE_ADDR'))

    return api_success({
        'amount': float(amount),
        'duration': format_duration(minutes),
        'status': record.get_status_display(),
    })


@login_required
@require_http_methods(['POST'])
def record_api_delete(request, pk):
    """删除停车记录"""
    try:
        record = ParkingRecord.objects.get(pk=pk)
    except ParkingRecord.DoesNotExist:
        return api_error('记录不存在')

    plate = record.plate_number
    record.delete()

    log_operation(request.user, '删除停车记录', 'ParkingRecord', pk,
                  f'车牌: {plate}',
                  ip_address=request.META.get('REMOTE_ADDR'))

    return api_success(message='删除成功')


# ============================================================
# 异常台账
# ============================================================

@login_required
def anomaly_list(request):
    return render(request, 'parking/anomaly_list.html')


@login_required
def anomaly_api_list(request):
    """异常列表"""
    is_resolved = request.GET.get('is_resolved', '')
    page = request.GET.get('page', 1)
    page_size = request.GET.get('page_size', 15)

    qs = Anomaly.objects.all()

    if is_resolved != '':
        qs = qs.filter(is_resolved=(is_resolved == 'true'))

    paginator = Paginator(qs, page_size)
    try:
        page_obj = paginator.page(page)
    except Exception:
        page_obj = paginator.page(1)

    data = [{
        'id': a.id,
        'plate_number': a.plate_number,
        'anomaly_type': a.get_anomaly_type_display(),
        'description': a.description,
        'is_resolved': a.is_resolved,
        'resolver': a.resolver.username if a.resolver else '',
        'resolved_at': a.resolved_at.strftime('%Y-%m-%d %H:%M:%S') if a.resolved_at else '',
        'created_at': a.created_at.strftime('%Y-%m-%d %H:%M:%S'),
    } for a in page_obj.object_list]

    return api_success({
        'list': data,
        'total': paginator.count,
        'page': page_obj.number,
        'total_pages': paginator.num_pages,
        'pending_count': Anomaly.objects.filter(is_resolved=False).count(),
    })


@login_required
@require_http_methods(['POST'])
def anomaly_api_resolve(request):
    """标记异常已处理"""
    anomaly_id = request.POST.get('id')
    if not anomaly_id:
        return api_error('参数错误')

    try:
        anomaly = Anomaly.objects.get(pk=int(anomaly_id))
    except Anomaly.DoesNotExist:
        return api_error('异常不存在')

    anomaly.is_resolved = True
    anomaly.resolver = request.user
    anomaly.resolved_at = timezone.now()
    anomaly.save()

    log_operation(request.user, '处理异常', 'Anomaly', anomaly_id,
                  f'车牌: {anomaly.plate_number}, 类型: {anomaly.get_anomaly_type_display()}',
                  ip_address=request.META.get('REMOTE_ADDR'))

    return api_success(message='标记为已处理')


# ============================================================
# 操作日志
# ============================================================

@login_required
def log_list(request):
    return render(request, 'parking/log_list.html')


@login_required
def log_api_list(request):
    page = request.GET.get('page', 1)
    page_size = request.GET.get('page_size', 20)

    paginator = Paginator(OperationLog.objects.all(), page_size)
    try:
        page_obj = paginator.page(page)
    except Exception:
        page_obj = paginator.page(1)

    data = [{
        'id': l.id,
        'operator': l.operator.username if l.operator else '系统',
        'action': l.action,
        'target_type': l.target_type,
        'target_id': l.target_id,
        'detail': l.detail,
        'ip_address': l.ip_address or '',
        'created_at': l.created_at.strftime('%Y-%m-%d %H:%M:%S'),
    } for l in page_obj.object_list]

    return api_success({
        'list': data,
        'total': paginator.count,
        'page': page_obj.number,
        'total_pages': paginator.num_pages,
    })
