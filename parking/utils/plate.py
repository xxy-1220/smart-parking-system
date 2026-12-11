"""
车牌识别工具模块
封装 hyperlpr3 或提供模拟识别能力
视图层调用此模块，不直接处理识别细节
"""
import os
import re
import time
import logging

logger = logging.getLogger('parking')

# 中国车牌正则
PLATE_PATTERN = re.compile(
    r'[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼使领][A-Z][A-HJ-NP-Z0-9]{5,6}'
)

# 简化的省份+字母映射（用于生成模拟车牌）
PROVINCES = ['京', '沪', '粤', '浙', '苏', '鲁', '豫', '川', '鄂', '湘', '闽', '皖', '冀', '辽', '黑', '陕']
LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ'
DIGITS = '0123456789'


def recognize_plate(image_path):
    """
    识别图片中的车牌号
    优先使用 hyperlpr3（如果已安装），否则使用模拟识别

    Args:
        image_path: 图片文件路径

    Returns:
        dict: {
            'plate': 识别到的车牌号 (str),
            'confidence': 置信度 0-1 (float),
            'elapsed': 耗时秒数 (float),
            'box': 车牌框坐标 [x,y,w,h] or None,
            'success': 是否成功 (bool),
            'method': 'hyperlpr3' or 'mock'
        }
    """
    start_time = time.time()
    result = {
        'plate': '',
        'confidence': 0.0,
        'elapsed': 0,
        'box': None,
        'success': False,
        'method': 'unknown',
    }

    # 检查图片是否存在
    if not image_path or not os.path.exists(image_path):
        result['error'] = '图片文件不存在'
        return result

    # 尝试使用 hyperlpr3
    try:
        from hyperlpr3 import HyperLPR3
        lpr = HyperLPR3()
        recognition = lpr(image_path)
        if recognition and len(recognition) > 0:
            plate = recognition[0].get('plate', '')
            confidence = recognition[0].get('confidence', 0.5)
            box = recognition[0].get('box', None)

            # 验证车牌格式
            if PLATE_PATTERN.match(plate):
                elapsed = time.time() - start_time
                result.update({
                    'plate': plate,
                    'confidence': round(float(confidence), 4),
                    'elapsed': round(elapsed, 3),
                    'box': box,
                    'success': True,
                    'method': 'hyperlpr3',
                })
                logger.info(f'车牌识别成功(hyperlpr3): {plate}, 置信度: {confidence}, 耗时: {elapsed:.3f}s')
                return result
    except ImportError:
        logger.info('hyperlpr3 未安装，使用模拟识别')
    except Exception as e:
        logger.warning(f'hyperlpr3 识别失败: {e}')

    # 模拟识别（开发/演示用）
    mock_result = _mock_recognize(image_path)
    elapsed = time.time() - start_time
    mock_result['elapsed'] = round(elapsed, 3)
    logger.info(f'车牌识别(模拟): {mock_result["plate"]}, 置信度: {mock_result["confidence"]}')
    return mock_result


def _mock_recognize(image_path):
    """
    模拟车牌识别
    生成一个合理的随机车牌号，方便演示
    """
    import random
    province = random.choice(PROVINCES)
    letter = random.choice(LETTERS)
    # 生成5-6位车牌字符
    length = random.choices([5, 6], weights=[0.85, 0.15])[0]
    tail = ''.join(random.choice(DIGITS + LETTERS) for _ in range(length))
    plate = f'{province}{letter}{tail}'

    # 模拟置信度（大部分较高，偶尔较低）
    confidence = random.choices(
        [0.95, 0.90, 0.85, 0.80, 0.70, 0.55, 0.40],
        weights=[40, 25, 15, 10, 6, 3, 1]
    )[0]

    # 偶尔识别失败
    success = confidence >= 0.45

    return {
        'plate': plate if success else '',
        'confidence': confidence,
        'box': [100, 200, 200, 50],  # 模拟车牌框
        'success': success,
        'method': 'mock',
    }


def validate_plate_format(plate):
    """
    验证车牌号格式是否正确

    Args:
        plate: 车牌号字符串

    Returns:
        bool: 是否符合中国车牌格式
    """
    if not plate:
        return False
    # 先去除空格和转义
    plate = plate.strip().upper()
    return bool(PLATE_PATTERN.match(plate))


def normalize_plate(plate):
    """
    标准化车牌号（去除空格、转大写）
    """
    if not plate:
        return plate
    return re.sub(r'[\s\-_]', '', plate).upper()
