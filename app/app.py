"""
非遗保护平台 — Flask 后端
=============================================
改动说明（相对于原版）：
1. 【致命修复】分析接口全部改为调用数仓存储过程（sp_HotRanking / sp_ViewHotRanking /
   sp_ViewToFavoriteConversion / sp_FactCubeAnalysis / sp_ViewCubeAnalysis），
   不再直接查业务表，真正用上数据仓库。
2. 【致命修复】新增登录 + Token 鉴权体系；收藏、浏览接口不再接收前端传 user_id，
   全部从 token 解析；游客浏览时 user_id 为 NULL。
3. 【致命修复】浏览接口改为 RESTful 风格 POST /api/projects/<pid>/view，
   自动采集访客 IP，补齐 IP地址 字段。
4. 【重要优化】项目列表增加分页 + 多条件筛选（分类/地区/级别/关键词），
   去掉硬编码 TOP 10。
5. 【规范优化】全部变量名改为英文，删除中文变量名。
6. 保留原有分类、地区、项目详情接口；收藏保留 toggle 模式。
7. 暂不实现管理员后台、用户注册（后续按需添加）。
=============================================
"""

from flask import Flask, jsonify, request, render_template, redirect
from functools import wraps
import pyodbc
import hashlib
import uuid
import threading
import time
import os
import random
import io
import hmac
import base64
import json
import re
from gzip import compress as gzip_compress
from datetime import datetime, date
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from werkzeug.utils import secure_filename
from PIL import Image
from decimal import Decimal

app = Flask(__name__)
app.config["JSON_AS_ASCII"] = False
app.config["TEMPLATES_AUTO_RELOAD"] = True  # 模板修改后自动重载，无需重启服务

# 对外统一的友好错误提示：原始异常只写日志，不返回前端
API_DB_ERROR_MSG = "数据服务暂时不可用，请稍后重试"


def log_backend_error(context, exc):
    """记录完整异常堆栈到服务端日志，前端只看到中文友好提示。"""
    app.logger.exception("%s: %s", context, exc)


def _json_default(obj):
    """全局 JSON 序列化补充：
    - datetime/date → 不带时区的字符串（避免 Flask 默认加 GMT 导致前端快8小时）
    - Decimal → float（SQL Server 的 DECIMAL 字段返回 Python Decimal，JSON 不支持）"""
    if isinstance(obj, datetime):
        return obj.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(obj, date):
        return obj.strftime('%Y-%m-%d')
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


app.json.default = _json_default


# ============================================================
# 响应优化：静态资源缓存 + 文本响应 gzip 压缩
# 依据：实测 echarts.min.js 1000KB、heilongjiang.json 143KB、bootstrap 227KB
# 均以未压缩形式传输，且 Cache-Control 为 no-cache（每次访问都要协商）
# ============================================================
STATIC_MAX_AGE = 600  # 静态资源浏览器缓存 10 分钟（开发期改文件后 Ctrl+F5 即可看到）


def _is_compressible(mimetype):
    if not mimetype:
        return False
    if mimetype.startswith('text/'):
        return True
    return mimetype in ('application/json', 'application/javascript',
                         'application/xml', 'image/svg+xml')


@app.after_request
def optimize_http_response(resp):
    accepts_gzip = 'gzip' in request.headers.get('Accept-Encoding', '')
    is_static = request.path.startswith('/static/')

    # 1) 静态资源：允许浏览器直接使用本地缓存，10 分钟内不再发起请求
    if is_static:
        resp.headers['Cache-Control'] = 'public, max-age=%d' % STATIC_MAX_AGE

    if (resp.status_code != 200 or not accepts_gzip
            or not _is_compressible(resp.mimetype)
            or resp.headers.get('Content-Encoding')
            or 'Range' in request.headers):
        return resp

    # 2) 静态大文件：用启动时预压缩好的字节，避免每次请求现场压 1MB
    if is_static:
        packed = _gzip_cache_get(request.path)
        if packed:
            resp.direct_passthrough = False
            resp.set_data(packed)
            resp.headers['Content-Encoding'] = 'gzip'
            resp.headers['Content-Length'] = str(len(packed))
            resp.vary.add('Accept-Encoding')
        return resp

    # 3) 页面与接口响应：体积小，现场压缩
    resp.direct_passthrough = False
    raw = resp.get_data()
    if len(raw) >= 1024:
        packed = gzip_compress(raw, 6)
        if len(packed) < len(raw) * 0.9:
            resp.set_data(packed)
            resp.headers['Content-Encoding'] = 'gzip'
            resp.headers['Content-Length'] = str(len(packed))
            resp.vary.add('Accept-Encoding')
    return resp


# ------------------------------------------------------------
# 静态资源 gzip 预压缩缓存：启动时预热，之后按 路径+mtime+大小 命中
# 文件一旦被改动（mtime 变化）就不再命中，开发时不会拿到旧内容
# ------------------------------------------------------------
_GZIP_CACHE = {}
_GZIP_EXTS = ('.js', '.css', '.json', '.svg')


def _gzip_cache_get(url_path):
    rel = url_path[len('/static/'):].replace('/', os.sep)
    full = os.path.normpath(os.path.join(app.static_folder, rel))
    try:
        st = os.stat(full)
    except OSError:
        return None
    return _GZIP_CACHE.get((full, int(st.st_mtime), st.st_size))


def warm_static_gzip():
    warmed = 0
    for root, _dirs, files in os.walk(app.static_folder):
        for name in files:
            if not name.lower().endswith(_GZIP_EXTS):
                continue
            full = os.path.join(root, name)
            try:
                st = os.stat(full)
                if st.st_size < 20480:
                    continue
                with open(full, 'rb') as f:
                    raw = f.read()
                _GZIP_CACHE[(full, int(st.st_mtime), st.st_size)] = gzip_compress(raw, 6)
                warmed += 1
            except OSError:
                continue
    return warmed


warm_static_gzip()



# ============================================================
# 数据库连接配置
# ============================================================
conn_str = (
    r'DRIVER={ODBC Driver 18 for SQL Server};'
    r'SERVER=localhost;'
    r'DATABASE=HeritageDB;'
    r'Trusted_Connection=yes;'
    r'Encrypt=No;'
    r'Connect Timeout=3;'       # 连接超时3秒，连不上就快速失败（默认15秒太久）
    r'MARS_Connection=yes;'     # 启用 MARS，允许单个连接上同时执行多个查询（减少连接占用）
)


# ============================================================
# 数据库备份目录：全局唯一配置点
# 默认 D:\Backup；换机器或换盘符时，设置环境变量 HERITAGE_BACKUP_DIR 即可，无需改代码
# 注意：备份/恢复由 SQL Server 服务账号执行，该目录需对其可读写
# ============================================================
BACKUP_DIR = os.environ.get('HERITAGE_BACKUP_DIR', r'D:\Backup')


# ============================================================
# 数据库连接池
# 作用：避免每次请求都重新建连接（建连接约300ms），复用连接后响应快 5-10 倍
# ============================================================
class DatabaseConnectionPool:
    """简单的线程安全数据库连接池。"""

    def __init__(self, connection_string, max_size=10, max_idle_time=300):
        self._conn_str = connection_string
        self._max_size = max_size        # 最大连接数
        self._max_idle_time = max_idle_time  # 连接最大空闲时间（秒），超时丢弃
        self._pool = []                   # 空闲连接列表：[(连接, 最后使用时间)]
        self._lock = threading.Lock()
        self._created = 0                 # 已创建的连接数（用于统计）

    def get_connection(self):
        """从池中获取一个连接，没有则新建。"""
        with self._lock:
            # 从池子尾部拿（LIFO，最近用过的最可能还活着）
            while self._pool:
                conn, last_used = self._pool.pop()
                idle_time = time.time() - last_used
                # 空闲时间 < 60秒：直接复用，不探活（本地数据库连接很稳定）
                if idle_time < 60:
                    return conn
                # 空闲时间 >= 60秒 且 < max_idle_time：探活后复用
                elif idle_time < self._max_idle_time:
                    try:
                        conn.cursor().execute("SELECT 1").fetchone()
                        return conn
                    except:
                        # 连接死了，扔掉
                        try:
                            conn.close()
                        except:
                            pass
                        self._created -= 1
                else:
                    # 超时了，扔掉
                    try:
                        conn.close()
                    except:
                        pass
                    self._created -= 1

        # 池子里没有可用的，新建一个
        # 重试最多2次，应对瞬时连接失败
        last_error = None
        for attempt in range(2):
            try:
                conn = pyodbc.connect(self._conn_str)
                with self._lock:
                    self._created += 1
                return conn
            except Exception as e:
                last_error = e
                if attempt < 1:
                    time.sleep(0.5)  # 等半秒再试
                    continue
        # 两次都失败，抛出
        raise last_error

    def release_connection(self, conn):
        """归还连接到池中。"""
        with self._lock:
            if len(self._pool) < self._max_size:
                self._pool.append((conn, time.time()))
            else:
                # 池子满了，直接关闭
                try:
                    conn.close()
                except:
                    pass
                self._created -= 1

    @property
    def stats(self):
        """返回连接池状态（调试用）。"""
        with self._lock:
            return {
                'idle': len(self._pool),
                'created': self._created,
                'in_use': self._created - len(self._pool)
            }

    def warmup(self, count=3):
        """
        连接池预热：提前创建 count 个连接放入池中。
        作用：避免第一个用户请求时才建连接导致的卡顿。
        """
        print(f"[连接池] 预热中，创建 {count} 个连接...")
        conns = []
        for i in range(count):
            try:
                conn = pyodbc.connect(self._conn_str)
                conns.append(conn)
                print(f"  ✓ 第 {i+1} 个连接建立成功")
            except Exception as e:
                print(f"  ✗ 第 {i+1} 个连接建立失败: {e}")
        # 全部放回池子
        with self._lock:
            for conn in conns:
                self._pool.append((conn, time.time()))
                self._created += 1
        print(f"[连接池] 预热完成，当前池内空闲连接: {len(self._pool)}")


# 全局连接池实例
db_pool = DatabaseConnectionPool(conn_str, max_size=10)


def warmup_connections(count=3):
    """
    预热数据库连接池：预先建立 count 个连接。
    避免第一个用户请求时才建立连接（建连接约 300ms）。
    """
    conns = []
    try:
        for _ in range(count):
            conn = db_pool.get_connection()
            conns.append(conn)
        print(f"[预热] 已建立 {count} 个数据库连接")
    except Exception as e:
        print(f"[预热] 数据库连接预热失败：{e}")
    finally:
        for conn in conns:
            db_pool.release_connection(conn)


def query_db(sql, params=None, fetch_all=True):
    """
    执行查询，返回字典列表 / 单个字典。
    使用连接池复用数据库连接。
    """
    conn = db_pool.get_connection()
    try:
        cursor = conn.cursor()
        if params:
            cursor.execute(sql, params)
        else:
            cursor.execute(sql)
        columns = [col[0] for col in cursor.description]
        if fetch_all:
            rows = cursor.fetchall()
            return [dict(zip(columns, row)) for row in rows]
        else:
            row = cursor.fetchone()
            return dict(zip(columns, row)) if row else None
    finally:
        db_pool.release_connection(conn)


def execute_db(sql, params=None):
    """执行 INSERT / UPDATE / DELETE，返回影响行数。"""
    conn = db_pool.get_connection()
    try:
        cursor = conn.cursor()
        if params:
            cursor.execute(sql, params)
        else:
            cursor.execute(sql)
        conn.commit()
        return cursor.rowcount
    finally:
        db_pool.release_connection(conn)


# ============================================================
# 工具函数：密码哈希 + Token 鉴权
# ============================================================
def hash_password(password):
    """SHA256 加密，与数据库 HASHBYTES('SHA2_256', ...) 一致。"""
    return hashlib.sha256(password.encode('utf-8')).hexdigest().upper()


# ==================== 登录限流 + 密码复杂度 ====================
# 登录失败计数：{"角色:账号": {"count": 失败次数, "lock_until": 锁定截止时间戳}}
# 键必须带角色前缀（user:/admin:/inheritor:），避免三个入口同名账号互相锁死。
_login_attempts = {}
LOGIN_MAX_FAILS = 5          # 最多失败次数
LOGIN_LOCK_SECONDS = 60      # 锁定时长（秒）

# 统一登录提示文案，三个入口（普通用户/管理员/传承人）保持一致
LOGIN_EMPTY_MSG = "账号和密码不能为空"
LOGIN_LOCKED_MSG = "账号已锁定，请 {remain} 秒后再试"
LOGIN_FAIL_MSG = "账号或密码错误（还剩 {remain} 次机会）"
LOGIN_TOO_MANY_MSG = "登录失败次数过多，账号已锁定 {seconds} 秒，请稍后再试"


def login_key(role, username):
    """生成带角色前缀的限流键。内存计数在服务重启后自然清空。"""
    return f"{role}:{username}"


def check_login_lock(username):
    """检查账号是否被登录锁定。返回 (is_locked, remain_seconds)。"""
    record = _login_attempts.get(username)
    if not record:
        return False, 0
    if record.get('lock_until', 0) > time.time():
        remain = int(record['lock_until'] - time.time())
        return True, remain
    # 锁定已过期，清除记录
    if record.get('lock_until', 0) > 0:
        _login_attempts.pop(username, None)
    return False, 0


def record_login_fail(username):
    """记录一次登录失败，达到阈值则锁定账号。"""
    record = _login_attempts.get(username, {'count': 0, 'lock_until': 0})
    record['count'] += 1
    if record['count'] >= LOGIN_MAX_FAILS:
        record['lock_until'] = time.time() + LOGIN_LOCK_SECONDS
        record['count'] = 0  # 重置计数，锁定期间不再累加
    _login_attempts[username] = record
    return record['count'], record.get('lock_until', 0) > time.time()


def reset_login_attempts(username):
    """登录成功后清除失败计数。"""
    _login_attempts.pop(username, None)


def validate_password_complexity(password):
    """密码复杂度校验：必须同时包含字母和数字，长度至少6位。
    返回 (is_valid, error_msg)。"""
    if len(password) < 6:
        return False, "密码至少6个字符"
    if not re.search(r'[A-Za-z]', password):
        return False, "密码必须包含字母"
    if not re.search(r'\d', password):
        return False, "密码必须包含数字"
    return True, ""


# ==================== JWT Token 鉴权 ====================
# 采用 JWT（JSON Web Token）无状态鉴权：Token 自身携带用户信息，后端无需存储。
# 服务重启后 Token 依然有效（只要未过期），避免每次改代码都要重新登录。
# 密钥从环境变量读取；未配置时回退到仅供本地开发调试的默认值（生产环境必须设置 HERITAGE_JWT_SECRET）
JWT_SECRET = os.environ.get('HERITAGE_JWT_SECRET', 'dev-only-insecure-secret-do-not-use-in-production')
JWT_EXPIRE_SECONDS = 24 * 60 * 60  # Token 有效期 24 小时


def _b64url_encode(data):
    """URL-safe Base64 编码，去掉结尾填充等号。"""
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _b64url_decode(data):
    """URL-safe Base64 解码，自动补回结尾填充等号。"""
    padding = 4 - len(data) % 4
    if padding != 4:
        data += '=' * padding
    return base64.urlsafe_b64decode(data.encode('ascii'))


def generate_token(user_info):
    """生成 JWT Token。
    user_info 为 dict，至少包含 user_id / username / role / permission。
    """
    header = {"alg": "HS256", "typ": "JWT"}
    payload = dict(user_info)
    payload["exp"] = int(time.time()) + JWT_EXPIRE_SECONDS
    payload["iat"] = int(time.time())

    header_b64 = _b64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))

    signing_input = f"{header_b64}.{payload_b64}".encode('ascii')
    signature = hmac.new(JWT_SECRET.encode('utf-8'), signing_input, hashlib.sha256).digest()
    signature_b64 = _b64url_encode(signature)

    return f"{header_b64}.{payload_b64}.{signature_b64}"


def verify_token(token):
    """验证 JWT 字符串，返回 payload；无效或过期返回 None。"""
    if not token or token.count('.') != 2:
        return None

    try:
        header_b64, payload_b64, signature_b64 = token.split('.')
        signing_input = f"{header_b64}.{payload_b64}".encode('ascii')
        expected_sig = hmac.new(JWT_SECRET.encode('utf-8'), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(signature_b64)
        # 用 hmac.compare_digest 防时序攻击
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64))
        # 检查过期
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def get_current_user():
    """从请求头 Authorization 中解析并验证 JWT，未登录或验证失败返回 None。"""
    auth_header = request.headers.get('Authorization', '')
    return verify_token(auth_header.replace('Bearer ', '').strip())


def get_page_admin():
    """页面级管理员校验：优先 Authorization 头，其次登录时写入的 HttpOnly Cookie。
    仅用于整页路由（/dashboard），API 仍以 Authorization 头为准。"""
    user = get_current_user()
    if not user or user.get('role') != 'admin':
        user = verify_token(request.cookies.get('admin_token', ''))
    if user and user.get('role') == 'admin':
        return user
    return None


