/* =====================================================
   智慧停车管理系统 - 通用 JS 工具（纯原生，无 jQuery 依赖）
   ===================================================== */

/* ---------- Cookie ---------- */
function getCookie(name) {
    var cookies = document.cookie ? document.cookie.split(';') : [];
    for (var i = 0; i < cookies.length; i++) {
        var c = cookies[i].trim();
        if (c.indexOf(name + '=') === 0) return decodeURIComponent(c.substring(name.length + 1));
    }
    return '';
}

/* ---------- GET（返回 Promise<json>） ---------- */
function httpGet(url, params) {
    if (params) {
        var qs = [];
        Object.keys(params).forEach(function (k) {
            if (params[k] !== '' && params[k] !== null && params[k] !== undefined) {
                qs.push(encodeURIComponent(k) + '=' + encodeURIComponent(params[k]));
            }
        });
        if (qs.length) url += (url.indexOf('?') >= 0 ? '&' : '?') + qs.join('&');
    }
    return fetch(url, { credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest' } })
        .then(function (r) {
            if (r.status === 401) { window.location.href = '/login/'; throw new Error('登录已过期'); }
            if (!r.ok) throw new Error('HTTP ' + r.status);
            return r.json();
        });
}

/* ---------- POST（对象或 FormData） ---------- */
function httpPost(url, data) {
    var fd = data instanceof FormData ? data : new FormData();
    if (!(data instanceof FormData)) {
        Object.keys(data || {}).forEach(function (k) { fd.append(k, data[k]); });
    }
    fd.append('csrfmiddlewaretoken', getCookie('csrftoken'));
    return fetch(url, {
        method: 'POST',
        credentials: 'same-origin',
        body: fd,
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
    }).then(function (r) {
        if (r.status === 401) { window.location.href = '/login/'; throw new Error('登录已过期'); }
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
    });
}

/* ---------- Toast ---------- */
function showToast(type, msg) {
    var cls = { success: 'bg-success', error: 'bg-danger', warning: 'bg-warning', info: 'bg-info' }[type] || 'bg-primary';
    var box = document.getElementById('toast-container');
    if (!box) { alert(msg); return; }
    var div = document.createElement('div');
    div.className = 'toast ' + cls + ' text-white show';
    div.style.cssText = 'min-width:200px;margin:5px;';
    div.innerHTML = '<div class="toast-body">' + msg + '</div>';
    box.appendChild(div);
    setTimeout(function () { div.remove(); }, 2500);
}

/* ---------- 确认框 ---------- */
function confirmMsg(text, onOk) {
    if (window.confirm(text)) onOk();
}

/* ---------- 通用分页渲染 ---------- */
function renderPagination(containerId, totalPages, current, onGo) {
    var el = document.getElementById(containerId);
    if (!el) return;
    var html = '';
    if (current > 1) {
        html += '<li class="page-item"><a class="page-link" href="javascript:void(0)" data-page="' + (current - 1) + '">上一页</a></li>';
    }
    var start = Math.max(1, current - 2), end = Math.min(totalPages, current + 2);
    for (var i = start; i <= end; i++) {
        html += '<li class="page-item ' + (i === current ? 'active' : '') + '"><a class="page-link" href="javascript:void(0)" data-page="' + i + '">' + i + '</a></li>';
    }
    if (current < totalPages) {
        html += '<li class="page-item"><a class="page-link" href="javascript:void(0)" data-page="' + (current + 1) + '">下一页</a></li>';
    }
    el.innerHTML = html;
    Array.prototype.forEach.call(el.querySelectorAll('a[data-page]'), function (a) {
        a.addEventListener('click', function () { onGo(parseInt(a.getAttribute('data-page'), 10)); });
    });
}

/* ---------- 表格占位 ---------- */
function tableLoading(tbodyId, colspan) {
    var t = document.getElementById(tbodyId);
    if (t) t.innerHTML = '<tr><td colspan="' + colspan + '" class="text-center py-5"><div class="spinner-border text-primary"></div><div class="mt-2 text-muted">加载中...</div></td></tr>';
}
function tableError(tbodyId, colspan, msg) {
    var t = document.getElementById(tbodyId);
    if (t) t.innerHTML = '<tr><td colspan="' + colspan + '" class="text-center text-danger py-5">加载失败：' + msg + '</td></tr>';
}
function tableEmpty(tbodyId, colspan, msg) {
    var t = document.getElementById(tbodyId);
    if (t) t.innerHTML = '<tr><td colspan="' + colspan + '" class="text-center text-muted py-5">' + (msg || '暂无数据') + '</td></tr>';
}

/* ---------- 年份 ---------- */
(function () {
    var yearEl = document.querySelector('[data-year]');
    if (yearEl) yearEl.textContent = new Date().getFullYear();
})();
