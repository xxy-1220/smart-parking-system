"""
操作日志工具 - 统一记录操作行为
"""
from parking.models import OperationLog
import logging

logger = logging.getLogger('parking')


def log_operation(user, action, target_type='', target_id='', detail='', ip_address=None):
    """
    记录操作日志

    Args:
        user: Django User 实例
        action: 动作名称（如：创建、编辑、删除、导出）
        target_type: 对象类型（如：Vehicle, ParkingRecord）
        target_id: 对象 ID
        detail: 操作明细
        ip_address: IP 地址
    """
    try:
        OperationLog.objects.create(
            operator=user if user and user.is_authenticated else None,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id else '',
            detail=detail,
            ip_address=ip_address,
        )
    except Exception as e:
        logger.warning(f'操作日志记录失败: {e}')