def get_client_ip():
    """获取客户端真实IP。"""
    # 优先取 X-Forwarded-For（经过代理时）
    xff = request.headers.get('X-Forwarded-For', '')
    if xff:
        return xff.split(',')[0].strip()
    return request.remote_addr or 'unknown'


def log_admin_action(action_type, module, target, result='成功', admin_id=None, admin_name=None):
    """
    记录管理员操作日志。
    :param action_type: 操作类型（登录/新增/修改/删除/审核/启用/禁用/备份/恢复/ETL）
    :param module: 操作模块（项目管理/用户管理/...）
    :param target: 操作对象描述
    :param result: 成功/失败
    :param admin_id: 管理员ID（不传则从当前登录用户取）
    :param admin_name: 管理员账号名（不传则从当前登录用户取）
    """
    try:
        user = get_current_user()
        if admin_id is None and user:
            admin_id = user.get('user_id')
        if admin_name is None and user:
            admin_name = user.get('username')
        if not admin_name:
            admin_name = '未知'

        ip = get_client_ip()
        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO 操作日志 (管理员ID, 管理员账号, 操作类型, 操作模块, 操作对象, 操作结果, IP地址) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                admin_id, admin_name, action_type, module, target, result, ip
            )
            conn.commit()
        finally:
            db_pool.release_connection(conn)
    except Exception as e:
        # 日志记录失败不影响主业务
        print(f"[操作日志] 记录失败: {e}")


# ============================================================
# 图片上传工具函数
# ============================================================
ALLOWED_IMAGE_EXT = {'jpg', 'jpeg', 'png', 'webp', 'gif'}
MAX_IMAGE_SIZE = 2 * 1024 * 1024  # 2MB
MAX_IMAGE_DIMENSION = 4096  # 图片宽高上限（像素）

# 扩展名 → Pillow 格式名的映射
_EXT_TO_FORMAT = {
    'jpg': 'JPEG', 'jpeg': 'JPEG',
    'png': 'PNG',
    'webp': 'WEBP',
    'gif': 'GIF',
}


def save_uploaded_image(file_storage, sub_dir):
    """
    保存上传的图片，返回相对路径。
    校验流程：扩展名 → 文件大小 → Pillow 内容校验（真实图片/格式一致/尺寸/损坏）
    :param file_storage: request.files 里的文件对象
    :param sub_dir: 子目录名，'heritage' 或 'avatars'
    :return: (success, result) — 成功返回相对路径，失败返回错误信息
    """
    if not file_storage or file_storage.filename == '':
        return False, '未选择文件'

    # 获取扩展名（小写）
    ext = os.path.splitext(file_storage.filename)[1].lower().lstrip('.')
    if ext not in ALLOWED_IMAGE_EXT:
        return False, f'不支持的图片格式，仅允许 {", ".join(ALLOWED_IMAGE_EXT)}'

    # 校验文件大小
    file_storage.seek(0, 2)
    size = file_storage.tell()
    file_storage.seek(0)
    if size > MAX_IMAGE_SIZE:
        return False, f'图片大小不能超过 {MAX_IMAGE_SIZE // 1024 // 1024}MB'

    # ===== Pillow 内容校验 =====
    try:
        file_storage.seek(0)
        img = Image.open(file_storage)
        # 1. 验证图片是否损坏（verify 是只读校验，不加载像素）
        img.verify()
    except Exception:
        return False, '文件不是有效的图片或已损坏'

    # verify 后文件指针已移动，需重新打开
    try:
        file_storage.seek(0)
        img = Image.open(file_storage)
        img.load()  # 真正加载像素数据，确保图片完整可读
        # 2. 验证图片格式与扩展名一致
        actual_format = (img.format or '').upper()
        expected_format = _EXT_TO_FORMAT.get(ext, '')
        if actual_format != expected_format:
            return False, f'图片内容格式({actual_format})与扩展名(.{ext})不一致'
        # 3. 验证图片尺寸
        width, height = img.size
        if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
            return False, f'图片尺寸过大（{width}×{height}），宽高不能超过 {MAX_IMAGE_DIMENSION} 像素'
    except Exception:
        return False, '图片内容无法读取，可能已损坏'
    finally:
        try:
            img.close()
        except Exception:
            pass

    # 生成安全文件名：时间戳_随机数.扩展名
    timestamp = int(time.time())
    rand_num = random.randint(100000, 999999)
    safe_name = f'{timestamp}_{rand_num}.{ext}'

    # 保存目录
    save_dir = os.path.join(app.static_folder, 'images', sub_dir)
    os.makedirs(save_dir, exist_ok=True)

    save_path = os.path.join(save_dir, safe_name)
    file_storage.seek(0)
    file_storage.save(save_path)

    # 返回相对路径（前端可直接访问）
    relative_path = f'/static/images/{sub_dir}/{safe_name}'
    return True, relative_path


def delete_image_file(relative_path):
    """根据相对路径删除本地图片文件，删除失败不报错。"""
    if not relative_path or 'placeholder' in relative_path or 'default' in relative_path:
        return
    try:
        # 相对路径转绝对路径
        abs_path = os.path.join(app.root_path, relative_path.lstrip('/'))
        if os.path.exists(abs_path):
            os.remove(abs_path)
    except Exception as e:
        print(f"[图片删除] 失败: {e}")


def login_required(role=None):
    """
    登录验证装饰器。
    - 不带 role：只要登录就行
    - 带 role：必须是指定角色（如 'user'、'admin'）才能访问
    """
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user:
                return jsonify(success=False, error="请先登录"), 401
            if role and user.get('role') != role:
                return jsonify(success=False, error="权限不足"), 403
            return f(*args, **kwargs)
        return wrapper
    return decorator


def super_admin_required(f):
    """超级管理员权限验证装饰器。"""
    @wraps(f)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify(success=False, error="请先登录"), 401
        if user.get('role') != 'admin':
            return jsonify(success=False, error="权限不足"), 403
        if user.get('permission') != '超级管理员':
            return jsonify(success=False, error="需要超级管理员权限"), 403
        return f(*args, **kwargs)
    return wrapper


# ============================================================
# 页面路由（6个前端页面）
# ============================================================
@app.route('/')
def page_index():
    return render_template('index.html')

@app.route('/detail')
def page_detail():
    return render_template('detail.html')

@app.route('/login')
def page_login():
    return render_template('login.html')

@app.route('/favorites')
def page_favorites():
    return render_template('favorites.html')

@app.route('/profile')
def page_profile():
    return render_template('profile.html')

@app.route('/analysis')
def page_analysis():
    """独立分析页已下线：多维分析并入后台，管理员直接跳到后台页签，未登录先跳登录。"""
    if not get_page_admin():
        return redirect('/login')
    return redirect('/admin#analysis')

@app.route('/admin')
def page_admin():
    return render_template('admin.html')

@app.route('/inheritor')
def page_inheritor():
    return render_template('inheritor.html')


