"""
认证中间件 - 拦截未登录的业务请求
登录页和 Ajax 白名单内的接口放行
"""
import re
from django.conf import settings
from django.shortcuts import redirect
from django.http import JsonResponse


# 白名单 URL 模式（无需登录）
WHITE_LIST = [
    r'^/login/$',
    r'^/login/captcha/$',
    r'^/logout/$',
    r'^/static/',
    r'^/media/',
    r'^/favicon\.ico$',
    r'^/admin/',
]


class AuthMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path

        # 检查白名单
        for pattern in WHITE_LIST:
            if re.match(pattern, path):
                return self.get_response(request)

        # 检查登录状态
        if not request.user.is_authenticated:
            # Ajax 请求返回 JSON 错误
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'status': False, 'error': '请先登录'}, status=401)
            return redirect(settings.LOGIN_URL)

        response = self.get_response(request)
        return response
