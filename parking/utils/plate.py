"""
车牌识别工具模块
封装 hyperlpr3（真实识别），未安装或识别异常时降级为模拟识别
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

# 模拟识别用的字符集
PROVINCES = ['京', '沪', '粤', '浙', '苏', '鲁', '豫', '川', '鄂', '湘', '闽', '皖', '冀', '辽', '黑', '陕']
LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ'
DIGITS = '0123456789'

# 识别器单例（模型加载约 1 秒，避免每次请求重新加载）
_catcher = None
_catcher_failed = False


def _fix_homelpr_path():
    """
    hyperlpr3 在 Windows 下用 HOMEPATH 拼接模型目录。
    HOMEPATH 通常形如 '\\Users\\xxx'（不含盘符），会随运行盘符漂移。
    这里替换为绝对用户目录，保证模型路径稳定。
    """
    homepath = os.environ.get('HOMEPATH', '')
    if homepath and not os.path.isabs(homepath):
        os.environ['HOMEPATH'] = os.path.expanduser('~')


def _get_catcher():
    """获取 hyperlpr3 识别器（懒加载 + 单例）"""
    global _catcher, _catcher_failed
    if _catcher is not None or _catcher_failed:
        return _catcher
    _fix_homelpr_path()
    import hyperlpr3 as lpr3
    _catcher = lpr3.LicensePlateCatcher()
    logger.info('hyperlpr3 识别器初始化完成')
    return _catcher


def recognize_plate(image_path):
    """
    识别图片中的车牌号

    Args:
        image_path: 图片文件路径

    Returns:
        dict: {
            'plate': 车牌号,
            'confidence': 置信度 0-1,
            'elapsed': 耗时秒数,
            'box': 车牌框 [x1, y1, x2, y2] 或 None,
            'success': 是否成功,
            'method': 'hyperlpr3' | 'mock'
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

    if not image_path or not os.path.exists(image_path):
        result['error'] = '图片文件不存在'
        return result

    # ---------- 1. 尝试 hyperlpr3 真实识别 ----------
    try:
        import cv2
        import numpy as np

        catcher = _get_catcher()
        if catcher is not None:
            # 用 imdecode 读取，兼容中文路径（cv2.imread 在中文路径下会失败）
            data = np.fromfile(image_path, dtype=np.uint8)
            image = cv2.imdecode(data, cv2.IMREAD_COLOR)

            if image is None:
                raise ValueError('图片解码失败')

            # 图片过小或过大时做等比缩放，提升检测稳定性
            h, w = image.shape[:2]
            if max(h, w) < 400:
                scale = 800.0 / max(h, w)
                image = cv2.resize(image, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)

            results = catcher(image)

            if results:
                item = results[0]
                if isinstance(item, dict):
                    plate = str(item.get('code') or item.get('plate') or '')
                    confidence = float(item.get('confidence', 0))
                    box = item.get('box')
                else:
                    # hyperlpr3 返回 [车牌号, 置信度, 类型索引, 框]
                    plate = str(item[0])
                    confidence = float(item[1])
                    box = [int(v) for v in item[3]] if len(item) > 3 else None

                # 清理车牌中的分隔符
                plate = re.sub(r'[·•\s\-_]', '', plate).upper()

                if plate and PLATE_PATTERN.match(plate):
                    elapsed = time.time() - start_time
                    result.update({
                        'plate': plate,
                        'confidence': round(confidence, 4),
                        'elapsed': round(elapsed, 3),
                        'box': box,
                        'success': True,
                        'method': 'hyperlpr3',
                    })
                    logger.info('车牌识别成功: %s 置信度=%.4f 耗时=%.3fs', plate, confidence, elapsed)
                    return result

                logger.info('hyperlpr3 识别到车牌但格式不符: %s', plate)

    except ImportError:
        logger.info('hyperlpr3 未安装，使用模拟识别')
        global _catcher_failed
        _catcher_failed = True
    except Exception as e:
        logger.warning('hyperlpr3 识别失败: %s', e)

    # ---------- 2. 降级：模拟识别 ----------
    mock_result = _mock_recognize(image_path)
    mock_result['elapsed'] = round(time.time() - start_time, 3)
    logger.info('车牌识别(模拟): %s 置信度=%s', mock_result['plate'], mock_result['confidence'])
    return mock_result


def _mock_recognize(image_path):
    """模拟车牌识别（开发/演示降级用）"""
    import random
    province = random.choice(PROVINCES)
    letter = random.choice(LETTERS)
    length = random.choices([5, 6], weights=[0.85, 0.15])[0]
    tail = ''.join(random.choice(DIGITS + LETTERS) for _ in range(length))
    plate = f'{province}{letter}{tail}'

    confidence = random.choices(
        [0.95, 0.90, 0.85, 0.80, 0.70, 0.55, 0.40],
        weights=[40, 25, 15, 10, 6, 3, 1]
    )[0]

    return {
        'plate': plate if confidence >= 0.45 else '',
        'confidence': confidence,
        'box': None,
        'success': confidence >= 0.45,
        'method': 'mock',
    }


def validate_plate_format(plate):
    """验证车牌号格式"""
    if not plate:
        return False
    return bool(PLATE_PATTERN.match(plate.strip().upper()))


def normalize_plate(plate):
    """标准化车牌号（去除分隔符、转大写）"""
    if not plate:
        return plate
    return re.sub(r'[\s\-_]', '', plate).upper()