# ============================================================
# API 测试
# ============================================================
@app.route("/test_db")
def test_db():
    """测试数据库连通性。"""
    try:
        result = query_db("SELECT @@VERSION AS version;", fetch_all=False)
        return jsonify(success=True, sql_version=result['version'])
    except Exception as e:
        log_backend_error("数据库连通性测试失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


# ============================================================
# 字典接口：分类、地区
# ============================================================
@app.route("/api/categories")
def get_categories():
    """获取全部分类。"""
    try:
        sql = "SELECT 分类编号, 分类名称 FROM 分类 ORDER BY 分类编号"
        result = query_db(sql)
        return jsonify(success=True, data=result)
    except Exception as e:
        log_backend_error("查询分类失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


@app.route("/api/regions")
def get_regions():
    """获取全部地区。"""
    try:
        sql = "SELECT 地区编号, 地区名称 FROM 地区 ORDER BY 地区编号"
        result = query_db(sql)
        return jsonify(success=True, data=result)
    except Exception as e:
        log_backend_error("查询地区失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


@app.route("/api/regions/overview")
def get_regions_overview():
    """
    地区热度总览（一次聚合返回）：
    - regions：13 个地市视图里只返回有独立地区行的市，用于地图着色；
      "黑龙江省"这条省本级行不进地图、不着色。
    - province：本库上架项目的真实合计（含省本级），
      与 /api/projects 的 total、收藏/浏览实际计数保持一致。
    仅使用业务表聚合，不改表结构、不走数仓。
    """
    try:
        sql = """
            SELECT r.地区编号, r.地区名称,
                   COUNT(p.非遗编号) AS 项目数,
                   ISNULL(SUM(f.收藏数), 0) AS 收藏数,
                   ISNULL(SUM(v.浏览量), 0) AS 浏览量
            FROM 地区 r
            LEFT JOIN 非遗项目 p
                   ON p.地区编号 = r.地区编号 AND p.项目状态 = '上架'
            LEFT JOIN (SELECT 非遗编号, COUNT(*) AS 收藏数 FROM 收藏 GROUP BY 非遗编号) f
                   ON f.非遗编号 = p.非遗编号
            LEFT JOIN (SELECT 非遗编号, COUNT(*) AS 浏览量 FROM 浏览记录 GROUP BY 非遗编号) v
                   ON v.非遗编号 = p.非遗编号
            WHERE r.地区名称 <> N'黑龙江省'
            GROUP BY r.地区编号, r.地区名称
            ORDER BY r.地区编号
        """
        rows = query_db(sql)
        regions = []
        for row in rows:
            fav_count = int(row['收藏数'] or 0)
            view_count = int(row['浏览量'] or 0)
            project_count = int(row['项目数'] or 0)
            regions.append({
                '地区编号': row['地区编号'],
                '地区名称': row['地区名称'],
                '项目数': project_count,
                '收藏数': fav_count,
                '浏览量': view_count,
                '热度分': fav_count * 2 + view_count,
                '有数据': project_count > 0
            })
        province = {
            '地区名称': '黑龙江省',
            '项目数': sum(r['项目数'] for r in regions),
            '收藏数': sum(r['收藏数'] for r in regions),
            '浏览量': sum(r['浏览量'] for r in regions),
            '热度分': sum(r['热度分'] for r in regions)
        }
        # 上一段只汇总了地市；省本级（"黑龙江省"）项目不计入地图着色，
        # 但属于上架项目，必须计入全省合计，否则合计会少于 /api/projects 的 total。
        total_sql = """
            SELECT COUNT(p.非遗编号) AS 项目数,
                   ISNULL(SUM(f.收藏数), 0) AS 收藏数,
                   ISNULL(SUM(v.浏览量), 0) AS 浏览量,
                   ISNULL(SUM(CASE WHEN r.地区名称 = N'黑龙江省' THEN 1 ELSE 0 END), 0) AS 省本级项目数,
                   ISNULL(SUM(CASE WHEN r.地区名称 = N'黑龙江省' THEN f.收藏数 ELSE 0 END), 0) AS 省本级收藏数,
                   ISNULL(SUM(CASE WHEN r.地区名称 = N'黑龙江省' THEN v.浏览量 ELSE 0 END), 0) AS 省本级浏览量
            FROM 非遗项目 p
            JOIN 地区 r ON r.地区编号 = p.地区编号
            LEFT JOIN (SELECT 非遗编号, COUNT(*) AS 收藏数 FROM 收藏 GROUP BY 非遗编号) f
                   ON f.非遗编号 = p.非遗编号
            LEFT JOIN (SELECT 非遗编号, COUNT(*) AS 浏览量 FROM 浏览记录 GROUP BY 非遗编号) v
                   ON v.非遗编号 = p.非遗编号
            WHERE p.项目状态 = '上架'
        """
        totals = query_db(total_sql, fetch_all=False) or {}
        province_projects = int(totals.get('项目数') or 0)
        province_fav = int(totals.get('收藏数') or 0)
        province_views = int(totals.get('浏览量') or 0)
        level_projects = int(totals.get('省本级项目数') or 0)
        level_fav = int(totals.get('省本级收藏数') or 0)
        level_views = int(totals.get('省本级浏览量') or 0)
        province.update({
            '项目数': province_projects,
            '收藏数': province_fav,
            '浏览量': province_views,
            '热度分': province_fav * 2 + province_views,
            # 省本级归属：只用于卡片说明，不参与地图着色
            '省本级项目数': level_projects,
            '省本级收藏数': level_fav,
            '省本级浏览量': level_views,
            '省本级热度分': level_fav * 2 + level_views
        })
        return jsonify(success=True, data={'regions': regions, 'province': province})
    except Exception as e:
        log_backend_error("查询地区热度总览失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


# ============================================================
# 项目接口：列表 + 详情
# ============================================================
@app.route("/api/projects")
def get_projects():
    """
    获取项目列表，支持：
    - category_id  分类筛选
    - region_id    地区筛选
    - level        级别筛选
    - keyword      名称关键词模糊搜索
    - page         页码（默认1）
    - page_size    每页数量（默认12）
    """
    try:
        category_id = request.args.get('category_id', type=int)
        region_id = request.args.get('region_id', type=int)
        level = request.args.get('level', type=str)
        keyword = request.args.get('keyword', type=str)
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 12, type=int)
        sort = request.args.get('sort', type=str)  # sort=heat 时按热度分排序，默认按编号

        # ---- 动态拼接 WHERE 条件 ----
        where_parts = ["p.项目状态 = '上架'"]
        params = []

        if category_id:
            where_parts.append("p.分类编号 = ?")
            params.append(category_id)
        if region_id:
            where_parts.append("p.地区编号 = ?")
            params.append(region_id)
        if level:
            where_parts.append("p.非遗级别 = ?")
            params.append(level)
        if keyword:
            where_parts.append("p.非遗名称 LIKE ?")
            params.append(f"%{keyword}%")

        where_sql = " AND ".join(where_parts)

        # ---- 先查总数 ----
        count_sql = f"SELECT COUNT(*) AS total FROM 非遗项目 p WHERE {where_sql}"
        count_result = query_db(count_sql, params, fetch_all=False)
        total = count_result['total']

        # ---- 分页查询数据 ----
        # SQL Server 没有 LIMIT/OFFSET，用 TOP + 子查询方式实现分页（兼容所有版本）
        offset = (page - 1) * page_size
        heat_expr = ("((SELECT COUNT(*) FROM 收藏 f WHERE f.非遗编号 = p.非遗编号) * 2 "
                     "+ (SELECT COUNT(*) FROM 浏览记录 v WHERE v.非遗编号 = p.非遗编号))")
        if sort == 'heat':
            inner_order = ("((SELECT COUNT(*) FROM 收藏 f2 WHERE f2.非遗编号 = p2.非遗编号) * 2 "
                           "+ (SELECT COUNT(*) FROM 浏览记录 v2 WHERE v2.非遗编号 = p2.非遗编号)) DESC, "
                           "p2.非遗编号")
            outer_order = heat_expr + " DESC, p.非遗编号"
        else:
            inner_order = "p2.非遗编号"
            outer_order = "p.非遗编号"
        data_sql = f"""
            SELECT TOP {page_size}
                p.非遗编号,
                p.非遗名称,
                c.分类名称,
                r.地区名称,
                p.非遗级别,
                p.简介,
                p.图片,
                p.创建时间,
                (SELECT COUNT(*) FROM 浏览记录 v WHERE v.非遗编号 = p.非遗编号) AS 浏览量,
                (SELECT COUNT(*) FROM 收藏 f WHERE f.非遗编号 = p.非遗编号) AS 收藏数,
                {heat_expr} AS 热度分
            FROM 非遗项目 p
            JOIN 分类 c ON p.分类编号 = c.分类编号
            JOIN 地区 r ON p.地区编号 = r.地区编号
            WHERE {where_sql}
              AND p.非遗编号 NOT IN (
                  SELECT TOP {offset} 非遗编号
                  FROM 非遗项目 p2
                  WHERE {where_sql}
                  ORDER BY {inner_order}
              )
            ORDER BY {outer_order}
        """
        # 注意：params 出现两次（WHERE 在内外层各一次）
        data = query_db(data_sql, params + params)

        return jsonify(
            success=True,
            data=data,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=(total + page_size - 1) // page_size if total > 0 else 0
        )
    except Exception as e:
        log_backend_error("查询项目列表失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


@app.route("/api/projects/<int:pid>")
def get_project_detail(pid):
    """获取项目详情，含传承人信息、浏览量。"""
    try:
        sql = """
            SELECT
                p.非遗编号,
                p.非遗名称,
                c.分类编号,
                c.分类名称,
                r.地区编号,
                r.地区名称,
                p.非遗级别,
                p.项目状态,
                p.简介,
                p.图片,
                p.创建时间,
                i.传承人账号ID,
                i.姓名 AS 传承人姓名,
                i.个人简介 AS 传承人简介,
                i.头像 AS 传承人头像,
                i.认证级别,
                i.认证单位,
                (SELECT COUNT(*) FROM 收藏 f WHERE f.非遗编号 = p.非遗编号) AS 收藏数
            FROM 非遗项目 p
            JOIN 分类 c ON p.分类编号 = c.分类编号
            JOIN 地区 r ON p.地区编号 = r.地区编号
            LEFT JOIN 传承人 i ON p.传承人账号ID = i.传承人账号ID
            WHERE p.非遗编号 = ?
        """
        project = query_db(sql, [pid], fetch_all=False)
        if not project:
            return jsonify(success=False, error="该非遗项目不存在"), 404

        # 下架项目仅管理员可查看：沿用 JWT（Authorization）或 admin_token Cookie
        if project.get('项目状态') != '上架' and not get_page_admin():
            return jsonify(success=False, error="该项目已下架，仅管理员可查看"), 403

        # 补充浏览量
        view_sql = "SELECT COUNT(*) AS 浏览量 FROM 浏览记录 WHERE 非遗编号 = ?"
        view_result = query_db(view_sql, [pid], fetch_all=False)
        project['浏览量'] = view_result['浏览量']

        return jsonify(success=True, data=project)
    except Exception as e:
        log_backend_error("查询项目详情失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


@app.route("/api/projects/random")
def get_random_project():
    """
    随机探访一个上架非遗项目。
    - exclude：排除的项目编号，避免连续两次点到同一个；
    - 优先返回有封面的项目，无封面项目仅在无更好选择时兜底；
    - 查不到时返回 success=False 的友好提示，不抛 500。
    """
    try:
        exclude = request.args.get('exclude', 0, type=int) or 0
        sql = """
            SELECT TOP 1 p.非遗编号, p.非遗名称
            FROM 非遗项目 p
            WHERE p.项目状态 = '上架'
              AND p.非遗编号 <> ?
            ORDER BY
                CASE WHEN p.图片 IS NOT NULL AND LTRIM(RTRIM(p.图片)) <> '' THEN 0 ELSE 1 END,
                NEWID()
        """
        project = query_db(sql, [exclude], fetch_all=False)
        if not project:
            return jsonify(success=False, error="暂无可探访的非遗项目，请稍后再试")
        return jsonify(success=True, data=project)
    except Exception as e:
        log_backend_error("随机探访项目失败", e)
        return jsonify(success=False, error="随机探访暂时不可用，已为你跳转到项目列表")


@app.route("/api/projects/<int:pid>/similar")
def get_similar_projects(pid):
    """
    获取"你可能也喜欢"推荐（最多 4 条）。
    优先级：同分类且同地区(0) > 同分类(1) > 同地区(2) > 全省热门(3)；
    同级按收藏数、浏览量降序。只推荐上架项目，游客可用。
    登录用户会排除自己已收藏的项目；游客不排除。
    """
    try:
        info = query_db(
            "SELECT 分类编号, 地区编号 FROM 非遗项目 WHERE 非遗编号 = ?",
            [pid], fetch_all=False
        )
        if not info:
            return jsonify(success=True, data=[])

        user = get_current_user()
        user_id = user.get('user_id') if user else None
        exclude_sql = ""
        params = [
            info['分类编号'], info['地区编号'], info['分类编号'], info['地区编号'],
            pid
        ]
        if user_id:
            # 已收藏的项目不再推荐；排除后仍按原优先级取 TOP 4（补位不回落已收藏项）
            exclude_sql = " AND p.非遗编号 NOT IN (SELECT 非遗编号 FROM 收藏 WHERE 用户ID = ?) "
            params.append(user_id)

        sql = """
            SELECT TOP 4
                p.非遗编号, p.非遗名称, p.图片, p.非遗级别,
                c.分类名称, r.地区名称,
                (SELECT COUNT(*) FROM 收藏 f WHERE f.非遗编号 = p.非遗编号) AS 收藏数,
                (SELECT COUNT(*) FROM 浏览记录 v WHERE v.非遗编号 = p.非遗编号) AS 浏览量,
                CASE
                    WHEN p.分类编号 = ? AND p.地区编号 = ? THEN 0
                    WHEN p.分类编号 = ? THEN 1
                    WHEN p.地区编号 = ? THEN 2
                    ELSE 3
                END AS 匹配度
            FROM 非遗项目 p
            JOIN 分类 c ON p.分类编号 = c.分类编号
            JOIN 地区 r ON p.地区编号 = r.地区编号
            WHERE p.非遗编号 <> ?
              AND p.项目状态 = '上架'
        """ + exclude_sql + """
            ORDER BY 匹配度 ASC, 收藏数 DESC, 浏览量 DESC, p.非遗编号 DESC
        """
        similar = query_db(sql, params)
        return jsonify(success=True, data=similar)
    except Exception as e:
        log_backend_error("查询相似推荐失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG), 500


# ============================================================
# 浏览记录上报
# ============================================================
@app.route("/api/projects/<int:pid>/view", methods=["POST"])
def add_view_log(pid):
    """
    上报浏览记录。
    - 登录用户：从 token 解析 user_id
    - 游客：user_id 为 NULL
    - 自动采集 IP 地址
    """
    try:
        user = get_current_user()
        user_id = user['user_id'] if user else None
        ip = request.remote_addr

        sql = """
            INSERT INTO 浏览记录 (用户ID, 非遗编号, 浏览时间, IP地址)
            VALUES (?, ?, GETDATE(), ?)
        """
        execute_db(sql, [user_id, pid, ip])
        return jsonify(success=True, message="浏览记录保存成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 登录接口（普通用户 + 管理员）
# ============================================================
@app.route("/api/auth/register", methods=["POST"])
def user_register():
    """普通用户注册。"""
    try:
        data = request.get_json(silent=True) or {}
        username = (data.get('username') or '').strip()
        password = data.get('password') or ''
        confirm_password = data.get('confirm_password') or ''

        if not username or not password:
            return jsonify(success=False, error="账号和密码不能为空"), 400
        if len(username) < 3:
            return jsonify(success=False, error="账号至少3个字符"), 400
        # 密码复杂度校验：必须同时包含字母和数字
        valid, err_msg = validate_password_complexity(password)
        if not valid:
            return jsonify(success=False, error=err_msg), 400
        if password != confirm_password:
            return jsonify(success=False, error="两次密码输入不一致"), 400

        # 检查账号是否已存在
        exist = query_db(
            "SELECT 用户ID FROM 普通用户 WHERE 账号名 = ?",
            [username], fetch_all=False
        )
        if exist:
            return jsonify(success=False, error="该账号已被注册"), 400

        hashed_pwd = hash_password(password)
        sql = """
            INSERT INTO 普通用户 (账号名, 密码, 用户状态, 注册时间)
            VALUES (?, ?, '正常', GETDATE())
        """
        execute_db(sql, [username, hashed_pwd])

        return jsonify(success=True, message="注册成功，请登录")
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


@app.route("/api/auth/login", methods=["POST"])
def user_login():
    """普通用户登录，返回 token。"""
    try:
        data = request.get_json()
        username = (data.get('username') or '').strip()
        password = data.get('password') or ''

        if not username or not password:
            return jsonify(success=False, error=LOGIN_EMPTY_MSG), 400

        # 登录限流检查（键带角色前缀，避免与管理员/传承人同名账号互相锁死）
        fail_key = login_key('user', username)
        locked, remain = check_login_lock(fail_key)
        if locked:
            return jsonify(success=False, error=LOGIN_LOCKED_MSG.format(remain=remain)), 429

        hashed_pwd = hash_password(password)
        sql = """
            SELECT 用户ID, 账号名, 用户状态
            FROM 普通用户
            WHERE 账号名 = ? AND 密码 = ?
        """
        user = query_db(sql, [username, hashed_pwd], fetch_all=False)

        if not user:
            fail_count, is_locked = record_login_fail(fail_key)
            if is_locked:
                return jsonify(success=False, error=LOGIN_TOO_MANY_MSG.format(seconds=LOGIN_LOCK_SECONDS)), 429
            return jsonify(success=False, error=LOGIN_FAIL_MSG.format(
                remain=LOGIN_MAX_FAILS - fail_count)), 401

        if user['用户状态'] == '禁用':
            return jsonify(success=False, error="该账号已被禁用"), 403

        # 登录成功，清除失败计数
        reset_login_attempts(fail_key)

        user_info = {
            "user_id": user['用户ID'],
            "username": user['账号名'],
            "role": "user"
        }
        token = generate_token(user_info)

        return jsonify(
            success=True,
            token=token,
            user=user_info,
            message="登录成功"
        )
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/login", methods=["POST"])
def admin_login():
    """管理员登录，返回 token。"""
    try:
        data = request.get_json()
        username = (data.get('username') or '').strip()
        password = data.get('password') or ''

        if not username or not password:
            return jsonify(success=False, error=LOGIN_EMPTY_MSG), 400

        # 登录限流检查（键带角色前缀，避免与普通用户/传承人同名账号互相锁死）
        fail_key = login_key('admin', username)
        locked, remain = check_login_lock(fail_key)
        if locked:
            return jsonify(success=False, error=LOGIN_LOCKED_MSG.format(remain=remain)), 429

        hashed_pwd = hash_password(password)
        sql = """
            SELECT 管理员账号ID, 账号名, 权限信息
            FROM 管理员
            WHERE 账号名 = ? AND 密码 = ?
        """
        admin = query_db(sql, [username, hashed_pwd], fetch_all=False)

        if not admin:
            log_admin_action('登录', '系统管理', f'账号:{username}', result='失败', admin_name=username)
            fail_count, is_locked = record_login_fail(fail_key)
            if is_locked:
                return jsonify(success=False, error=LOGIN_TOO_MANY_MSG.format(seconds=LOGIN_LOCK_SECONDS)), 429
            return jsonify(success=False, error=LOGIN_FAIL_MSG.format(
                remain=LOGIN_MAX_FAILS - fail_count)), 401

        # 登录成功，清除失败计数
        reset_login_attempts(fail_key)

        user_info = {
            "user_id": admin['管理员账号ID'],
            "username": admin['账号名'],
            "role": "admin",
            "permission": admin['权限信息']
        }
        token = generate_token(user_info)
        log_admin_action('登录', '系统管理', '管理员登录', admin_id=admin['管理员账号ID'], admin_name=admin['账号名'])

        resp = jsonify(
            success=True,
            token=token,
            user=user_info,
            message="登录成功"
        )
        # 供 /dashboard 整页路由做服务端管理员校验（API 仍使用 Authorization 头）
        resp.set_cookie(
            'admin_token', token,
            max_age=JWT_EXPIRE_SECONDS,
            httponly=True,
            samesite='Lax',
            path='/'
        )
        return resp
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 寄语关键词：规则提取 + 入库
# 纯本地规则，不联网、不依赖第三方库。
# ============================================================
# 句子切分：中英文标点与空白
KEYWORD_SPLIT_RE = re.compile(r'[，。、；：！？,.!?;:\s“”‘’"\'（）()《》〈〉【】\[\]…—\-·/]+')

# ============================================================
# 寄语关键词领域词表
# 底表来自 danmaku_keywords.json 里 52 条人工标注实际用过的 131 个词，
# 再补入语料中出现但漏收的 14 个词；按三档赋权（最长匹配优先）：
#   3 = 具体意象（看得见、摸得着的物象/场景细节）
#   2 = 情感评价 / 具名实体（项目、技艺、人物、地点）
#   1 = 泛实体（抽象概念、泛称）
#   0 = 废词，直接丢弃
# ============================================================
KEYWORD_IMAGE = set("""
窗花 剪刀 红纸 挂钱 驴皮 竹签 窑火 纹路 拉坯 泥土 面包 麦香 鳞纹 白桦林 江河 篝火 茶桌
书房 小院 展柜 新的窗 唱腔 调门 光影 戏台 村口戏台 乡村戏台 庙会 剧场 一针一线 土与火 鱼皮
黑陶罐 花样 年轻人 东北剪纸 老手艺 中央大街 桦树皮船 大兴安岭 皮影
""".split())

KEYWORD_SENTI_OR_NAME = set("""
守护非遗 驻足 祝福 继续传 线条粗犷 构图饱满 乌亮 黑如漆 亮如镜 慢工出细活
匠心 安静 老味道 俄式风情 老字号 外壳硬 内心软 传承 笑声 喝彩 热辣 幽默 真功夫
有人唱 有人跳 乡愁 乡土记忆 百年记忆 民间智慧 江河记忆 手传心记 吉祥话 人与自然
方正剪纸 海伦剪纸 望奎皮影 皮影戏 绥棱黑陶 二人转 一丑一旦 伊玛堪 古伦木沓节 秋林大列巴
满族风情 母亲 奶奶 老艺人 匠人 族人 狩猎民族 鄂伦春人 新观众 赫哲 赫哲人 赫哲族
鱼皮衣 桦皮船 桦皮器皿 树皮 山林 工序 缝合 手艺 桦树皮技艺 节日 调子
""".split())

KEYWORD_GENERIC_ENTITY = set("""
剪纸 非遗 年俗 年味 四季 团圆 忠奸 英雄史诗 老故事 日常生活 生活方式
守护 黑陶 秋林 哈尔滨 三江 叶子 水声 剥皮 说唱扮舞 接地气 一剪一刻 幕后
""".split())

# 废词：直接挡掉
KEYWORD_STOP = set("""
年年 这一代 几百年 时间 答案 味道 温度 生活 日常 性格 童年 小时候
""".split())

# 语料中实际出现、但 131 词表未收录的补词
KEYWORD_EXTRA = set("""
剪纸 守护 赫哲 鱼皮 非遗 江河记忆 戏台 年俗 匠人 一针一线 吉祥话 人与自然 手传心记 土与火
更多人看见
""".split())

# 仅辅词：本身是残句、谓词片段或比喻性泛物象，单独上屏读不通（如"新的窗""外壳硬"），
# 只能当辅词，不参与主词评选
KEYWORD_AUX_ONLY = set("""
新的窗 外壳硬 内心软 更多人看见 继续传 驻足 线条粗犷 构图饱满 乌亮 黑如漆 亮如镜
有人唱 有人跳 手传心记 守护 剥皮 忠奸 叶子
""".split())

def _load_keyword_lexicon():
    words = set()
    path = os.path.join(os.path.dirname(__file__), 'static', 'js', 'danmaku_keywords.json')
    try:
        with open(path, 'r', encoding='utf-8') as f:
            for item in json.load(f).get('words', {}).values():
                words.update(item.get('keywords') or [])
    except Exception:
        pass
    words |= KEYWORD_EXTRA
    words -= KEYWORD_STOP
    weights = {}
    for w in words:
        if w in KEYWORD_IMAGE:
            weights[w] = 3
        elif w in KEYWORD_SENTI_OR_NAME:
            weights[w] = 2
        else:
            weights[w] = 1
    return weights

KEYWORD_WEIGHTS = _load_keyword_lexicon()
KEYWORD_MAXLEN = max((len(w) for w in KEYWORD_WEIGHTS), default=2)


def _keyword_context_names(cursor, pid):
    """当前项目的名称、分类名、地区名：一律不得作主词，最多当辅词。"""
    try:
        cursor.execute("""
            SELECT p.非遗名称, c.分类名称, r.地区名称
            FROM 非遗项目 p
            JOIN 分类 c ON p.分类编号 = c.分类编号
            JOIN 地区 r ON p.地区编号 = r.地区编号
            WHERE p.非遗编号 = ?
        """, pid)
        row = cursor.fetchone()
    except Exception:
        return set()
    if not row:
        return set()
    names = set()
    for value in row:
        if not value:
            continue
        value = str(value).strip()
        names.add(value)
        # 去掉行政区后缀，兼容口语写法（哈尔滨市 -> 哈尔滨）
        for suffix in ('市', '省', '县', '区', '自治州'):
            if len(value) > len(suffix) and value.endswith(suffix):
                names.add(value[: -len(suffix)])
    return names


def extract_message_keywords(text, context_names=None, limit=3):
    """
    从一句寄语里按领域词表做最长匹配，返回 2~3 个关键词，第一个为主词。

    - 词表分三档：具体意象(3) > 情感/具名实体(2) > 泛实体(1)，废词(0)直接挡掉；
    - 主词取权重最高者，同级取出现位置靠前者；
    - 当前项目的名称、分类名、地区名只能当辅词，不能当主词；
    - "仅辅词"档（KEYWORD_AUX_ONLY）里的残句/谓词片段也只能当辅词；
    - 主词一个都提不出时返回空列表，不上弹幕（不拿辅词顶替）。
    """
    if not isinstance(text, str):
        return []
    text = text.strip()
    if not text:
        return []

    ctx = {x for x in (context_names or set()) if x}
    matches = []          # (word, pos, weight, is_context)
    i = 0
    n = len(text)
    while i < n:
        hit = None
        for L in range(min(KEYWORD_MAXLEN, n - i), 1, -1):
            cand = text[i:i + L]
            weight = KEYWORD_WEIGHTS.get(cand)
            if weight is None:
                continue
            is_ctx = cand in ctx
            hit = (cand, i, weight, is_ctx)
            break
        if hit:
            matches.append(hit)
            i += len(hit[0])
        else:
            i += 1

    if not matches:
        return []

    # 去重（同一词只保留首次出现）
    seen = set()
    uniq = []
    for m in matches:
        if m[0] in seen:
            continue
        seen.add(m[0])
        uniq.append(m)

    non_ctx = [m for m in uniq if not m[3]]
    ctx_words = [m for m in uniq if m[3]]
    # 主词候选要同时满足：非上下文词 + 不是"仅辅词"；一个都不剩就不上弹幕
    primary_pool = [m for m in non_ctx if m[0] not in KEYWORD_AUX_ONLY]
    if not primary_pool:
        return []

    primary_pool.sort(key=lambda m: (-m[2], m[1], -len(m[0])))
    primary = primary_pool[0][0]
    picked = [primary]
    rest = [m for m in non_ctx if m[0] != primary]
    rest.sort(key=lambda m: (-m[2], m[1], -len(m[0])))
    for m in rest:
        if len(picked) >= limit:
            break
        picked.append(m[0])
    # 上下文词只作为辅词补位，不挤掉主词
    if len(picked) < limit:
        ctx_words.sort(key=lambda m: m[1])
        for m in ctx_words:
            if len(picked) >= limit:
                break
            if m[0] not in picked:
                picked.append(m[0])
    return picked


def rebuild_message_keywords(cursor, user_id, pid, message):
    """
    在调用方的事务内重建一条寄语的词：先删旧行，再按顺序插入新词。
    寄语为空时只删不插；提不出词时也不写任何行。
    """
    cursor.execute(
        "DELETE FROM 寄语关键词 WHERE 用户ID = ? AND 非遗编号 = ?",
        user_id, pid
    )
    if not isinstance(message, str) or message.strip() == '':
        return []
    context_names = _keyword_context_names(cursor, pid)
    words = extract_message_keywords(message, context_names)
    for order, word in enumerate(words, 1):
        cursor.execute(
            "INSERT INTO 寄语关键词 (用户ID, 非遗编号, 关键词, 排序) VALUES (?, ?, ?, ?)",
            user_id, pid, word, order
        )
    return words


def attach_message_keywords(items):
    """把 SQL 里的 关键词串 拆成 关键词 数组与 主关键词 字符串。"""
    for item in items:
        raw = item.pop('关键词串', None)
        words = [w for w in str(raw).split('|') if w] if raw else []
        item['关键词'] = words
        item['主关键词'] = words[0] if words else ''
    return items


# ============================================================
# 收藏接口（toggle 模式：已收藏则取消，未收藏则添加）
# ============================================================
@app.route("/api/favorites/<int:pid>/status", methods=["GET"])
@login_required(role='user')
def get_favorite_status(pid):
    """
    查询当前用户是否已收藏指定项目。
    返回：is_favorite: True/False
    """
    try:
        user = get_current_user()
        user_id = user['user_id']

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT 1 FROM 收藏 WHERE 用户ID = ? AND 非遗编号 = ?",
                user_id, pid
            )
            is_favorite = cursor.fetchone() is not None

        finally:
            db_pool.release_connection(conn)
        return jsonify(success=True, is_favorite=is_favorite)
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/favorites/<int:pid>/toggle", methods=["POST"])
@login_required(role='user')
def toggle_favorite(pid):
    """
    切换收藏状态（toggle）。
    用户身份从 token 解析，不再接收前端传来的 user_id。
    支持可选的"守护寄语"（仅首次收藏时写入）。
    """
    try:
        user = get_current_user()
        user_id = user['user_id']

        data = request.get_json(silent=True) or {}
        message = data.get('message', None)

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()

            # 检查是否已收藏
            cursor.execute(
                "SELECT 1 FROM 收藏 WHERE 用户ID = ? AND 非遗编号 = ?",
                user_id, pid
            )
            exists = cursor.fetchone() is not None

            if exists:
                # 取消收藏
                cursor.execute(
                    "DELETE FROM 收藏 WHERE 用户ID = ? AND 非遗编号 = ?",
                    user_id, pid
                )
                msg = "已取消收藏"
                is_favorite = False
            else:
                # 添加收藏；仅当带寄语时记录寄语时间
                has_message = isinstance(message, str) and message.strip() != ''
                cursor.execute(
                    "INSERT INTO 收藏 (用户ID, 非遗编号, 收藏时间, 守护寄语, 寄语时间) "
                    "VALUES (?, ?, GETDATE(), ?, CASE WHEN ? = 1 THEN GETDATE() ELSE NULL END)",
                    user_id, pid, message, 1 if has_message else 0
                )
                # 同一事务内重建这条寄语的词；无寄语则不写行
                rebuild_message_keywords(cursor, user_id, pid, message if has_message else '')
                msg = "收藏成功"
                is_favorite = True

            conn.commit()

        finally:
            db_pool.release_connection(conn)
        return jsonify(success=True, message=msg, is_favorite=is_favorite)
    except pyodbc.Error as e:
        # 触发器 THROW 50001 拦截：禁用用户禁止收藏（抛 ProgrammingError）
        if '50001' in str(e):
            return jsonify(success=False, error="该用户已被禁用，禁止收藏"), 400
        return jsonify(success=False, error=str(e)), 500
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/favorites/<int:pid>/message", methods=["PUT"])
@login_required(role='user')
def update_favorite_message(pid):
    """
    更新已收藏项目的守护寄语。
    一个用户对一个项目只有一条寄语，可修改、可清空（传空字符串）。
    前置条件：用户必须已收藏该项目。
    """
    try:
        user = get_current_user()
        user_id = user['user_id']

        data = request.get_json(silent=True) or {}
        message = data.get('message', '')

        if message and len(message) > 200:
            return jsonify(success=False, error="寄语不能超过200字"), 400

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()

            # 检查是否已收藏
            cursor.execute(
                "SELECT 1 FROM 收藏 WHERE 用户ID = ? AND 非遗编号 = ?",
                user_id, pid
            )
            exists = cursor.fetchone() is not None

            if not exists:
                return jsonify(success=False, error="请先收藏该项目再写寄语"), 400

            # 更新寄语（空字符串则清空）；有内容时同步刷新寄语时间
            has_message = isinstance(message, str) and message.strip() != ''
            cursor.execute(
                "UPDATE 收藏 SET 守护寄语 = ?, "
                "寄语时间 = CASE WHEN ? = 1 THEN GETDATE() ELSE NULL END "
                "WHERE 用户ID = ? AND 非遗编号 = ?",
                message if has_message else None, 1 if has_message else 0, user_id, pid
            )
            # 同一事务内重建词：改寄语换词，清空寄语则删光
            rebuild_message_keywords(cursor, user_id, pid, message if has_message else '')
            conn.commit()

            return jsonify(success=True, message="寄语已更新")
        finally:
            db_pool.release_connection(conn)
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


@app.route("/api/projects/<int:pid>/messages", methods=["GET"])
def get_project_messages(pid):
    """获取某个项目的守护寄语列表（最新优先，分页）。"""
    try:
        page = request.args.get('page', 1, type=int)
        size = request.args.get('size', 20, type=int)
        offset = (page - 1) * size

        # 查总数
        count_sql = """
            SELECT COUNT(*) AS total
            FROM 收藏 f
            JOIN 普通用户 u ON f.用户ID = u.用户ID
            WHERE f.非遗编号 = ? AND f.守护寄语 IS NOT NULL AND f.守护寄语 <> ''
        """
        count_row = query_db(count_sql, [pid], fetch_all=False)
        total = count_row['total'] if count_row else 0

        # 查列表（最新优先）
        list_sql = """
            SELECT
                u.账号名,
                f.守护寄语,
                f.收藏时间,
                COALESCE(f.寄语时间, f.收藏时间) AS 寄语时间,
                p.非遗名称,
                (SELECT STRING_AGG(k.关键词, N'|') WITHIN GROUP (ORDER BY k.排序)
                 FROM 寄语关键词 k
                 WHERE k.用户ID = f.用户ID AND k.非遗编号 = f.非遗编号) AS 关键词串
            FROM 收藏 f
            JOIN 普通用户 u ON f.用户ID = u.用户ID
            JOIN 非遗项目 p ON f.非遗编号 = p.非遗编号
            WHERE f.非遗编号 = ? AND f.守护寄语 IS NOT NULL AND f.守护寄语 <> ''
            ORDER BY COALESCE(f.寄语时间, f.收藏时间) DESC, f.收藏时间 DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """
        messages = attach_message_keywords(query_db(list_sql, [pid, offset, size]))

        return jsonify(success=True, data={
            'items': messages,
            'page': page,
            'size': size,
            'total': total
        })
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/messages/latest")
def get_latest_messages():
    """
    跨项目取最新的守护寄语（首页展示带使用）。
    参数 size：返回条数，默认 8，限制 1~12。
    """
    try:
        size = request.args.get('size', 8, type=int)
        size = max(1, min(size, 12))

        sql = """
            SELECT TOP (?)
                p.非遗编号,
                p.非遗名称,
                u.账号名,
                f.守护寄语,
                f.收藏时间,
                COALESCE(f.寄语时间, f.收藏时间) AS 寄语时间,
                (SELECT STRING_AGG(k.关键词, N'|') WITHIN GROUP (ORDER BY k.排序)
                 FROM 寄语关键词 k
                 WHERE k.用户ID = f.用户ID AND k.非遗编号 = f.非遗编号) AS 关键词串
            FROM 收藏 f
            JOIN 普通用户 u ON f.用户ID = u.用户ID
            JOIN 非遗项目 p ON f.非遗编号 = p.非遗编号
            WHERE f.守护寄语 IS NOT NULL
              AND LTRIM(RTRIM(f.守护寄语)) <> ''
              AND p.项目状态 = '上架'
            ORDER BY COALESCE(f.寄语时间, f.收藏时间) DESC, f.收藏时间 DESC
        """
        items = attach_message_keywords(query_db(sql, [size]))
        return jsonify(success=True, data={'items': items})
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/favorites")
@login_required(role='user')
def get_my_favorites():
    """获取当前用户的收藏列表。"""
    try:
        user = get_current_user()
        user_id = user['user_id']

        sql = """
            SELECT
                p.非遗编号,
                p.非遗名称,
                p.非遗级别,
                p.图片,
                c.分类名称,
                r.地区名称,
                (SELECT COUNT(*) FROM 收藏 f2 WHERE f2.非遗编号 = p.非遗编号) AS 收藏数,
                (SELECT COUNT(*) FROM 浏览记录 v WHERE v.非遗编号 = p.非遗编号) AS 浏览量,
                f.收藏时间,
                f.守护寄语
            FROM 收藏 f
            JOIN 非遗项目 p ON f.非遗编号 = p.非遗编号
            JOIN 分类 c ON p.分类编号 = c.分类编号
            JOIN 地区 r ON p.地区编号 = r.地区编号
            WHERE f.用户ID = ?
            ORDER BY f.收藏时间 DESC
        """
        result = query_db(sql, [user_id])
        return jsonify(success=True, data=result)
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 用户个人中心
# ============================================================
@app.route("/api/user/profile", methods=["GET"])
@login_required(role='user')
def user_profile():
    """获取当前用户基本信息。"""
    try:
        user = get_current_user()
        user_id = user['user_id']

        sql = """
            SELECT 用户ID, 账号名, 用户状态, 注册时间
            FROM 普通用户
            WHERE 用户ID = ?
        """
        profile = query_db(sql, [user_id], fetch_all=False)
        if not profile:
            return jsonify(success=False, error="用户不存在"), 404

        # 统计一下收藏数，丰富信息
        fav_count = query_db(
            "SELECT COUNT(*) AS cnt FROM 收藏 WHERE 用户ID = ?",
            [user_id], fetch_all=False)

        result = {
            '用户ID': profile['用户ID'],
            '账号名': profile['账号名'],
            '用户状态': profile['用户状态'],
            '注册时间': str(profile['注册时间']) if profile['注册时间'] else None,
            '收藏数': fav_count['cnt'] if fav_count else 0
        }
        return jsonify(success=True, data=result)
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/user/password", methods=["PATCH"])
@login_required(role='user')
def user_change_password():
    """修改密码。需要验证旧密码。"""
    try:
        user = get_current_user()
        user_id = user['user_id']

        d = request.get_json(silent=True) or {}
        old_password = d.get('old_password') or ''
        new_password = d.get('new_password') or ''
        confirm_password = d.get('confirm_password') or ''

        if not old_password or not new_password:
            return jsonify(success=False, error="旧密码和新密码不能为空"), 400
        if len(new_password) < 6:
            return jsonify(success=False, error="新密码长度不能少于 6 位"), 400
        if new_password != confirm_password:
            return jsonify(success=False, error="两次输入的新密码不一致"), 400
        if old_password == new_password:
            return jsonify(success=False, error="新密码不能与旧密码相同"), 400

        # 验证旧密码
        hashed_old = hash_password(old_password)
        existing = query_db(
            "SELECT 用户ID FROM 普通用户 WHERE 用户ID = ? AND 密码 = ?",
            [user_id, hashed_old], fetch_all=False)
        if not existing:
            return jsonify(success=False, error="旧密码错误"), 400

        # 更新密码
        hashed_new = hash_password(new_password)
        execute_db("UPDATE 普通用户 SET 密码=? WHERE 用户ID=?", [hashed_new, user_id])
        return jsonify(success=True, message="密码修改成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 多维分析接口（全部调用数仓存储过程，真正用上数据仓库！）
# ============================================================
@app.route("/api/analysis/hot")
@login_required()
def analysis_hot_ranking():
    """【数仓】收藏热度排行 TOP N（调用 sp_HotRanking）。"""
    try:
        top = request.args.get('top', 10, type=int)
        result = query_db("EXEC sp_HotRanking @p_top_n=?", [top])
        return jsonify(success=True, data=result)
    except Exception as e:
        log_backend_error("收藏热度榜查询失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


@app.route("/api/analysis/view-hot")
@login_required()
def analysis_view_hot():
    """【数仓】浏览热度排行 TOP N（调用 sp_ViewHotRanking）。"""
    try:
        top = request.args.get('top', 10, type=int)
        result = query_db("EXEC sp_ViewHotRanking @p_top_n=?", [top])
        return jsonify(success=True, data=result)
    except Exception as e:
        log_backend_error("浏览热度榜查询失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


@app.route("/api/analysis/conversion")
@login_required()
def analysis_conversion():
    """【数仓】浏览→收藏转化率（调用 sp_ViewToFavoriteConversion，项目亮点）。"""
    try:
        top = request.args.get('top', 10, type=int)
        result = query_db("EXEC sp_ViewToFavoriteConversion @p_top_n=?", [top])
        return jsonify(success=True, data=result)
    except Exception as e:
        log_backend_error("转化率查询失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


@app.route("/api/analysis/cube")
@login_required()
def analysis_fact_cube():
    """【数仓】收藏 CUBE 多维聚合（调用 sp_FactCubeAnalysis）。"""
    try:
        result = query_db("EXEC sp_FactCubeAnalysis")
        return jsonify(success=True, data=result)
    except Exception as e:
        log_backend_error("收藏 CUBE 查询失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


@app.route("/api/analysis/view-cube")
@login_required()
def analysis_view_cube():
    """【数仓】浏览 CUBE 多维聚合（调用 sp_ViewCubeAnalysis）。"""
    try:
        result = query_db("EXEC sp_ViewCubeAnalysis")
        return jsonify(success=True, data=result)
    except Exception as e:
        log_backend_error("浏览 CUBE 查询失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


@app.route("/api/analysis/summary")
@login_required()
def analysis_summary():
    """【数仓】全量口径概览 + 数仓快照时间（只读）。

    与榜单接口不同，这里不做 TOP N 截断：
    - 上架项目数取自业务库实时状态
    - 浏览/收藏取事实表全量合计
    - etl_time 为最近一次成功 ETL 的执行时间
    """
    try:
        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    (SELECT COUNT(*) FROM 非遗项目 WHERE 项目状态 = '上架') AS projects_online,
                    (SELECT ISNULL(SUM(浏览次数), 0) FROM 浏览事实) AS views_total,
                    (SELECT ISNULL(SUM(收藏次数), 0) FROM 收藏事实) AS favorites_total,
                    (SELECT MAX(操作时间) FROM 操作日志
                      WHERE 操作类型 = 'ETL' AND 操作结果 = '成功') AS etl_time
            """)
            row = cursor.fetchone()
            # 上架项目的地区/分类分布，用于大屏按地区/分类统计项目数（不从榜单推导）
            cursor.execute("""
                SELECT r.地区名称, c.分类名称
                FROM 非遗项目 p
                JOIN 地区 r ON p.地区编号 = r.地区编号
                JOIN 分类 c ON p.分类编号 = c.分类编号
                WHERE p.项目状态 = '上架'
            """)
            projects = [{'地区': r[0], '分类': r[1]} for r in cursor.fetchall()]
        finally:
            db_pool.release_connection(conn)

        etl_time = row[3].strftime('%Y-%m-%d %H:%M') if row[3] else None
        return jsonify(success=True, data={
            'projects_online': int(row[0] or 0),
            'views_total': int(row[1] or 0),
            'favorites_total': int(row[2] or 0),
            'etl_time': etl_time,
            'projects': projects
        })
    except Exception as e:
        log_backend_error("全量口径概览查询失败", e)
        return jsonify(success=False, error=API_DB_ERROR_MSG)


@app.route("/api/analysis/export")
@login_required(role='admin')
def analysis_export_excel():
    """导出多维分析结果为 Excel（4个 Sheet）。"""
    try:
        wb = Workbook()
        # 样式
        header_font = Font(name='微软雅黑', size=11, bold=True, color='FFFFFF')
        header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        header_align = Alignment(horizontal='center', vertical='center')
        cell_font = Font(name='微软雅黑', size=10)
        cell_align = Alignment(horizontal='center', vertical='center')
        thin = Side(border_style='thin', color='BFBFBF')
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        def write_sheet(sheet_name, title, sql, params=None):
            ws = wb.create_sheet(sheet_name)
            rows = query_db(sql, params or [])
            if not rows:
                ws['A1'] = title
                ws['A2'] = '暂无数据'
                return
            # 表头
            headers = list(rows[0].keys())
            col_count = len(headers)
            # 标题行：合并到所有列
            ws['A1'] = title
            ws['A1'].font = Font(name='微软雅黑', size=13, bold=True)
            ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
            if col_count > 1:
                ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=col_count)
            # 空行
            # 表头（第3行）
            for col_idx, h in enumerate(headers, 1):
                cell = ws.cell(row=3, column=col_idx, value=h)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = header_align
                cell.border = border
            # 数据
            for r_idx, row in enumerate(rows, 4):
                for c_idx, h in enumerate(headers, 1):
                    cell = ws.cell(row=r_idx, column=c_idx, value=row[h])
                    cell.font = cell_font
                    cell.alignment = cell_align
                    cell.border = border
            # 列宽自适应（中文字符宽度按2.2算）
            for col_idx, h in enumerate(headers, 1):
                max_len = max([len(str(h))] + [len(str(row[h])) for row in rows[:50]])
                ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len * 2.2 + 4, 40)

        # 删除默认 Sheet
        wb.remove(wb.active)
        # 4个 Sheet
        write_sheet('收藏热度榜', '收藏热度榜 TOP10（按收藏数降序）', 'EXEC sp_HotRanking @p_top_n=?', [10])
        write_sheet('浏览热度榜', '浏览热度榜 TOP10（按浏览数降序）', 'EXEC sp_ViewHotRanking @p_top_n=?', [10])
        write_sheet('转化率分析', '浏览→收藏转化率 TOP15', 'EXEC sp_ViewToFavoriteConversion @p_top_n=?', [15])
        write_sheet('CUBE交叉分析', '浏览 CUBE 多维聚合（年份×地区×分类）', 'EXEC sp_ViewCubeAnalysis')

        # 写入内存流
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        from flask import send_file
        filename = f"非遗多维分析结果_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"
        return send_file(buf, as_attachment=True, download_name=filename,
                         mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


# ============================================================
# 数据概览统计 — 管理员专用
# ============================================================
@app.route("/api/admin/stats", methods=["GET"])
@login_required(role='admin')
def admin_stats():
    """后台首页数据概览：项目数、用户数、收藏数、浏览数。"""
    try:
        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    (SELECT COUNT(*) FROM 非遗项目 WHERE 项目状态 = '上架') AS 项目数,
                    (SELECT COUNT(*) FROM 普通用户) AS 用户数,
                    (SELECT COUNT(*) FROM 收藏) AS 收藏数,
                    (SELECT COUNT(*) FROM 浏览记录) AS 浏览数
            """)
            row = cursor.fetchone()
            data = {
                'projects': row.项目数,
                'users': row.用户数,
                'favorites': row.收藏数,
                'views': row.浏览数
            }
        finally:
            db_pool.release_connection(conn)
        return jsonify(success=True, data=data)
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/dashboard")
def page_dashboard():
    """数据大屏（整页）。登录校验由页面脚本 + 数据接口共同保证：
    无 token 时页面直接跳登录；6 个 /api/analysis/* 接口要求任意已登录角色。"""
    return render_template('dashboard.html')


@app.route("/api/admin/init", methods=["GET"])
@login_required(role='admin')
def admin_init():
    """
    后台初始化接口：一次返回身份信息 + 概览统计。
    减少前端请求数，加快首屏渲染。
    """
    try:
        # 从 JWT 解析当前管理员信息
        user_info = get_current_user() or {}

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            # 概览统计
            cursor.execute("""
                SELECT
                    (SELECT COUNT(*) FROM 非遗项目 WHERE 项目状态 = '上架') AS 项目数,
                    (SELECT COUNT(*) FROM 普通用户) AS 用户数,
                    (SELECT COUNT(*) FROM 收藏) AS 收藏数,
                    (SELECT COUNT(*) FROM 浏览记录) AS 浏览数
            """)
            row = cursor.fetchone()
            stats = {
                'projects': row.项目数,
                'users': row.用户数,
                'favorites': row.收藏数,
                'views': row.浏览数
            }
        finally:
            db_pool.release_connection(conn)

        return jsonify(success=True, user=user_info, stats=stats)
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 项目管理 — 管理员专用
# ============================================================
@app.route("/api/admin/projects", methods=["GET"])
@login_required(role='admin')
def admin_project_list():
    """项目列表（分页 + 关键词搜索 + 分类/地区/状态筛选）。"""
    try:
        page = request.args.get('page', 1, type=int)
        size = request.args.get('size', 10, type=int)
        keyword = request.args.get('keyword', '', type=str)
        category_id = request.args.get('category_id', 0, type=int)
        region_id = request.args.get('region_id', 0, type=int)
        status = request.args.get('status', '', type=str)
        offset = (page - 1) * size

        conditions = []
        params = []
        if keyword:
            conditions.append("p.非遗名称 LIKE ?")
            params.append(f"%{keyword}%")
        if category_id:
            conditions.append("p.分类编号 = ?")
            params.append(category_id)
        if region_id:
            conditions.append("p.地区编号 = ?")
            params.append(region_id)
        if status:
            conditions.append("p.项目状态 = ?")
            params.append(status)

        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            # 总数
            cursor.execute(f"SELECT COUNT(*) AS total FROM 非遗项目 p {where_clause}", params)
            total = cursor.fetchone().total
            # 分页数据
            sql = f"""
                SELECT p.非遗编号, p.非遗名称, p.非遗级别, p.项目状态, p.创建时间,
                       c.分类名称, r.地区名称
                FROM 非遗项目 p
                JOIN 分类 c ON p.分类编号 = c.分类编号
                JOIN 地区 r ON p.地区编号 = r.地区编号
                {where_clause}
                ORDER BY p.非遗编号 DESC
                OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            """
            cursor.execute(sql, params + [offset, size])
            columns = [col[0] for col in cursor.description]
            items = [dict(zip(columns, row)) for row in cursor.fetchall()]

        finally:
            db_pool.release_connection(conn)
        return jsonify(success=True, data={
            'items': items, 'total': total, 'page': page, 'size': size
        })
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/projects/<int:pid>", methods=["GET"])
@login_required(role='admin')
def admin_project_detail(pid):
    """获取单个项目详情（用于编辑回填）。"""
    try:
        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 非遗编号, 非遗名称, 分类编号, 地区编号, 非遗级别, 简介, 图片, 项目状态, 传承人账号ID
                FROM 非遗项目 WHERE 非遗编号 = ?
            """, pid)
            row = cursor.fetchone()
            if not row:
                return jsonify(success=False, error="项目不存在"), 404
            columns = [col[0] for col in cursor.description]
            data = dict(zip(columns, row))
        finally:
            db_pool.release_connection(conn)
        return jsonify(success=True, data=data)
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/projects", methods=["POST"])
@login_required(role='admin')
def admin_project_add():
    """新增非遗项目（调用存储过程 sp_AddHeritage）。"""
    try:
        d = request.get_json(silent=True) or {}
        name = d.get('name', '').strip()
        cat_id = d.get('category_id')
        region_id = d.get('region_id')
        level = d.get('level', '').strip()
        desc = d.get('desc', '')
        img = d.get('img', '')
        inheritor_id = d.get('inheritor_id') or None

        if not name or not cat_id or not region_id or not level:
            return jsonify(success=False, error="必填项不能为空"), 400

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "EXEC sp_AddHeritage @p_name=?, @p_cat_id=?, @p_region_id=?, @p_level=?, @p_desc=?, @p_img=?, @p_inheritor_id=?",
                name, cat_id, region_id, level, desc, img, inheritor_id
            )
            conn.commit()
        finally:
            db_pool.release_connection(conn)
        log_admin_action('新增', '项目管理', f'非遗项目:{name}')
        return jsonify(success=True, message="项目添加成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/projects/<int:pid>", methods=["PUT"])
@login_required(role='admin')
def admin_project_update(pid):
    """编辑非遗项目。"""
    try:
        d = request.get_json(silent=True) or {}
        name = d.get('name', '').strip()
        cat_id = d.get('category_id')
        region_id = d.get('region_id')
        level = d.get('level', '').strip()
        desc = d.get('desc', '')
        img = d.get('img', '')
        inheritor_id = d.get('inheritor_id') or None

        if not name or not cat_id or not region_id or not level:
            return jsonify(success=False, error="必填项不能为空"), 400

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            # 先查旧图片路径，更新后删除旧文件
            cursor.execute("SELECT 图片 FROM 非遗项目 WHERE 非遗编号=?", pid)
            old_row = cursor.fetchone()
            old_img = old_row[0] if old_row else ''
            cursor.execute("""
                UPDATE 非遗项目 SET 非遗名称=?, 分类编号=?, 地区编号=?, 非遗级别=?,
                    简介=?, 图片=?, 传承人账号ID=?
                WHERE 非遗编号=?
            """, name, cat_id, region_id, level, desc, img, inheritor_id, pid)
            conn.commit()
        finally:
            db_pool.release_connection(conn)
        # 如果图片变了，删除旧图片文件
        if old_img and old_img != img:
            delete_image_file(old_img)
        log_admin_action('修改', '项目管理', f'非遗项目:{name}(ID={pid})')
        return jsonify(success=True, message="项目更新成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/projects/<int:pid>/status", methods=["PATCH"])
@login_required(role='admin')
def admin_project_toggle_status(pid):
    """上架/下架项目。"""
    try:
        d = request.get_json(silent=True) or {}
        status = d.get('status', '').strip()
        if status not in ('上架', '下架'):
            return jsonify(success=False, error="状态值无效"), 400

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT 非遗名称 FROM 非遗项目 WHERE 非遗编号=?", pid)
            row = cursor.fetchone()
            pname = row[0] if row else '未知'
            cursor.execute("UPDATE 非遗项目 SET 项目状态=? WHERE 非遗编号=?", status, pid)
            conn.commit()
        finally:
            db_pool.release_connection(conn)
        log_admin_action(status, '项目管理', f'非遗项目:{pname}(ID={pid})')
        return jsonify(success=True, message=f"项目已{status}")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/projects/<int:pid>", methods=["DELETE"])
@login_required(role='admin')
def admin_project_delete(pid):
    """删除非遗项目。"""
    try:
        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            # 先查项目名称用于日志（删除前）
            cursor.execute("SELECT 非遗名称 FROM 非遗项目 WHERE 非遗编号=?", pid)
            row = cursor.fetchone()
            pname = row[0] if row else '未知'
            # 先删收藏和浏览记录（外键约束）
            cursor.execute("DELETE FROM 收藏 WHERE 非遗编号=?", pid)
            cursor.execute("DELETE FROM 浏览记录 WHERE 非遗编号=?", pid)
            cursor.execute("DELETE FROM 非遗项目 WHERE 非遗编号=?", pid)
            conn.commit()
        finally:
            db_pool.release_connection(conn)
        log_admin_action('删除', '项目管理', f'非遗项目:{pname}(ID={pid})')
        return jsonify(success=True, message="项目已删除")
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 用户管理 — 管理员专用
# ============================================================
@app.route("/api/admin/users", methods=["GET"])
@login_required(role='admin')
def admin_user_list():
    """普通用户列表（分页 + 搜索 + 状态筛选）。"""
    try:
        page = request.args.get('page', 1, type=int)
        size = request.args.get('size', 10, type=int)
        keyword = request.args.get('keyword', '', type=str)
        status = request.args.get('status', '', type=str)
        offset = (page - 1) * size

        conditions = []
        params = []
        if keyword:
            conditions.append("账号名 LIKE ?")
            params.append(f"%{keyword}%")
        if status:
            conditions.append("用户状态 = ?")
            params.append(status)
        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(f"SELECT COUNT(*) AS total FROM 普通用户 {where_clause}", params)
            total = cursor.fetchone().total

            sql = f"""
                SELECT 用户ID, 账号名, 用户状态, 注册时间
                FROM 普通用户
                {where_clause}
                ORDER BY 用户ID DESC
                OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            """
            cursor.execute(sql, params + [offset, size])
            columns = [col[0] for col in cursor.description]
            items = [dict(zip(columns, row)) for row in cursor.fetchall()]

        finally:
            db_pool.release_connection(conn)
        return jsonify(success=True, data={
            'items': items, 'total': total, 'page': page, 'size': size
        })
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/users/<int:uid>/status", methods=["PATCH"])
@login_required(role='admin')
def admin_user_toggle_status(uid):
    """禁用/启用用户。"""
    try:
        d = request.get_json(silent=True) or {}
        status = d.get('status', '').strip()
        if status not in ('正常', '禁用'):
            return jsonify(success=False, error="状态值无效"), 400

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            # 先查账号名用于日志
            cursor.execute("SELECT 账号名 FROM 普通用户 WHERE 用户ID=?", uid)
            row = cursor.fetchone()
            username = row[0] if row else '未知'
            cursor.execute("UPDATE 普通用户 SET 用户状态=? WHERE 用户ID=?", status, uid)
            conn.commit()
        finally:
            db_pool.release_connection(conn)
        log_admin_action(status, '用户管理', f'用户ID={uid}({username})')
        return jsonify(success=True, message=f"用户状态已变更为「{status}」")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/users/<int:uid>/password", methods=["PATCH"])
@login_required(role='admin')
def admin_user_reset_password(uid):
    """重置普通用户密码。"""
    try:
        d = request.get_json(silent=True) or {}
        new_password = (d.get('password') or '').strip()

        # 未指定密码时使用默认密码
        if not new_password:
            new_password = 'User@123456'

        # 密码复杂度校验
        valid, err_msg = validate_password_complexity(new_password)
        if not valid:
            return jsonify(success=False, error=err_msg), 400

        exist = query_db(
            "SELECT 账号名 FROM 普通用户 WHERE 用户ID = ?",
            [uid], fetch_all=False
        )
        if not exist:
            return jsonify(success=False, error="用户不存在"), 404

        hashed_pw = hash_password(new_password)
        execute_db("UPDATE 普通用户 SET 密码=? WHERE 用户ID=?", [hashed_pw, uid])
        log_admin_action('重置密码', '用户管理', f'用户ID={uid}({exist["账号名"]})')
        return jsonify(success=True, message=f"密码已重置为：{new_password}")
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 浏览记录管理 — 管理员专用
# ============================================================
@app.route("/api/admin/views", methods=["GET"])
@login_required(role='admin')
def admin_view_logs():
    """浏览记录列表（分页 + 项目筛选 + 时间范围 + 统计）。"""
    try:
        page = request.args.get('page', 1, type=int)
        size = request.args.get('size', 20, type=int)
        project_id = request.args.get('project_id', 0, type=int)
        start_date = request.args.get('start_date', '', type=str)
        end_date = request.args.get('end_date', '', type=str)
        offset = (page - 1) * size

        conditions = []
        params = []

        if project_id:
            conditions.append("v.非遗编号 = ?")
            params.append(project_id)
        if start_date:
            conditions.append("v.浏览时间 >= ?")
            params.append(start_date + ' 00:00:00')
        if end_date:
            conditions.append("v.浏览时间 <= ?")
            params.append(end_date + ' 23:59:59')

        where_sql = " WHERE 1=1"
        if conditions:
            where_sql += " AND " + " AND ".join(conditions)

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()

            # 统计
            cursor.execute(f"""
                SELECT
                    COUNT(*) AS total_views,
                    COUNT(DISTINCT v.IP地址) AS unique_ips,
                    COUNT(DISTINCT v.非遗编号) AS project_count
                FROM 浏览记录 v
                {where_sql}
            """, params)
            stats_row = cursor.fetchone()
            stats = {
                'total_views': stats_row.total_views,
                'unique_ips': stats_row.unique_ips,
                'project_count': stats_row.project_count
            }

            # 总数
            cursor.execute(f"SELECT COUNT(*) AS total FROM 浏览记录 v {where_sql}", params)
            total = cursor.fetchone().total

            # 列表
            cursor.execute(f"""
                SELECT
                    v.浏览ID, v.浏览时间, v.IP地址,
                    u.账号名,
                    p.非遗名称
                FROM 浏览记录 v
                LEFT JOIN 普通用户 u ON v.用户ID = u.用户ID
                LEFT JOIN 非遗项目 p ON v.非遗编号 = p.非遗编号
                {where_sql}
                ORDER BY v.浏览时间 DESC
                OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            """, params + [offset, size])
            columns = [col[0] for col in cursor.description]
            items = [dict(zip(columns, row)) for row in cursor.fetchall()]

        finally:
            db_pool.release_connection(conn)

        return jsonify(success=True, data={
            'items': items, 'total': total, 'page': page, 'size': size, 'stats': stats
        })
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 操作日志查询 — 管理员专用
# ============================================================
@app.route("/api/admin/logs", methods=["GET"])
@login_required(role='admin')
def admin_action_logs():
    """操作日志列表（分页 + 管理员/模块/操作类型/时间范围筛选）。"""
    try:
        page = request.args.get('page', 1, type=int)
        size = request.args.get('size', 20, type=int)
        admin_name = request.args.get('admin_name', '', type=str)
        module = request.args.get('module', '', type=str)
        action_type = request.args.get('action_type', '', type=str)
        start_date = request.args.get('start_date', '', type=str)
        end_date = request.args.get('end_date', '', type=str)
        offset = (page - 1) * size

        conditions = []
        params = []

        if admin_name:
            conditions.append("管理员账号 LIKE ?")
            params.append(f'%{admin_name}%')
        if module:
            conditions.append("操作模块 = ?")
            params.append(module)
        if action_type:
            conditions.append("操作类型 = ?")
            params.append(action_type)
        if start_date:
            conditions.append("操作时间 >= ?")
            params.append(start_date + ' 00:00:00')
        if end_date:
            conditions.append("操作时间 <= ?")
            params.append(end_date + ' 23:59:59')

        where_sql = " WHERE 1=1"
        if conditions:
            where_sql += " AND " + " AND ".join(conditions)

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()

            # 统计
            cursor.execute(f"SELECT COUNT(*) AS total FROM 操作日志 {where_sql}", params)
            total = cursor.fetchone().total

            # 列表
            cursor.execute(f"""
                SELECT 日志ID, 管理员账号, 操作类型, 操作模块, 操作对象, 操作结果, IP地址, 操作时间
                FROM 操作日志
                {where_sql}
                ORDER BY 操作时间 DESC
                OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            """, params + [offset, size])
            columns = [col[0] for col in cursor.description]
            items = [dict(zip(columns, row)) for row in cursor.fetchall()]

        finally:
            db_pool.release_connection(conn)

        return jsonify(success=True, data={
            'items': items, 'total': total, 'page': page, 'size': size
        })
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 图片上传接口
# ============================================================
@app.route("/api/admin/projects/upload", methods=["POST"])
@login_required(role='admin')
def admin_project_upload_image():
    """管理员上传项目图片。"""
    try:
        file = request.files.get('image')
        success, result = save_uploaded_image(file, 'heritage')
        if not success:
            return jsonify(success=False, error=result), 400
        log_admin_action('上传图片', '项目管理', f'项目图片:{result}')
        return jsonify(success=True, data={'url': result})
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/inheritor/draft/upload", methods=["POST"])
@login_required(role='inheritor')
def inheritor_draft_upload_image():
    """传承人上传草稿图片。"""
    try:
        file = request.files.get('image')
        success, result = save_uploaded_image(file, 'heritage')
        if not success:
            return jsonify(success=False, error=result), 400
        return jsonify(success=True, data={'url': result})
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/inheritor/avatar/upload", methods=["POST"])
@login_required(role='inheritor')
def inheritor_avatar_upload():
    """传承人上传头像。"""
    try:
        file = request.files.get('image')
        success, result = save_uploaded_image(file, 'avatars')
        if not success:
            return jsonify(success=False, error=result), 400
        return jsonify(success=True, data={'url': result})
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 传承人管理 — 管理员专用
# ============================================================
@app.route("/api/admin/inheritors", methods=["GET"])
@login_required(role='admin')
def admin_inheritor_list():
    """传承人列表（分页 + 姓名搜索 + 认证状态筛选）。"""
    try:
        page = request.args.get('page', 1, type=int)
        size = request.args.get('size', 10, type=int)
        keyword = request.args.get('keyword', '', type=str)
        status = request.args.get('status', '', type=str)
        offset = (page - 1) * size

        conditions = []
        params = []
        if keyword:
            conditions.append("姓名 LIKE ?")
            params.append(f"%{keyword}%")
        if status:
            conditions.append("认证状态 = ?")
            params.append(status)
        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            # 总数
            cursor.execute(f"SELECT COUNT(*) AS total FROM 传承人 {where_clause}", params)
            total = cursor.fetchone().total

            # 分页数据 + 关联项目数统计
            sql = f"""
                SELECT i.传承人账号ID, i.姓名, i.认证状态, i.认证单位, i.认证级别,
                       i.联系方式, i.头像,
                       (SELECT COUNT(*) FROM 非遗项目 p WHERE p.传承人账号ID = i.传承人账号ID) AS 项目数
                FROM 传承人 i
                {where_clause}
                ORDER BY i.传承人账号ID DESC
                OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            """
            cursor.execute(sql, params + [offset, size])
            columns = [col[0] for col in cursor.description]
            items = [dict(zip(columns, row)) for row in cursor.fetchall()]

        finally:
            db_pool.release_connection(conn)
        return jsonify(success=True, data={
            'items': items, 'total': total, 'page': page, 'size': size
        })
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/inheritors/<int:iid>", methods=["GET"])
@login_required(role='admin')
def admin_inheritor_detail(iid):
    """获取传承人详情（用于编辑回填）。"""
    try:
        sql = """
            SELECT 传承人账号ID, 姓名, 认证状态, 头像, 认证单位,
                   认证级别, 个人简介, 联系方式
            FROM 传承人 WHERE 传承人账号ID = ?
        """
        result = query_db(sql, [iid], fetch_all=False)
        if not result:
            return jsonify(success=False, error="传承人不存在"), 404
        return jsonify(success=True, data=result)
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/inheritors", methods=["POST"])
@login_required(role='admin')
def admin_inheritor_add():
    """新增传承人（管理员手动添加，直接设置认证状态）。"""
    try:
        d = request.get_json(silent=True) or {}
        name = (d.get('name') or '').strip()
        password = d.get('password') or '123456'
        cert_status = (d.get('cert_status') or '已认证').strip()
        cert_unit = (d.get('cert_unit') or '').strip()
        cert_level = (d.get('cert_level') or '').strip()
        intro = (d.get('intro') or '').strip()
        contact = (d.get('contact') or '').strip()
        avatar = (d.get('avatar') or '').strip()

        if not name:
            return jsonify(success=False, error="姓名不能为空"), 400
        if cert_status not in ('未认证', '已认证', '驳回'):
            return jsonify(success=False, error="认证状态无效"), 400

        # 检查姓名是否已存在
        exist = query_db(
            "SELECT 传承人账号ID FROM 传承人 WHERE 姓名 = ?",
            [name], fetch_all=False
        )
        if exist:
            return jsonify(success=False, error="该姓名已存在"), 400

        hashed_pw = hash_password(password)
        sql = """
            INSERT INTO 传承人 (姓名, 密码, 认证状态, 头像, 认证单位, 认证级别, 个人简介, 联系方式)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        execute_db(sql, [name, hashed_pw, cert_status, avatar or 'default.jpg',
                         cert_unit, cert_level, intro, contact])
        log_admin_action('新增', '传承人管理', f'传承人:{name}')
        return jsonify(success=True, message="传承人添加成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/inheritors/<int:iid>", methods=["PUT"])
@login_required(role='admin')
def admin_inheritor_update(iid):
    """编辑传承人信息（不含密码）。"""
    try:
        d = request.get_json(silent=True) or {}
        name = (d.get('name') or '').strip()
        cert_status = (d.get('cert_status') or '').strip()
        cert_unit = (d.get('cert_unit') or '').strip()
        cert_level = (d.get('cert_level') or '').strip()
        intro = (d.get('intro') or '').strip()
        contact = (d.get('contact') or '').strip()
        avatar = (d.get('avatar') or '').strip()

        if not name:
            return jsonify(success=False, error="姓名不能为空"), 400
        if cert_status and cert_status not in ('未认证', '已认证', '驳回'):
            return jsonify(success=False, error="认证状态无效"), 400

        # 检查重名（排除自己）
        exist = query_db(
            "SELECT 传承人账号ID FROM 传承人 WHERE 姓名 = ? AND 传承人账号ID <> ?",
            [name, iid], fetch_all=False
        )
        if exist:
            return jsonify(success=False, error="该姓名已存在"), 400

        sql = """
            UPDATE 传承人
            SET 姓名=?, 认证状态=?, 头像=?, 认证单位=?, 认证级别=?, 个人简介=?, 联系方式=?
            WHERE 传承人账号ID=?
        """
        execute_db(sql, [name, cert_status, avatar or 'default.jpg',
                         cert_unit, cert_level, intro, contact, iid])
        log_admin_action('修改', '传承人管理', f'传承人:{name}(ID={iid})')
        return jsonify(success=True, message="传承人信息更新成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/inheritors/<int:iid>/certify", methods=["PATCH"])
@login_required(role='admin')
def admin_inheritor_certify(iid):
    """传承人认证审核（通过/驳回）。"""
    try:
        d = request.get_json(silent=True) or {}
        status = (d.get('status') or '').strip()
        if status not in ('已认证', '驳回'):
            return jsonify(success=False, error="状态值无效，只能是已认证或驳回"), 400

        # 检查是否存在并获取姓名
        exist = query_db(
            "SELECT 传承人账号ID, 姓名 FROM 传承人 WHERE 传承人账号ID = ?",
            [iid], fetch_all=False
        )
        if not exist:
            return jsonify(success=False, error="传承人不存在"), 404

        execute_db("UPDATE 传承人 SET 认证状态=? WHERE 传承人账号ID=?", [status, iid])
        action = "认证通过" if status == '已认证' else "认证驳回"
        log_admin_action(action, '传承人管理', f'传承人ID={iid}({exist["姓名"]})')
        return jsonify(success=True, message=f"传承人{action}")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/inheritors/<int:iid>/password", methods=["PATCH"])
@login_required(role='admin')
def admin_inheritor_reset_password(iid):
    """重置传承人密码。"""
    try:
        d = request.get_json(silent=True) or {}
        new_password = d.get('password') or '123456'

        exist = query_db(
            "SELECT 传承人账号ID FROM 传承人 WHERE 传承人账号ID = ?",
            [iid], fetch_all=False
        )
        if not exist:
            return jsonify(success=False, error="传承人不存在"), 404

        hashed_pw = hash_password(new_password)
        execute_db("UPDATE 传承人 SET 密码=? WHERE 传承人账号ID=?", [hashed_pw, iid])
        return jsonify(success=True, message="密码重置成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 管理员账号管理 — 管理员专用
# ============================================================
@app.route("/api/admin/admins", methods=["GET"])
@super_admin_required
def admin_admin_list():
    """管理员账号列表（分页 + 账号名搜索 + 权限筛选）。"""
    try:
        page = request.args.get('page', 1, type=int)
        size = request.args.get('size', 10, type=int)
        keyword = request.args.get('keyword', '', type=str)
        permission = request.args.get('permission', '', type=str)
        offset = (page - 1) * size

        conditions = []
        params = []
        if keyword:
            conditions.append("账号名 LIKE ?")
            params.append(f"%{keyword}%")
        if permission:
            conditions.append("权限信息 = ?")
            params.append(permission)
        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(f"SELECT COUNT(*) AS total FROM 管理员 {where_clause}", params)
            total = cursor.fetchone().total

            sql = f"""
                SELECT 管理员账号ID, 账号名, 权限信息
                FROM 管理员
                {where_clause}
                ORDER BY 管理员账号ID DESC
                OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            """
            cursor.execute(sql, params + [offset, size])
            columns = [col[0] for col in cursor.description]
            items = [dict(zip(columns, row)) for row in cursor.fetchall()]

        finally:
            db_pool.release_connection(conn)
        return jsonify(success=True, data={
            'items': items, 'total': total, 'page': page, 'size': size
        })
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/admins/<int:aid>", methods=["GET"])
@super_admin_required
def admin_admin_detail(aid):
    """管理员账号详情。"""
    try:
        sql = """
            SELECT 管理员账号ID, 账号名, 权限信息
            FROM 管理员
            WHERE 管理员账号ID = ?
        """
        admin = query_db(sql, [aid], fetch_all=False)
        if not admin:
            return jsonify(success=False, error="管理员不存在"), 404
        return jsonify(success=True, data=admin)
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/admins", methods=["POST"])
@super_admin_required
def admin_admin_add():
    """新增管理员账号。"""
    try:
        d = request.get_json(silent=True) or {}
        username = (d.get('username') or '').strip()
        password = d.get('password') or ''
        permission = (d.get('permission') or '').strip()

        if not username or not password:
            return jsonify(success=False, error="账号名和密码不能为空"), 400
        if len(username) < 2 or len(username) > 50:
            return jsonify(success=False, error="账号名长度需在 2-50 之间"), 400
        if len(password) < 6:
            return jsonify(success=False, error="密码长度不能少于 6 位"), 400
        if permission not in ('超级管理员', '普通管理员'):
            return jsonify(success=False, error="权限信息无效"), 400

        # 检查账号名是否已存在
        existing = query_db("SELECT 管理员账号ID FROM 管理员 WHERE 账号名 = ?",
                            [username], fetch_all=False)
        if existing:
            return jsonify(success=False, error="该账号名已存在"), 400

        hashed_pwd = hash_password(password)
        execute_db("INSERT INTO 管理员 (账号名, 密码, 权限信息) VALUES (?, ?, ?)",
                   [username, hashed_pwd, permission])
        log_admin_action('新增', '管理员账号', f'管理员:{username}({permission})')
        return jsonify(success=True, message="管理员账号创建成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/admins/<int:aid>", methods=["PUT"])
@super_admin_required
def admin_admin_update(aid):
    """编辑管理员账号（账号名 + 权限信息）。"""
    try:
        d = request.get_json(silent=True) or {}
        username = (d.get('username') or '').strip()
        permission = (d.get('permission') or '').strip()

        if not username:
            return jsonify(success=False, error="账号名不能为空"), 400
        if permission not in ('超级管理员', '普通管理员'):
            return jsonify(success=False, error="权限信息无效"), 400

        # 检查账号名是否被其他管理员占用
        existing = query_db(
            "SELECT 管理员账号ID FROM 管理员 WHERE 账号名 = ? AND 管理员账号ID <> ?",
            [username, aid], fetch_all=False)
        if existing:
            return jsonify(success=False, error="该账号名已被占用"), 400

        execute_db("UPDATE 管理员 SET 账号名=?, 权限信息=? WHERE 管理员账号ID=?",
                   [username, permission, aid])
        log_admin_action('修改', '管理员账号', f'管理员ID={aid},账号:{username},权限:{permission}')
        return jsonify(success=True, message="管理员账号更新成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/admins/<int:aid>/password", methods=["PATCH"])
@super_admin_required
def admin_admin_reset_password(aid):
    """重置管理员密码。"""
    try:
        d = request.get_json(silent=True) or {}
        new_password = d.get('password') or ''
        if len(new_password) < 6:
            return jsonify(success=False, error="密码长度不能少于 6 位"), 400

        hashed_pw = hash_password(new_password)
        # 查账号名用于日志
        admin_info = query_db("SELECT 账号名 FROM 管理员 WHERE 管理员账号ID=?", [aid], fetch_all=False)
        aname = admin_info['账号名'] if admin_info else '未知'
        execute_db("UPDATE 管理员 SET 密码=? WHERE 管理员账号ID=?", [hashed_pw, aid])
        log_admin_action('重置密码', '管理员账号', f'管理员ID={aid}({aname})')
        return jsonify(success=True, message="密码重置成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/admins/<int:aid>", methods=["DELETE"])
@super_admin_required
def admin_admin_delete(aid):
    """删除管理员账号。
    安全限制：不能删除自己；不能删除最后一个超级管理员。
    """
    try:
        current_user = get_current_user()
        current_id = current_user.get('user_id') if current_user else None
        if aid == current_id:
            return jsonify(success=False, error="不能删除当前登录的账号"), 400

        # 检查是否是最后一个超级管理员
        target = query_db(
            "SELECT 权限信息, 账号名 FROM 管理员 WHERE 管理员账号ID = ?",
            [aid], fetch_all=False)
        if not target:
            return jsonify(success=False, error="管理员不存在"), 404

        if target['权限信息'] == '超级管理员':
            count_result = query_db(
                "SELECT COUNT(*) AS cnt FROM 管理员 WHERE 权限信息 = '超级管理员'",
                fetch_all=False)
            if count_result and count_result['cnt'] <= 1:
                return jsonify(success=False, error="至少保留一个超级管理员账号"), 400

        execute_db("DELETE FROM 管理员 WHERE 管理员账号ID=?", [aid])
        log_admin_action('删除', '管理员账号', f'管理员ID={aid}({target["账号名"]})')
        return jsonify(success=True, message="管理员账号已删除")
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 分类管理 — 管理员专用
# ============================================================
@app.route("/api/admin/categories", methods=["GET"])
@login_required(role='admin')
def admin_category_list():
    """全部分类列表（字典数据量小，不分页）。"""
    try:
        sql = """
            SELECT c.分类编号, c.分类名称,
                   (SELECT COUNT(*) FROM 非遗项目 p WHERE p.分类编号 = c.分类编号) AS 项目数
            FROM 分类 c
            ORDER BY c.分类编号
        """
        result = query_db(sql)
        return jsonify(success=True, data=result)
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/categories", methods=["POST"])
@login_required(role='admin')
def admin_category_add():
    """新增分类。"""
    try:
        d = request.get_json(silent=True) or {}
        name = (d.get('name') or '').strip()
        if not name:
            return jsonify(success=False, error="分类名称不能为空"), 400
        if len(name) > 60:
            return jsonify(success=False, error="分类名称不能超过60个字符"), 400

        # 检查是否已存在（UNIQUE约束）
        exist = query_db(
            "SELECT 分类编号 FROM 分类 WHERE 分类名称 = ?",
            [name], fetch_all=False
        )
        if exist:
            return jsonify(success=False, error="该分类名称已存在"), 400

        execute_db("INSERT INTO 分类 (分类名称) VALUES (?)", [name])
        log_admin_action('新增', '分类管理', f'分类:{name}')
        return jsonify(success=True, message="分类添加成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/categories/<int:cid>", methods=["PUT"])
@login_required(role='admin')
def admin_category_update(cid):
    """编辑分类。"""
    try:
        d = request.get_json(silent=True) or {}
        name = (d.get('name') or '').strip()
        if not name:
            return jsonify(success=False, error="分类名称不能为空"), 400
        if len(name) > 60:
            return jsonify(success=False, error="分类名称不能超过60个字符"), 400

        # 检查是否存在
        exist = query_db(
            "SELECT 分类编号 FROM 分类 WHERE 分类编号 = ?",
            [cid], fetch_all=False
        )
        if not exist:
            return jsonify(success=False, error="分类不存在"), 404

        # 检查重名（排除自身）
        dup = query_db(
            "SELECT 分类编号 FROM 分类 WHERE 分类名称 = ? AND 分类编号 <> ?",
            [name, cid], fetch_all=False
        )
        if dup:
            return jsonify(success=False, error="该分类名称已存在"), 400

        execute_db("UPDATE 分类 SET 分类名称 = ? WHERE 分类编号 = ?", [name, cid])
        log_admin_action('修改', '分类管理', f'分类:{name}(ID={cid})')
        return jsonify(success=True, message="分类更新成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/categories/<int:cid>", methods=["DELETE"])
@login_required(role='admin')
def admin_category_delete(cid):
    """删除分类。有关联项目时触发器会拦截。"""
    try:
        # 先检查是否存在
        exist = query_db(
            "SELECT 分类编号, 分类名称 FROM 分类 WHERE 分类编号 = ?",
            [cid], fetch_all=False
        )
        if not exist:
            return jsonify(success=False, error="分类不存在"), 404

        execute_db("DELETE FROM 分类 WHERE 分类编号 = ?", [cid])
        log_admin_action('删除', '分类管理', f'分类:{exist["分类名称"]}(ID={cid})')
        return jsonify(success=True, message=f"分类「{exist['分类名称']}」已删除")
    except pyodbc.Error as e:
        # 触发器 trg_InsteadOfDeleteCategory 以 THROW 50000 拦截（抛 ProgrammingError）
        if '50000' in str(e) or '有关联' in str(e):
            return jsonify(success=False, error="删除失败：该分类下还有关联的非遗项目，请先处理项目后再删除"), 400
        return jsonify(success=False, error=str(e)), 500
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 地区管理 — 管理员专用
# ============================================================
@app.route("/api/admin/regions", methods=["GET"])
@login_required(role='admin')
def admin_region_list():
    """全部地区列表（字典数据量小，不分页）。"""
    try:
        sql = """
            SELECT r.地区编号, r.地区名称,
                   (SELECT COUNT(*) FROM 非遗项目 p WHERE p.地区编号 = r.地区编号) AS 项目数
            FROM 地区 r
            ORDER BY r.地区编号
        """
        result = query_db(sql)
        return jsonify(success=True, data=result)
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/regions", methods=["POST"])
@login_required(role='admin')
def admin_region_add():
    """新增地区。"""
    try:
        d = request.get_json(silent=True) or {}
        name = (d.get('name') or '').strip()
        if not name:
            return jsonify(success=False, error="地区名称不能为空"), 400
        if len(name) > 60:
            return jsonify(success=False, error="地区名称不能超过60个字符"), 400

        # 检查是否已存在（UNIQUE约束）
        exist = query_db(
            "SELECT 地区编号 FROM 地区 WHERE 地区名称 = ?",
            [name], fetch_all=False
        )
        if exist:
            return jsonify(success=False, error="该地区名称已存在"), 400

        execute_db("INSERT INTO 地区 (地区名称) VALUES (?)", [name])
        log_admin_action('新增', '地区管理', f'地区:{name}')
        return jsonify(success=True, message="地区添加成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/regions/<int:rid>", methods=["PUT"])
@login_required(role='admin')
def admin_region_update(rid):
    """编辑地区。"""
    try:
        d = request.get_json(silent=True) or {}
        name = (d.get('name') or '').strip()
        if not name:
            return jsonify(success=False, error="地区名称不能为空"), 400
        if len(name) > 60:
            return jsonify(success=False, error="地区名称不能超过60个字符"), 400

        # 检查是否存在
        exist = query_db(
            "SELECT 地区编号 FROM 地区 WHERE 地区编号 = ?",
            [rid], fetch_all=False
        )
        if not exist:
            return jsonify(success=False, error="地区不存在"), 404

        # 检查重名（排除自身）
        dup = query_db(
            "SELECT 地区编号 FROM 地区 WHERE 地区名称 = ? AND 地区编号 <> ?",
            [name, rid], fetch_all=False
        )
        if dup:
            return jsonify(success=False, error="该地区名称已存在"), 400

        execute_db("UPDATE 地区 SET 地区名称 = ? WHERE 地区编号 = ?", [name, rid])
        log_admin_action('修改', '地区管理', f'地区:{name}(ID={rid})')
        return jsonify(success=True, message="地区更新成功")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/regions/<int:rid>", methods=["DELETE"])
@login_required(role='admin')
def admin_region_delete(rid):
    """删除地区。有关联项目时会被外键约束拦截。"""
    try:
        # 先检查是否存在
        exist = query_db(
            "SELECT 地区编号, 地区名称 FROM 地区 WHERE 地区编号 = ?",
            [rid], fetch_all=False
        )
        if not exist:
            return jsonify(success=False, error="地区不存在"), 404

        execute_db("DELETE FROM 地区 WHERE 地区编号 = ?", [rid])
        log_admin_action('删除', '地区管理', f'地区:{exist["地区名称"]}(ID={rid})')
        return jsonify(success=True, message=f"地区「{exist['地区名称']}」已删除")
    except pyodbc.IntegrityError as e:
        # 外键约束拦截
        return jsonify(success=False, error="删除失败：该地区下还有关联的非遗项目，请先处理项目后再删除"), 400
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 草稿审核 — 管理员专用
# ============================================================
@app.route("/api/admin/drafts", methods=["GET"])
@login_required(role='admin')
def admin_draft_list():
    """草稿列表（分页 + 状态筛选）。"""
    try:
        page = request.args.get('page', 1, type=int)
        size = request.args.get('size', 10, type=int)
        status = request.args.get('status', '', type=str)
        offset = (page - 1) * size

        conditions = []
        params = []
        if status:
            conditions.append("d.审核状态 = ?")
            params.append(status)
        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(f"""
                SELECT COUNT(*) AS total FROM 非遗申报草稿 d
                {where_clause}
            """, params)
            total = cursor.fetchone().total

            sql = f"""
                SELECT d.草稿ID, d.非遗名称, d.提交时间, d.审核状态,
                       c.分类名称, r.地区名称, i.姓名 AS 提交人
                FROM 非遗申报草稿 d
                JOIN 分类 c ON d.分类编号 = c.分类编号
                JOIN 地区 r ON d.地区编号 = r.地区编号
                JOIN 传承人 i ON d.传承人账号ID = i.传承人账号ID
                {where_clause}
                ORDER BY d.草稿ID DESC
                OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            """
            cursor.execute(sql, params + [offset, size])
            columns = [col[0] for col in cursor.description]
            items = [dict(zip(columns, row)) for row in cursor.fetchall()]

        finally:
            db_pool.release_connection(conn)
        return jsonify(success=True, data={
            'items': items, 'total': total, 'page': page, 'size': size
        })
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/drafts/<int:did>", methods=["GET"])
@login_required(role='admin')
def admin_draft_detail(did):
    """草稿详情（用于审核弹窗）。"""
    try:
        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT d.草稿ID, d.非遗名称, d.分类编号, d.地区编号, d.描述, d.图片,
                       d.提交时间, d.审核状态, d.传承人账号ID,
                       c.分类名称, r.地区名称, i.姓名 AS 提交人
                FROM 非遗申报草稿 d
                JOIN 分类 c ON d.分类编号 = c.分类编号
                JOIN 地区 r ON d.地区编号 = r.地区编号
                JOIN 传承人 i ON d.传承人账号ID = i.传承人账号ID
                WHERE d.草稿ID = ?
            """, did)
            row = cursor.fetchone()
            if not row:
                return jsonify(success=False, error="草稿不存在"), 404
            columns = [col[0] for col in cursor.description]
            data = dict(zip(columns, row))
        finally:
            db_pool.release_connection(conn)
        return jsonify(success=True, data=data)
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/drafts/<int:did>/approve", methods=["POST"])
@login_required(role='admin')
def admin_draft_approve(did):
    """审核通过草稿（调用存储过程 sp_ApproveDraft，含事务）。"""
    try:
        d = request.get_json(silent=True) or {}
        level = d.get('level', '').strip()
        if not level:
            return jsonify(success=False, error="请指定非遗级别"), 400

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            # 先查项目名称用于日志
            cursor.execute("SELECT 非遗名称 FROM 非遗申报草稿 WHERE 草稿ID=?", did)
            row = cursor.fetchone()
            dname = row[0] if row else '未知'
            cursor.execute("EXEC sp_ApproveDraft @p_draft_id=?, @p_heritage_level=?", did, level)
            # 消费所有结果集
            while cursor.nextset():
                pass
            conn.commit()
        finally:
            db_pool.release_connection(conn)
        log_admin_action('审核通过', '草稿审核', f'草稿ID={did}({dname}),级别={level}')
        return jsonify(success=True, message="审核通过，项目已发布")
    except Exception as e:
        return jsonify(success=False, error=str(e))


@app.route("/api/admin/drafts/<int:did>/reject", methods=["POST"])
@login_required(role='admin')
def admin_draft_reject(did):
    """驳回草稿。"""
    try:
        d = request.get_json(silent=True) or {}
        reason = d.get('reason', '').strip()

        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            # 检查是否已审核
            cursor.execute("SELECT 审核状态, 非遗名称 FROM 非遗申报草稿 WHERE 草稿ID=?", did)
            row = cursor.fetchone()
            if not row:
                return jsonify(success=False, error="草稿不存在"), 404
            if row.审核状态 in ('通过', '驳回'):
                return jsonify(success=False, error="草稿已审核，不可重复操作"), 400

            cursor.execute("UPDATE 非遗申报草稿 SET 审核状态='驳回' WHERE 草稿ID=?", did)
            conn.commit()
        finally:
            db_pool.release_connection(conn)
        log_admin_action('审核驳回', '草稿审核', f'草稿ID={did}({row.非遗名称})')
        return jsonify(success=True, message="已驳回")
    except Exception as e:
        return jsonify(success=False, error=str(e))


# ============================================================
# 系统管理（ETL、备份）— 管理员专用
# ============================================================
@app.route("/api/admin/etl", methods=["POST"])
@login_required(role='admin')
def admin_run_etl():
    """手动触发 ETL：将业务库数据抽取加载到数仓维度表和事实表。"""
    try:
        conn = db_pool.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("EXEC sp_ETL_LoadWarehouse")
            # 处理所有结果集直到完成
            while cursor.nextset():
                pass
            conn.commit()
        finally:
            db_pool.release_connection(conn)
        log_admin_action('ETL', '系统管理', '执行ETL刷新数仓')
        return jsonify(success=True, message="ETL 执行成功，数仓数据已刷新")
    except Exception as e:
        log_backend_error("执行 ETL 失败", e)
        return jsonify(success=False, error="ETL 执行失败，请检查数据库连接后重试")


@app.route("/api/admin/backup", methods=["POST"])
@login_required(role='admin')
def admin_run_backup():
    """手动触发数据库完整备份。"""
    try:
        # 生成带日期时间的备份文件名，避免覆盖
        import datetime
        timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_path = os.path.join(BACKUP_DIR, f'HeritageDB_{timestamp}.bak')
        # 备份操作必须在自动提交模式下执行（不能在事务内）
        conn = pyodbc.connect(conn_str, autocommit=True)
        try:
            cursor = conn.cursor()
            cursor.execute("EXEC sp_BackupDatabase @p_backup_path=?", [backup_path])
            while cursor.nextset():
                pass
        finally:
            conn.close()
        log_admin_action('备份', '系统管理', f'备份文件:{backup_path}')
        return jsonify(success=True, message=f"数据库备份成功，文件：{backup_path}")
    except Exception as e:
        log_backend_error("数据库备份失败", e)
        return jsonify(success=False, error=f"备份失败，请确认 SQL Server 服务正常、{BACKUP_DIR} 目录可写")


@app.route("/api/admin/backup-list", methods=["GET"])
@login_required(role='admin')
def admin_backup_list():
    r"""获取备份目录（默认 D:\Backup，可用 HERITAGE_BACKUP_DIR 覆盖）下的备份文件列表。"""
    import os
    try:
        backup_dir = BACKUP_DIR
        files = []
        if os.path.exists(backup_dir):
            for f in os.listdir(backup_dir):
                if f.endswith('.bak'):
                    full_path = os.path.join(backup_dir, f)
                    size = os.path.getsize(full_path)
                    mtime = os.path.getmtime(full_path)
                    import datetime
                    files.append({
                        'name': f,
                        'path': full_path,
                        'size_mb': round(size / 1024 / 1024, 2),
                        'time': datetime.datetime.fromtimestamp(mtime).strftime('%Y-%m-%d %H:%M:%S')
                    })
        files.sort(key=lambda x: x['time'], reverse=True)
        return jsonify(success=True, data=files, backup_dir=backup_dir)
    except Exception as e:
        log_backend_error("读取备份列表失败", e)
        return jsonify(success=False, error="读取备份列表失败，请稍后重试")


@app.route("/api/admin/restore", methods=["POST"])
@login_required(role='admin')
def admin_restore():
    """
    从备份文件恢复数据库。
    设计原则：无论成功失败，确保数据库最终处于 ONLINE + MULTI_USER 状态。
    """
    try:
        data = request.get_json(silent=True) or {}
        backup_path = data.get('backup_path', '').strip()

        if not backup_path:
            return jsonify(success=False, error="请指定备份文件路径"), 400

        import os
        if not os.path.exists(backup_path):
            return jsonify(success=False, error="备份文件不存在"), 400

        # 连接到 master 数据库执行恢复操作
        master_conn_str = conn_str.replace('DATABASE=HeritageDB;', 'DATABASE=master;')
        conn = pyodbc.connect(master_conn_str, autocommit=True)
        restore_success = False
        error_msg = None

        try:
            cursor = conn.cursor()

            # ===== 步骤1：设置单用户模式（踢掉其他连接，保证恢复独占） =====
            cursor.execute("""
                IF DB_ID('HeritageDB') IS NOT NULL
                BEGIN
                    ALTER DATABASE HeritageDB
                    SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
                END
            """)

            # ===== 步骤2：执行恢复 =====
            # WITH REPLACE = 覆盖现有数据库
            # WITH RECOVERY = 恢复完成后直接可用
            cursor.execute("""
                RESTORE DATABASE HeritageDB
                FROM DISK = ?
                WITH REPLACE, RECOVERY;
            """, [backup_path])
            # 消耗所有结果集
            while cursor.nextset():
                pass

            restore_success = True

        except Exception as e:
            error_msg = str(e)
            log_backend_error("执行数据库恢复失败", e)
        finally:
            # ===== 关键：无论成功失败，都要确保数据库是正常状态 =====
            try:
                cursor = conn.cursor()
                # 检查当前状态
                cursor.execute("""
                    SELECT state_desc, user_access_desc
                    FROM sys.databases
                    WHERE name = 'HeritageDB'
                """)
                row = cursor.fetchone()

                if row:
                    state = row.state_desc
                    access = row.user_access_desc

                    # 如果还在 RESTORING 状态（异常中断导致），尝试完成恢复
                    if state == 'RESTORING':
                        try:
                            cursor.execute("RESTORE DATABASE HeritageDB WITH RECOVERY;")
                            while cursor.nextset():
                                pass
                        except:
                            pass

                    # 确保是多用户模式（不管之前是不是，都设一次）
                    cursor.execute("""
                        ALTER DATABASE HeritageDB
                        SET MULTI_USER WITH ROLLBACK IMMEDIATE;
                    """)
            except Exception as cleanup_err:
                if not error_msg:
                    error_msg = f"恢复后清理失败：{str(cleanup_err)}"

            conn.close()

        if restore_success:
            log_admin_action('恢复', '系统管理', f'恢复文件:{backup_path}')
            return jsonify(success=True, message=f"数据库恢复成功，已从 {backup_path} 恢复。请重新登录。")
        else:
            log_admin_action('恢复', '系统管理', f'恢复文件:{backup_path}', result='失败')
            return jsonify(success=False, error="恢复失败，请确认备份文件完整后重试"), 500

    except Exception as e:
        log_backend_error("数据库恢复失败", e)
        return jsonify(success=False, error="恢复失败，请检查数据库连接与备份文件后重试"), 500


# ============================================================
# 传承人接口
# ============================================================
@app.route("/api/inheritor/register", methods=["POST"])
def inheritor_register():
    """传承人注册（注册后认证状态为未认证，可登录，待管理员审核认证）。"""
    try:
        data = request.get_json(silent=True) or {}
        name = (data.get('name') or '').strip()
        password = data.get('password') or ''
        confirm_password = data.get('confirm_password') or ''
        contact = (data.get('contact') or '').strip()
        intro = (data.get('intro') or '').strip()

        if not name or not password:
            return jsonify(success=False, error="姓名和密码不能为空"), 400
        if len(name) < 2:
            return jsonify(success=False, error="姓名至少2个字符"), 400
        if len(password) < 6:
            return jsonify(success=False, error="密码至少6个字符"), 400
        if password != confirm_password:
            return jsonify(success=False, error="两次密码输入不一致"), 400

        # 检查姓名是否已存在
        exist = query_db(
            "SELECT 传承人账号ID FROM 传承人 WHERE 姓名 = ?",
            [name], fetch_all=False
        )
        if exist:
            return jsonify(success=False, error="该传承人姓名已被注册"), 400

        hashed_pwd = hash_password(password)
        sql = """
            INSERT INTO 传承人 (姓名, 密码, 认证状态, 联系方式, 个人简介)
            VALUES (?, ?, '未认证', ?, ?)
        """
        execute_db(sql, [name, hashed_pwd, contact, intro])

        return jsonify(success=True, message="注册成功！您的账号待认证，当前可登录查看工作台")
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


@app.route("/api/inheritor/login", methods=["POST"])
def inheritor_login():
    """传承人登录，返回 token。"""
    try:
        data = request.get_json(silent=True) or {}
        username = (data.get('username') or '').strip()
        password = data.get('password') or ''

        if not username or not password:
            return jsonify(success=False, error=LOGIN_EMPTY_MSG), 400

        # 登录限流检查（键带角色前缀，避免与普通用户/管理员同名账号互相锁死）
        fail_key = login_key('inheritor', username)
        locked, remain = check_login_lock(fail_key)
        if locked:
            return jsonify(success=False, error=LOGIN_LOCKED_MSG.format(remain=remain)), 429

        hashed_pwd = hash_password(password)
        sql = """
            SELECT 传承人账号ID, 姓名, 认证状态, 认证级别, 认证单位
            FROM 传承人
            WHERE 姓名 = ? AND 密码 = ?
        """
        inheritor = query_db(sql, [username, hashed_pwd], fetch_all=False)

        if not inheritor:
            fail_count, is_locked = record_login_fail(fail_key)
            if is_locked:
                return jsonify(success=False, error=LOGIN_TOO_MANY_MSG.format(seconds=LOGIN_LOCK_SECONDS)), 429
            return jsonify(success=False, error=LOGIN_FAIL_MSG.format(
                remain=LOGIN_MAX_FAILS - fail_count)), 401

        # 认证被驳回属于权限问题：凭据正确，不记为密码失败，也不累加锁计数
        if inheritor['认证状态'] == '驳回':
            return jsonify(success=False, error="传承人认证已被驳回，请联系管理员"), 403

        # 登录成功，清除失败计数
        reset_login_attempts(fail_key)

        user_info = {
            "user_id": inheritor['传承人账号ID'],
            "username": inheritor['姓名'],
            "role": "inheritor",
            "cert_level": inheritor['认证级别'],
            "cert_org": inheritor['认证单位']
        }
        token = generate_token(user_info)

        return jsonify(
            success=True,
            token=token,
            user=user_info,
            message="登录成功"
        )
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


@app.route("/api/inheritor/profile")
@login_required(role='inheritor')
def inheritor_profile():
    """获取传承人个人资料。"""
    try:
        user = get_current_user()
        sql = """
            SELECT 传承人账号ID, 姓名, 认证状态, 头像, 认证单位,
                   认证级别, 个人简介, 联系方式
            FROM 传承人
            WHERE 传承人账号ID = ?
        """
        profile = query_db(sql, [user['user_id']], fetch_all=False)
        return jsonify(success=True, data=profile)
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


@app.route("/api/inheritor/profile", methods=["PUT"])
@login_required(role='inheritor')
def inheritor_profile_update():
    """传承人更新个人资料（含头像）。"""
    try:
        user = get_current_user()
        d = request.get_json(silent=True) or {}
        name = (d.get('name') or '').strip()
        cert_unit = (d.get('cert_unit') or '').strip()
        cert_level = (d.get('cert_level') or '').strip()
        intro = (d.get('intro') or '').strip()
        contact = (d.get('contact') or '').strip()
        avatar = (d.get('avatar') or '').strip()

        if not name:
            return jsonify(success=False, error="姓名不能为空"), 400

        # 查旧头像
        old = query_db("SELECT 头像 FROM 传承人 WHERE 传承人账号ID=?", [user['user_id']], fetch_all=False)
        old_avatar = old['头像'] if old else ''

        sql = """
            UPDATE 传承人 SET 姓名=?, 认证单位=?, 认证级别=?, 个人简介=?, 联系方式=?, 头像=?
            WHERE 传承人账号ID=?
        """
        execute_db(sql, [name, cert_unit, cert_level, intro, contact, avatar or 'default.jpg', user['user_id']])

        # 头像变了则删旧文件
        new_avatar = avatar or 'default.jpg'
        if old_avatar and old_avatar != new_avatar:
            delete_image_file(old_avatar)

        return jsonify(success=True, message="资料更新成功")
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


@app.route("/api/inheritor/stats")
@login_required(role='inheritor')
def inheritor_stats():
    """传承人工作台统计数据。"""
    try:
        user = get_current_user()
        inh_id = user['user_id']

        # 我负责的上架项目数
        project_count = query_db(
            "SELECT COUNT(*) AS cnt FROM 非遗项目 WHERE 传承人账号ID = ? AND 项目状态='上架'",
            [inh_id], fetch_all=False
        )['cnt']

        # 我的草稿数（各状态）
        draft_pending = query_db(
            "SELECT COUNT(*) AS cnt FROM 非遗申报草稿 WHERE 传承人账号ID = ? AND 审核状态='待审核'",
            [inh_id], fetch_all=False
        )['cnt']
        draft_approved = query_db(
            "SELECT COUNT(*) AS cnt FROM 非遗申报草稿 WHERE 传承人账号ID = ? AND 审核状态='通过'",
            [inh_id], fetch_all=False
        )['cnt']
        draft_rejected = query_db(
            "SELECT COUNT(*) AS cnt FROM 非遗申报草稿 WHERE 传承人账号ID = ? AND 审核状态='驳回'",
            [inh_id], fetch_all=False
        )['cnt']

        # 我的项目总收藏量
        fav_count = query_db("""
            SELECT COUNT(*) AS cnt FROM 收藏 f
            JOIN 非遗项目 p ON f.非遗编号 = p.非遗编号
            WHERE p.传承人账号ID = ?
        """, [inh_id], fetch_all=False)['cnt']

        return jsonify(success=True, data={
            "project_count": project_count,
            "draft_pending": draft_pending,
            "draft_approved": draft_approved,
            "draft_rejected": draft_rejected,
            "favorite_count": fav_count
        })
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


@app.route("/api/inheritor/projects")
@login_required(role='inheritor')
def inheritor_projects():
    """我负责的非遗项目列表。"""
    try:
        user = get_current_user()
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 10, type=int)
        offset = (page - 1) * page_size

        count_sql = "SELECT COUNT(*) AS cnt FROM 非遗项目 WHERE 传承人账号ID = ?"
        total = query_db(count_sql, [user['user_id']], fetch_all=False)['cnt']

        sql = """
            SELECT p.非遗编号, p.非遗名称, p.非遗级别, p.项目状态,
                   p.简介, p.图片, p.创建时间,
                   c.分类名称, r.地区名称,
                   (SELECT COUNT(*) FROM 收藏 f WHERE f.非遗编号 = p.非遗编号) AS 收藏数,
                   (SELECT COUNT(*) FROM 浏览记录 v WHERE v.非遗编号 = p.非遗编号) AS 浏览量
            FROM 非遗项目 p
            LEFT JOIN 分类 c ON p.分类编号 = c.分类编号
            LEFT JOIN 地区 r ON p.地区编号 = r.地区编号
            WHERE p.传承人账号ID = ?
            ORDER BY p.创建时间 DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """
        projects = query_db(sql, [user['user_id'], offset, page_size])

        return jsonify(success=True, data={
            "list": projects,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        })
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


@app.route("/api/inheritor/drafts")
@login_required(role='inheritor')
def inheritor_drafts():
    """我的申报草稿列表。"""
    try:
        user = get_current_user()
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 10, type=int)
        status = request.args.get('status', '')
        offset = (page - 1) * page_size

        where_clause = "WHERE d.传承人账号ID = ?"
        params = [user['user_id']]

        if status and status != 'all':
            where_clause += " AND d.审核状态 = ?"
            params.append(status)

        count_sql = f"SELECT COUNT(*) AS cnt FROM 非遗申报草稿 d {where_clause}"
        total = query_db(count_sql, params, fetch_all=False)['cnt']

        sql = f"""
            SELECT d.草稿ID, d.非遗名称, d.描述, d.图片,
                   d.审核状态, d.驳回原因, d.提交时间,
                   c.分类名称, r.地区名称
            FROM 非遗申报草稿 d
            LEFT JOIN 分类 c ON d.分类编号 = c.分类编号
            LEFT JOIN 地区 r ON d.地区编号 = r.地区编号
            {where_clause}
            ORDER BY d.提交时间 DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """
        params.extend([offset, page_size])
        drafts = query_db(sql, params)

        return jsonify(success=True, data={
            "list": drafts,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        })
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


@app.route("/api/inheritor/drafts/<int:draft_id>")
@login_required(role='inheritor')
def inheritor_draft_detail(draft_id):
    """草稿详情。"""
    try:
        user = get_current_user()
        sql = """
            SELECT d.草稿ID, d.非遗名称, d.描述, d.分类编号, d.地区编号,
                   d.图片, d.审核状态, d.驳回原因, d.提交时间,
                   c.分类名称, r.地区名称
            FROM 非遗申报草稿 d
            LEFT JOIN 分类 c ON d.分类编号 = c.分类编号
            LEFT JOIN 地区 r ON d.地区编号 = r.地区编号
            WHERE d.草稿ID = ? AND d.传承人账号ID = ?
        """
        draft = query_db(sql, [draft_id, user['user_id']], fetch_all=False)
        if not draft:
            return jsonify(success=False, error="草稿不存在"), 404
        return jsonify(success=True, data=draft)
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


@app.route("/api/inheritor/drafts", methods=["POST"])
@login_required(role='inheritor')
def inheritor_submit_draft():
    """提交新的申报草稿。"""
    try:
        user = get_current_user()
        data = request.get_json(silent=True) or {}

        name = (data.get('name') or '').strip()
        desc = (data.get('desc') or '').strip()
        category_id = data.get('category_id')
        region_id = data.get('region_id')
        image = (data.get('image') or '').strip() or 'default.jpg'

        if not name or not category_id or not region_id:
            return jsonify(success=False, error="项目名称、分类、地区不能为空"), 400

        sql = """
            INSERT INTO 非遗申报草稿 (传承人账号ID, 非遗名称, 描述, 分类编号, 地区编号, 图片, 审核状态, 提交时间)
            VALUES (?, ?, ?, ?, ?, ?, '待审核', GETDATE())
        """
        execute_db(sql, [user['user_id'], name, desc, category_id, region_id, image])

        return jsonify(success=True, message="草稿提交成功，等待管理员审核")
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


@app.route("/api/inheritor/drafts/<int:draft_id>", methods=["PUT"])
@login_required(role='inheritor')
def inheritor_update_draft(draft_id):
    """编辑草稿（仅待审核/驳回状态可编辑）。"""
    try:
        user = get_current_user()
        data = request.get_json(silent=True) or {}

        # 先查草稿状态和旧图片
        check_sql = "SELECT 审核状态, 图片 FROM 非遗申报草稿 WHERE 草稿ID = ? AND 传承人账号ID = ?"
        draft = query_db(check_sql, [draft_id, user['user_id']], fetch_all=False)
        if not draft:
            return jsonify(success=False, error="草稿不存在"), 404
        if draft['审核状态'] not in ('待审核', '驳回'):
            return jsonify(success=False, error="仅待审核和驳回状态的草稿可以修改"), 400

        name = (data.get('name') or '').strip()
        desc = (data.get('desc') or '').strip()
        category_id = data.get('category_id')
        region_id = data.get('region_id')
        image = (data.get('image') or '').strip()

        if not name or not category_id or not region_id:
            return jsonify(success=False, error="项目名称、分类、地区不能为空"), 400

        # 驳回的重新提交后改为待审核
        new_status = '待审核'
        new_image = image or 'default.jpg'

        sql = """
            UPDATE 非遗申报草稿
            SET 非遗名称 = ?, 描述 = ?, 分类编号 = ?, 地区编号 = ?,
                图片 = ?, 审核状态 = ?, 提交时间 = GETDATE()
            WHERE 草稿ID = ? AND 传承人账号ID = ?
        """
        execute_db(sql, [name, desc, category_id, region_id, new_image, new_status, draft_id, user['user_id']])

        # 如果图片变了，删除旧图片
        old_img = draft.get('图片') or ''
        if old_img and old_img != new_image:
            delete_image_file(old_img)

        return jsonify(success=True, message="草稿更新成功，已重新提交审核")
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500


# ============================================================
# 全局异常兜底：API 返回 JSON，页面返回友好错误页
# ============================================================
def is_api_request():
    return request.path.startswith('/api/')


def friendly_error_response():
    if is_api_request():
        return jsonify(success=False, error="服务器开小差了，请稍后重试"), 500
    return render_template(
        'error.html',
        code=500,
        title='服务器开小差了',
        message='页面暂时无法显示，请稍后重试，或返回首页继续浏览。'
    ), 500


@app.errorhandler(404)
def handle_not_found(e):
    if is_api_request():
        return jsonify(success=False, error="接口不存在"), 404
    return render_template(
        'error.html',
        code=404,
        title='页面走丢了',
        message='你访问的页面不存在，可能已经被移动或删除。'
    ), 404


@app.errorhandler(500)
def handle_server_error(e):
    original = getattr(e, 'original_exception', None)
    if original is not None:
        app.logger.error("服务器内部错误: %s", original, exc_info=original)
    else:
        app.logger.error("服务器内部错误: %s", e)
    return friendly_error_response()


@app.errorhandler(Exception)
def handle_uncaught_exception(e):
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        # 404/405 等继续交给 Flask 自己的处理
        return e
    app.logger.exception("未捕获异常: %s %s", request.method, request.path)
    return friendly_error_response()


# ============================================================
# 启动
# ============================================================
if __name__ == '__main__':
    print("=" * 60)
    print("  非遗保护平台 Flask 后端")
    print("  访问地址: http://localhost:5000")
    print("  数据库:   HeritageDB (SQL Server)")
    print("=" * 60)
    # 启动前预热数据库连接（避免第一个请求慢）
    warmup_connections(3)
    # threaded=True：多线程处理请求，避免请求排队导致页面卡住
    # 之前单线程模式下，ECharts大文件传输会阻塞API请求
    app.run(debug=False, port=5000, threaded=True)
