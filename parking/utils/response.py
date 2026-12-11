"""
JSON API 统一响应辅助函数
所有 Ajax 接口统一返回 {"status": true/false, "data": ..., "error": ...}
"""
from django.http import JsonResponse


def api_success(data=None, message='ok'):
    return JsonResponse({
        'status': True,
        'data': data,
        'error': None,
        'message': message,
    })


def api_error(message='error', errors=None, status_code=200):
    """
    业务错误统一走 HTTP 200 + status=false
    """
    resp = {
        'status': False,
        'data': None,
        'error': message,
    }
    if errors:
        resp['errors'] = errors
    return JsonResponse(resp, status=status_code)
