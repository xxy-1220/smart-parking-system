# 🅿️ 智慧停车管理系统（Smart Parking Management System）

面向校园 / 园区停车场的 Web 管理系统。入口摄像头抓拍车头照片，系统自动识别车牌，判定本次是进场还是出场；出场按计费规则自动计算停车费并生成可追溯的停车记录。管理员可在后台维护车辆档案、月卡、车位与计费规则，并通过数据看板掌握车位占用与收入情况。

**技术栈**：Python 3.10+ · Django 4.2 · SQLite（可切 MySQL 8.0）· Bootstrap 5 · 原生 JS（fetch/Ajax）· ECharts 5 · openpyxl · Pillow

**车牌识别**：hyperlpr3（ONNX CPU 推理，可选）；未安装时自动降级为模拟识别，保证演示链路完整

**离线可运行**：Bootstrap 5 / jQuery / ECharts 全部本地化到 `parking/static/vendor/`，断网也能正常显示

---

## 目录

- [功能特性](#功能特性)
- [技术栈与依赖](#技术栈与依赖)
- [快速开始](#快速开始)
- [默认账号](#默认账号)
- [项目结构](#项目结构)
- [数据模型](#数据模型)
- [计费规则](#计费规则)
- [接口约定](#接口约定)
- [核心模块说明](#核心模块说明)
- [演示数据](#演示数据)
- [切换到 MySQL](#切换到-mysql)
- [常见问题](#常见问题)

---

## 功能特性

### 1. 用户认证
- 用户名 + 密码 + 图片验证码登录，验证码点击可刷新
- 密码经 Django 哈希加密存储；Session 管理登录状态
- `AuthMiddleware` 统一拦截未登录访问：页面请求 302 跳登录页，Ajax 请求返回 `401 + JSON`
- 登录页、验证码接口、静态资源、媒体文件在中间件白名单内

### 2. 页面框架
- 母版（`base.html`）+ 布局（`layout.html`）+ 子页面三级继承
- 顶部栏含系统名称、当前用户下拉菜单（操作日志 / 退出登录）
- 左侧固定导航按业务域分组：运营中心 / 现场作业 / 档案管理 / 业务台账 / 系统设置
- CSS、JS、图片按规范分目录存放并通过 `{% static %}` 正确引用，静态资源带版本号防缓存

### 3. 车辆档案管理
- 列表展示车牌、车主、手机号、车型、是否持有效月卡、车辆照片
- 新增 / 编辑共用同一个弹窗表单，`FormData` 异步提交，不整页跳转
- 删除二次确认后异步执行，完成后局部刷新列表
- 表单基于 `ModelForm` 校验，车牌号使用正则校验中国车牌格式并自动转大写去空格
- 支持车牌 / 车主 / 手机号关键字搜索，分页且翻页保留搜索条件

### 4. 月卡管理
- 月卡关联车辆，记录生效日期、到期日期、金额、状态，自动生成唯一月卡号
- 日期字段使用原生日期选择控件；到期日期早于生效日期时返回字段级错误
- 支持 Excel 批量导入：表头 `车牌号 | 生效日期 | 到期日期 | 金额`；车牌不存在时自动建档；已有有效月卡的车辆自动跳过并统计
- 列表展示剩余天数，列表加载时自动将过期月卡状态刷为「已过期」
- **有效期内月卡车辆出场自动免收停车费**

### 5. 车辆入场
- 调用浏览器 `getUserMedia` 摄像头实时预览，抓拍后 Ajax 上传后端识别
- 后端返回车牌号、识别置信度、车牌框坐标、耗时、抓拍图 URL
- 判定规则：该车牌无未结束记录 → 生成在场记录，抓拍图入库
- **幂等**：同车牌 60 秒内重复请求不重复建单，直接返回已有记录
- 已有在场记录再次进场 → 记「重复入场」异常并拒绝
- 在场车辆数达到总车位 → 记「车位已满」异常并拒绝入场
- 识别失败或置信度低于阈值时弹出人工确认框，可手工输入车牌完成入场（标记 `source=manual`）

### 6. 车辆出场与计费
- 出场识别后自动配对该车牌的在场记录，计算停车时长与应收金额
- 计费参数从 `BillingRule` 表读取，未配置时回退 `settings.BUSINESS_CONFIG`
- 出场记录保存时长、金额、计费明细文本、出口抓拍图、识别置信度、状态
- 无入场记录直接出场 → 记「无入场记录」异常，允许补录入场时间后结算
- 支持在场列表内手动结算

### 7. 停车记录与台账
- 支持按车牌、状态、入场日期区间组合筛选，分页且翻页保留筛选条件
- 状态包含：在场 / 已收费 / 免费 / 月卡 / 异常，列表展示中文
- 每条记录自动关联当前登录用户作为操作员，并关联对应车辆档案
- 详情弹窗展示入口 / 出口双抓拍图
- **按当前筛选条件导出 Excel**（openpyxl 生成，带表头样式与列宽）

### 8. 数据统计看板
- 指标卡：今日入场、今日出场、在场/总车位、占用率、今日收入、待处理异常
- 图表（ECharts 本地引用）：
  - 近 7 日收入趋势 —— 折线图（收入 / 入场数 / 出场数三线）
  - 车型分布（近 30 日）—— 环形饼图
  - 今日 24 小时进场分布 —— 渐变柱状图
- 数据全部来自数据库真实聚合，且做了单次查询 + 内存分组优化（接口约 20–80ms）

### 9. 异常台账
- 异常类型：无入场记录、重复入场、超时未出场、识别低置信、车位已满
- 支持按处理状态筛选，展示处理人、处理时间
- 一键标记「已处理」，记录处理人与时间

### 10. 系统设置与日志
- 车场管理：车场名称、总车位数、地址、启用状态，实时展示占用率
- 计费规则管理：免费时长、首小时单价、后续单价、取整单位、单日封顶、默认规则标记
- 操作日志：记录登录、注销、增删改、入场、出场、结算、导出、批量导入、异常处理等动作，含操作人、对象、明细、IP、时间

### 11. Django Admin
- 7 张表全部注册到 Django Admin，支持列表字段定制、筛选、搜索、日期层级导航

---

## 技术栈与依赖

| 分类 | 选型 | 版本建议 |
|---|---|---|
| 语言 | Python | 3.10+ |
| 框架 | Django | 4.2 LTS |
| 数据库 | SQLite（默认）/ MySQL | 8.0 |
| 前端框架 | Bootstrap | 5.3.2（已本地化） |
| 图表 | ECharts | 5.4.3（已本地化） |
| DOM 操作 | 原生 JS `fetch` + jQuery 3.7.1（仅现场作业页） | — |
| Excel | openpyxl | 3.x |
| 图片处理 | Pillow | 10.x |
| 车牌识别 | hyperlpr3（已集成真实识别，缺失时降级模拟） | 0.1.3 |

安装依赖：

```bash
pip install "django==4.2" openpyxl pillow requests
# 可选：安装后自动启用真实车牌识别，未安装则使用模拟识别
pip install hyperlpr3
```

---

## 快速开始

```bash
# 1. 进入项目目录
cd program4

# 2. 安装依赖
pip install "django==4.2" openpyxl pillow requests

# 3. 数据库迁移
python manage.py makemigrations parking
python manage.py migrate

# 4. 初始化基础数据（管理员账号、车场、计费规则、示例车辆）
python -c "import os;os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings');import django;django.setup();exec(open('parking/init_data.py').read())"

# 5. 可选：填入演示数据（304 辆车、30 张月卡、841 条停车记录、异常、日志）
python -c "import os;os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings');import django;django.setup();exec(open('parking/fill_data.py').read())"

# 6. 启动
python manage.py runserver 127.0.0.1:8000
```

浏览器打开 **http://127.0.0.1:8000/**

> ⚠️ **必须通过 `127.0.0.1` 或 `localhost` 访问**。浏览器只在安全上下文（HTTPS 或 localhost）下允许调用摄像头，用局域网 IP 访问时入场/出场页面无法启用摄像头。

---

## 默认账号

| 角色 | 用户名 | 密码 |
|---|---|---|
| 管理员（超级用户） | `admin` | `admin123` |
| 收费员 | `operator` | `operator123` |

也可访问 `/admin/` 进入 Django Admin 直接维护数据。

---

## 项目结构

```
program4/
├── config/                     # 项目配置
│   ├── settings.py             # 主配置（含 BUSINESS_CONFIG 业务阈值）
│   ├── urls.py                 # 根路由（挂载 media / static）
│   ├── wsgi.py
│   └── asgi.py
├── parking/                    # 主应用
│   ├── models.py               # 7 张数据表
│   ├── views.py                # 全部页面视图与 API
│   ├── forms.py                # ModelForm 与校验
│   ├── urls.py                 # 应用路由
│   ├── admin.py                # Django Admin 注册
│   ├── middleware.py           # AuthMiddleware 登录拦截
│   ├── init_data.py            # 初始化脚本（账号/车场/规则/示例车）
│   ├── fill_data.py            # 演示数据生成脚本
│   ├── utils/
│   │   ├── plate.py            # 车牌识别封装（hyperlpr3 + 模拟降级）
│   │   ├── billing.py          # 计费纯函数（免费时长/封顶/跨天）
│   │   ├── response.py         # 统一 JSON 响应 api_success / api_error
│   │   └── logger_utils.py     # 操作日志记录
│   ├── templates/
│   │   ├── base.html           # 母版（引入静态资源）
│   │   ├── auth/login.html     # 登录页
│   │   └── parking/
│   │       ├── layout.html             # 带侧边栏的布局
│   │       ├── dashboard.html          # 数据看板
│   │       ├── entry.html              # 车辆入场（摄像头）
│   │       ├── exit.html               # 车辆出场结算（摄像头）
│   │       ├── vehicle_list.html       # 车辆档案
│   │       ├── monthly_card_list.html  # 月卡管理
│   │       ├── record_list.html        # 停车记录台账
│   │       ├── anomaly_list.html       # 异常台账
│   │       ├── parking_lot_list.html   # 车场管理
│   │       ├── billing_rule_list.html  # 计费规则
│   │       └── log_list.html           # 操作日志
│   ├── static/
│   │   ├── css/app.css         # 自定义样式（布局/侧边栏/指标卡）
│   │   ├── js/common.js        # 原生工具：httpGet/httpPost/分页/Toast
│   │   ├── vendor/             # 本地化的 Bootstrap / jQuery / ECharts
│   │   └── images/
│   └── migrations/
├── media/                      # 抓拍图 / 车辆照片（不入库）
│   ├── captures/
│   └── vehicles/
├── manage.py
└── README.md
```

---

## 数据模型

| 表 | Model | 关键字段 |
|---|---|---|
| 车场 | `ParkingLot` | 名称、总车位、地址、启用状态 |
| 车辆 | `Vehicle` | 车牌号（唯一，正则校验）、车主、手机号、车型、照片、状态 |
| 月卡 | `MonthlyCard` | 关联车辆、月卡号（自动生成）、生效/到期日期、金额、状态、经办人 |
| 计费规则 | `BillingRule` | 免费时长、首小时单价、后续单价、取整单位、单日封顶、是否默认 |
| 停车记录 | `ParkingRecord` | 车牌、关联车辆、入场/出场时间、时长、金额、计费明细、状态、双抓拍图、双置信度、来源、操作员 |
| 异常 | `Anomaly` | 关联记录、车牌、异常类型、说明、处理状态、处理人、处理时间 |
| 操作日志 | `OperationLog` | 操作人、动作、对象类型/ID、明细、IP、时间 |

状态枚举：

- `ParkingRecord.status`：`parking` 在场 / `charged` 已收费 / `free` 免费 / `monthly` 月卡 / `anomaly` 异常
- `Anomaly.anomaly_type`：`no_entry` 无入场记录 / `duplicate_entry` 重复入场 / `timeout_exit` 超时未出场 / `low_confidence` 识别低置信 / `lot_full` 车位已满

---

## 计费规则

默认规则（可在「系统设置 → 计费规则」中修改，或改 `settings.BUSINESS_CONFIG`）：

| 规则项 | 默认值 |
|---|---|
| 免费时长 | 15 分钟 |
| 首小时单价 | 5 元 |
| 后续单价 | 2 元 / 小时 |
| 计费取整 | 按 15 分钟向上取整 |
| 单日封顶 | 30 元 |
| 跨天 | 按自然日分段，分别计算后累加 |

实现位于 `parking/utils/billing.py`，为**纯函数**，不依赖 Django ORM，便于单元测试：

```python
from parking.utils.billing import calculate_parking_fee

amount, minutes, detail = calculate_parking_fee(entry_time, exit_time)
```

计费流程：

1. 停车时长 ≤ 免费时长 → 0 元，状态 `free`
2. 超出部分扣除免费时长后按取整单位向上取整
3. ≤ 60 分钟按首小时价；超出部分按后续单价折算
4. 单日金额与日封顶取较小值
5. 跨自然日分段，逐日累加

---

## 接口约定

所有 Ajax 接口统一返回：

```json
{ "status": true, "data": { ... }, "error": null }
```

失败时：

```json
{ "status": false, "data": null, "error": "具体原因" }
```

表单校验失败附带字段级错误，前端在对应输入框下方提示：

```json
{
  "status": false,
  "error": "表单校验失败",
  "errors": { "plate_number": ["车牌号格式不正确"] }
}
```

约定要点：

- 业务错误统一走 **HTTP 200 + `status=false`**，前端不会拿到 500
- 新增 / 编辑走弹窗 + Ajax，成功后只局部刷新列表
- 未登录的 Ajax 请求返回 **401 + JSON**，页面请求 302 跳登录页

主要接口一览：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/login/captcha/` | 图片验证码 |
| GET | `/dashboard/api/stats/` | 看板指标 + 图表数据 |
| GET | `/vehicles/api/list/` | 车辆列表（关键字 + 分页） |
| POST | `/vehicles/api/save/` | 新增 / 编辑车辆 |
| POST | `/vehicles/api/delete/` | 删除车辆 |
| GET/POST | `/monthly-cards/api/list/` `/save/` `/delete/` | 月卡增删改查 |
| POST | `/monthly-cards/api/import/` | Excel 批量导入月卡 |
| POST | `/entry/api/recognize/` | 入场识别（含幂等、车位、重复入场判定） |
| POST | `/exit/api/recognize/` | 出场识别 + 自动计费结算 |
| POST | `/exit/api/settle/` | 人工结算出场 |
| GET | `/records/api/list/` | 停车记录筛选分页 |
| GET | `/records/api/export/` | 按筛选条件导出 Excel |
| GET/POST | `/anomalies/api/list/` `resolve/` | 异常列表 / 标记处理 |
| GET | `/logs/api/list/` | 操作日志分页 |

---

## 核心模块说明

### `parking/utils/plate.py` —— 车牌识别

- 优先调用 `hyperlpr3` 的 `LicensePlateCatcher`，识别结果需通过中国车牌正则校验才返回
- **识别器单例缓存**：模型只在首次调用时加载（约 1.2s），后续每次识别约 0.09s
- **Windows 模型路径修正**：hyperlpr3 用 `HOMEPATH`（不含盘符）拼接模型目录，会随运行盘符漂移；模块内将其固定为绝对用户目录 `~/.hyperlpr3`
- **中文路径兼容**：用 `np.fromfile` + `cv2.imdecode` 读图，避开 `cv2.imread` 在中文路径下返回 `None` 的问题
- **小图自动放大**：短边不足 400px 时等比放大到 800px，提升小尺寸抓拍图的检出率
- 未安装 `hyperlpr3` 或识别异常时自动降级为**模拟识别**（随机生成合规车牌），保证演示链路不中断
- 返回结构：`{plate, confidence, elapsed, box, success, method}`，`method` 可区分 `hyperlpr3` / `mock`
- 附带 `validate_plate_format()` / `normalize_plate()` 两个工具函数

### `parking/utils/billing.py` —— 计费

- `calculate_parking_fee()`：核心计费纯函数
- `check_monthly_card_free()`：判断车辆月卡是否在有效期内
- `format_duration()`：分钟数格式化为「X小时Y分钟」
- `_split_by_natural_days()`：跨天分段

### `parking/middleware.py` —— 认证中间件

- 白名单正则匹配（登录页、验证码、静态/媒体资源、Admin）
- 未登录页面请求 → 302；未登录 Ajax → 401 JSON

### `parking/static/js/common.js` —— 前端工具

纯原生 JS，无 jQuery 依赖：

- `httpGet(url, params)` / `httpPost(url, data)`：自动携带 CSRF 与 `X-Requested-With`
- `tableLoading` / `tableError` / `tableEmpty`：表格三态占位，请求失败会明确显示错误而不是无限加载
- `renderPagination()`：通用分页渲染
- `showToast()` / `confirmMsg()`

---

## 演示数据

两个脚本均可重复执行（存在性判断，不会重复插入）：

```bash
# 基础数据：admin / operator 账号、主车场 200 车位、默认计费规则、4 辆示例车
python -c "import os;os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings');import django;django.setup();exec(open('parking/init_data.py').read())"

# 演示数据：304 辆车（21 个省份）、30 张月卡、841 条停车记录、15 条异常、50 条操作日志
python -c "import os;os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings');import django;django.setup();exec(open('parking/fill_data.py').read())"
```

---

## 切换到 MySQL

修改 `config/settings.py` 中的 `DATABASES`（文件中已给出注释模板）：

```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': 'parking_db',
        'USER': 'root',
        'PASSWORD': 'your_password',
        'HOST': '127.0.0.1',
        'PORT': '3306',
        'OPTIONS': {'charset': 'utf8mb4'},
    }
}
```

```bash
pip install mysqlclient
python manage.py migrate
```

建库时请使用 `utf8mb4` 字符集以正确存储中文车牌。

---

## 常见问题

**Q：入场 / 出场页面点「启用摄像头」没反应？**
必须通过 `http://127.0.0.1:8000` 或 `http://localhost:8000` 访问，并在浏览器地址栏授权摄像头权限。用局域网 IP 访问时浏览器会禁用 `getUserMedia`。

**Q：识别出来的车牌每次都变？**
说明当前走的是**模拟识别降级**（返回值里 `method=mock`）。原因通常是 `hyperlpr3` 未安装或模型文件缺失。执行 `pip install hyperlpr3`，并确认 `~/.hyperlpr3/20230229/onnx/` 下存在 4 个 `.onnx` 模型文件（首次导入会自动下载约 12MB），重启服务即可启用真实识别。识别成功后耗时约 0.09s、置信度通常在 0.99 以上。

**Q：Windows 上首次识别报 `PermissionError: 另一个程序正在使用此文件`？**
这是 hyperlpr3 下载模型后未能删除临时 zip 导致的（文件句柄未释放）。模型其实已解压完成，手动删除 `%USERPROFILE%\.hyperlpr3\*.zip` 后重试即可，本项目已通过固定 `HOMEPATH` 避免模型重复下载。

**Q：页面一直显示「加载中」？**
列表页数据由 `common.js` 的 `httpGet` 拉取。请按 `Ctrl + Shift + R` 强制刷新以更新缓存的旧脚本；若仍失败，表格会显示红色错误原因（不会再无限转圈）。

**Q：导出 Excel 中文乱码？**
本项目使用 openpyxl 生成 `.xlsx`（不是 CSV），不存在编码问题；请用 Excel / WPS 直接打开。

**Q：`media/captures` 里没有图片？**
抓拍图不入版本库（见 `.gitignore`）。每次入场 / 出场抓拍会自动生成到 `media/captures/`。

---

## 说明

本项目为课程 / 实训作业性质的完整实现，覆盖需求文档中的全部必做功能，并额外实现了操作日志、Django Admin 管理、列表页错误兜底与查询性能优化等扩展内容。
