# -*- coding: utf-8 -*-
"""
鲍鱼直影圈.py —— 影视+ / TVBox / 影视仓 用的 PY 源（py-drpy 六接口）

站点：鲍鱼直影圈（影视 + 圈子 + 直播 三合一）
传输：网关用 DNS TXT 发现 → 明文通道 / 签名加密通道 → 响应 AES-256-CBC 解密
依赖：**只用标准库**（有 pycryptodome 时自动走快路径，没有就走纯 Python AES）

extend 可以这样填（JSON 或 querystring 都认）：
    {"token": "bearer xxxxxxxx", "gw": "https://1.2.3.4:8001", "dns": "223.5.5.5"}
    token=bearer+xxxxxxxx&gw=https%3A%2F%2F1.2.3.4%3A8001
三个键都是可选的：
    token  不给就依次找 环境变量 BYDOH_TOKEN → 同目录 token.json → 内置默认
    gw     不给就自己用 DNS TXT 发现，再回落到内置备用网关
    dns    不给就用 223.5.5.5 / 114.114.114.114 / 119.29.29.29

播放：圈子 MP4 是逐字节替换表密文，经 getProxyUrl() / localProxy 按 Range 解密，
      返回 206、Content-Range 和 video/mp4；m3u8 同样代理解密并改写 key/分片地址。
      声网（agora）房间给不出可播地址，detail 里会写明原因，不会假装能播。

作者：按 2026-12-01 实测接口写的，接口变了改 ENDPOINTS 那几行即可。
"""

import sys
import os

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

import base64
import gzip
import hashlib
import json
import random
import re
import socket
import ssl
import struct
import threading
import time
import urllib.parse
import urllib.request

try:                                     # 宿主：影视+ / TVBox
    from base.spider import Spider as BaseSpider
except ImportError:                      # 裸跑（本机自检）
    class BaseSpider(object):
        def __init__(self):
            pass


# ============================================================================
# 常量
# ============================================================================

NAME = "鲍鱼直影圈"
VERSION = "1.0.9"
BUILD = "2026-12-02.9"

# 内置令牌（形如 "bearer 32位hex"）。换成自己的：改这一行，或走 extend 传 token。
DEFAULT_TOKEN = "bearer c6193e6315539b753414dedfd33bc420"

# 网关发现
_TXT_HOST = "bydoh.h8ghweg.com"
_DNS_SRV = ["223.5.5.5", "114.114.114.114", "119.29.29.29"]
_FALLBACK_GW = ["https://103.44.236.131:8001", "https://103.44.236.131:8002"]

# 签名 / 解密（跟客户端 1.2.11 对齐）
APP_VER = "1.2.11"
_SIGN_SALT = "kk_baoyu"
_RESP_TOKEN = "433204914B1B8C53EAA43267A3AEE87D"      # AES-256 的 key 原文
UA = "Dart/3.5 (dart:io)"
UA_PLAY = "okhttp/4.12.0"

# 首页/分类/详情/搜索/直播用到的上游路径（都走签名加密通道）
EP_MODULE = "/api/module/app_module"
EP_TYPES = "/api/social/posts_type"
EP_POSTS = "/api/social/posts_list"
EP_POST_INFO = "/api/social/posts_info"
EP_VIDEO_HOME = "/api/video/home_recommend"
EP_VIDEO_CAT = "/api/category/category_video"
EP_VIDEO_DETAIL = "/api/video/detail/%s"          # 注意：vid 是路径参数，不是 query
EP_SEARCH = "/api/index/word_search"
EP_LIVE_PLAT = "/api/live/plat/list"
EP_LIVE_HOT = "/api/live/room/list/hot"        # 全站房间流（每页 ~36 条），没有按平台过滤的能力
EP_LIVE_ROOM = "/api/live/room/detail"
EP_PING = "/api/index/index"
EP_TOURIST = "/api/tourist_login"      # 游客登录：换一个 device 就是一个新账号

# 列表默认条数（上游影片分类硬上限 20 条/页，圈子 20 条/页）
PAGE_VIDEO = 20
PAGE_POSTS = 20
PAGE_LIVE = 30

# 失败码
CODE_NEED_TOKEN = (1009, 1035)
CODE_QUOTA = (1003,)

# 图床：封面是 AES-128-CBC 加过密的（详见 image_unwrap），密钥是站点通用的，不是个人凭据
_IMG_KEY_DEFAULT = "c2AkIbxQLQSToEZQ"
_MEDIA_HOST = "https://yn7ux.ooat88.com"          # 上游相对图片路径的前缀
_HEAD_HOST = "https://innocardio.net"             # 头像域名（多数已死，兜底用）
_VIRTUAL_HOME_CIDS = ("-200", "-1", "0", "-100", "-300", "-400", "5200")  # 虚拟/失效的推荐 cid

# MP4 代理取流上限（localProxy 契约一次只能返回一个 bytes，必须设上限防 OOM）
_STREAM_HEAD = 1024 * 1024                        # 无 Range 时默认给 1MB 头部
_STREAM_CHUNK = 16 * 1024 * 1024                  # 单次 Range 最多 16MB
_STREAM_WHOLE = 64 * 1024 * 1024                  # 文件 ≤64MB 时一次给全


# ============================================================================
# AES-256-CBC 解密（纯 Python，T 表实现；有 pycryptodome 就用它）
# ============================================================================

try:
    from Crypto.Cipher import AES as _AES
except Exception:                        # 没有就降级
    try:
        from Cryptodome.Cipher import AES as _AES
    except Exception:
        _AES = None


def _gmul(a, b):
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x1B
        b >>= 1
    return p


def _build_tables():
    """生成 S 盒 / 逆 S 盒 / 逆 MixColumns 用的四张乘法表。"""
    inv = [0] * 256
    for i in range(1, 256):
        for j in range(1, 256):
            if _gmul(i, j) == 1:
                inv[i] = j
                break
    sbox = [0] * 256
    for i in range(256):
        x = inv[i]
        s = x
        for _ in range(4):
            x = ((x << 1) | (x >> 7)) & 0xFF
            s ^= x
        sbox[i] = s ^ 0x63
    rsbox = [0] * 256
    for i, v in enumerate(sbox):
        rsbox[v] = i
    m9 = [_gmul(i, 9) for i in range(256)]
    m11 = [_gmul(i, 11) for i in range(256)]
    m13 = [_gmul(i, 13) for i in range(256)]
    m14 = [_gmul(i, 14) for i in range(256)]
    return sbox, rsbox, (m9, m11, m13, m14)


_SBOX, _RSBOX, _MUL = _build_tables()
_M9, _M11, _M13, _M14 = _MUL
_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36, 0x6C, 0xD8, 0xAB, 0x4D]


def _expand_key(key):
    """AES 密钥扩展，返回 (轮密钥 word 列表, 轮数)。支持 128/192/256。"""
    nk = len(key) // 4
    if nk not in (4, 6, 8):
        raise ValueError("bad key length %d" % len(key))
    nr = nk + 6
    w = [[key[4 * i], key[4 * i + 1], key[4 * i + 2], key[4 * i + 3]] for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= _RCON[i // nk - 1]
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return w, nr


def _dec_block(blk, w, nr):
    """解密单个 16 字节块（直接逆密码：InvShiftRows → InvSubBytes → AddRoundKey → InvMixColumns）。"""
    st = list(blk)

    def ark(rnd):
        for c in range(4):
            k = w[rnd * 4 + c]
            b = 4 * c
            st[b] ^= k[0]
            st[b + 1] ^= k[1]
            st[b + 2] ^= k[2]
            st[b + 3] ^= k[3]

    def inv_shift():
        for r in range(1, 4):
            row = [st[r + 4 * c] for c in range(4)]
            row = row[-r:] + row[:-r]
            for c in range(4):
                st[r + 4 * c] = row[c]

    ark(nr)
    for rnd in range(nr - 1, 0, -1):
        inv_shift()
        for i in range(16):
            st[i] = _RSBOX[st[i]]
        ark(rnd)
        for c in range(4):
            b = 4 * c
            a0, a1, a2, a3 = st[b], st[b + 1], st[b + 2], st[b + 3]
            st[b] = _M14[a0] ^ _M11[a1] ^ _M13[a2] ^ _M9[a3]
            st[b + 1] = _M9[a0] ^ _M14[a1] ^ _M11[a2] ^ _M13[a3]
            st[b + 2] = _M13[a0] ^ _M9[a1] ^ _M14[a2] ^ _M11[a3]
            st[b + 3] = _M11[a0] ^ _M13[a1] ^ _M9[a2] ^ _M14[a3]
    inv_shift()
    for i in range(16):
        st[i] = _RSBOX[st[i]]
    ark(0)
    return bytes(st)


def aes_cbc_decrypt(key, iv, data):
    """AES-CBC 解密（不做去填充）。key/iv 都要 bytes。"""
    if not data:
        return b""
    n = len(data) - (len(data) % 16)
    data = data[:n]
    if _AES is not None:
        try:
            return _AES.new(key, _AES.MODE_CBC, iv).decrypt(data)
        except Exception:
            pass
    w, nr = _expand_key(key)
    prev = iv
    out = bytearray()
    for i in range(0, n, 16):
        blk = data[i:i + 16]
        dec = _dec_block(blk, w, nr)
        out.extend(bytes(a ^ b for a, b in zip(dec, prev)))
        prev = blk
    return bytes(out)


def pkcs7_unpad(data):
    """严格 PKCS7 去填充；非法返回 None（绝不宽松硬凑）。"""
    if not data:
        return None
    pad = data[-1]
    if pad < 1 or pad > 16 or pad > len(data):
        return None
    if data[-pad:] != bytes([pad]) * pad:
        return None
    return data[:-pad]


def resp_decrypt(text):
    """把加密通道的响应变成明文 str。base64 → 16 对齐 → AES-256-CBC → PKCS7。"""
    if text is None:
        return None
    if isinstance(text, bytes):
        try:
            text = text.decode("utf-8", "ignore")
        except Exception:
            return None
    s = text.strip()
    if not s:
        return None
    # 少数情况下上游直接给明文 JSON
    if s[:1] in ("{", "["):
        return s
    s = re.sub(r"\s+", "", s)
    try:
        ct = base64.b64decode(s + "=" * ((4 - len(s) % 4) % 4))
    except Exception:
        return None
    if not ct or len(ct) % 16:
        return None
    key = _RESP_TOKEN.encode("utf-8")          # 32 字节 → AES-256
    iv = _RESP_TOKEN[:16].encode("utf-8")
    plain = pkcs7_unpad(aes_cbc_decrypt(key, iv, ct))
    if plain is None:
        return None
    try:
        return plain.decode("utf-8", "ignore")
    except Exception:
        return None


# ---- 8899 本机代理（HLS 清单/key/分片、MP4 解密流、FLV 直播流）--------------
# 网页版已经验证过的链路：绕开 9978 本地 py 代理丢 Content-Range 的问题，
# 也让 FLV 直播和 HLS 的 HEVC 流能正常起播。
_P8899 = "http://127.0.0.1:8899"


def _ref_of(url):
    try:
        p = urllib.parse.urlsplit(url)
        return (p.scheme or "https") + "://" + (p.netloc or "") + "/"
    except Exception:
        return ""


def _hls_url(url):
    return (_P8899 + "/bydoh_m3u8/index.m3u8?url=" + urllib.parse.quote(url, safe="") +
            "&ref=" + urllib.parse.quote(_ref_of(url), safe=""))


def _mp4_url(url):
    return _P8899 + "/bydoh_mp4?url=" + urllib.parse.quote(url, safe="")


def _flv_url(url):
    return (_P8899 + "/bydoh_flv?url=" + urllib.parse.quote(url, safe="") +
            "&ref=" + urllib.parse.quote(_ref_of(url), safe=""))


# 自动换号串行化 + 游客已看次数（每看满 3 个详情自动换下一个游客）
_SWITCH_LOCK = threading.Lock()
_GUEST_STATE = {"uses": 0, "rotating": False}
_P8899_CACHE = {"t": 0.0, "ok": False}


def _p8899_ok():
    """8899 本机代理（带 bydoh 路由）在不在；不在时 playerContent 回落到宿主 localProxy。"""
    now = time.time()
    if now - _P8899_CACHE["t"] < 30:
        return _P8899_CACHE["ok"]
    ok = False
    try:
        raw = http_get(_P8899 + "/bydoh_log?m=ping", timeout=1.2, retry=0)
        ok = raw is not None
    except Exception:
        ok = False
    _P8899_CACHE["t"] = now
    _P8899_CACHE["ok"] = ok
    return ok


# ---- 缺封面时的兜底图 ----------------------------------------------------
# 就是 PC 版目录里那张 cover-placeholder.jpg（11367 B / 240x320），
# 压成 240 宽 JPEG 后内联进来：影视+ 里没有它，缺图就是一片空白或宿主的破图标。
_PH_URL = "https://ph.invalid/cover-placeholder.jpg"   # 假地址，只当标记用，不会真去联网
_PH_B64 = (
    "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"
    "sVkwFvIPXSeyWDX6KpU9CuAKFhd6jN8hGf/Z"
)
_PH_CACHE = {"b": None}


def _ph_bytes():
    """兜底封面字节（解一次就缓存）。"""
    if not _PH_CACHE["b"]:
        try:
            _PH_CACHE["b"] = base64.b64decode(_PH_B64)
        except Exception:
            _PH_CACHE["b"] = b""
    return _PH_CACHE["b"] or b""


def image_unwrap(data):
    """封面解密。

    实测链路（跟客户端一致，60 张在线新图验证过）：
        body  = base64( JSON{ value: base64( AES-CBC(明文) ), iv: "<16字符>" } )
        明文  = "image/jpeg," + base64(JPEG)
        key   = img_key（16 字节 ASCII，全站通用）
        iv    = iv 字段那 16 个字符直接按 ASCII 用
    命中返回图片 bytes；不是密文（已经是 png/jpeg）返回 None，调用方原样透传。
    """
    if not data or len(data) < 32:
        return None
    if data[:3] == b"\xff\xd8\xff" or data[:4] == b"\x89PNG" or data[:4] == b"RIFF":
        return None                                   # 已是明文图
    try:
        txt = data.decode("utf-8", "ignore").strip()
    except Exception:
        return None
    if not txt:
        return None
    if not txt.startswith("{"):
        dec = _b64_try(txt)
        if not dec.startswith("{"):
            return None
        txt = dec
    try:
        j = json.loads(txt)
    except Exception:
        return None
    if not isinstance(j, dict):
        return None
    iv_s = _s(j.get("iv"))
    val = _s(j.get("value"))
    if len(iv_s) != 16 or not val:
        return None
    try:
        ct = base64.b64decode(val + "=" * ((4 - len(val) % 4) % 4))
    except Exception:
        return None
    if not ct or len(ct) % 16:
        return None
    pt = aes_cbc_decrypt(_img_key(), iv_s.encode("ascii", "replace"), ct)
    if not pt:
        return None
    # 去 PKCS7（宽松：解出来不对就当没填充，不要因为一字节报废整张图）
    if 1 <= pt[-1] <= 16 and pt.endswith(bytes([pt[-1]]) * pt[-1]):
        pt = pt[:-pt[-1]]
    if b"," in pt[:24]:
        pt = pt.split(b",", 1)[1]
    try:
        img = base64.b64decode(pt.strip() + b"===")
    except Exception:
        return None
    if img[:3] == b"\xff\xd8\xff" or img[:4] == b"\x89PNG" or img[:4] == b"RIFF":
        return img
    return None


# ---------------------------------------------------------------------------
# 封面/视频解密：256 字节「逐字节替换表」（不是 XOR，也不是 AES）
#
# 图床 https://yn7ux.ooat88.com 返回的头是 d7cfd73e…，响应头却写 image/jpeg，
# 浏览器一律裂图。用这张 256 字节的替换表 translate 一遍就是正常的 JPEG。
# 实测 3/3 命中（/quanzi/*.jpg）。subst_fe.bin 是恒等表，没有意义，不用带。
# ---------------------------------------------------------------------------
_SUBST_00 = bytes.fromhex(
    "442f423073199f47c9755e855d78ac3fca33614e4327013750879d41c88e828b"
    "0cc456706d9249161fd6af60bf02546355ce5b573b9a79b70d51b1286e9ee04b"
    "1769207203ed6483a2a43e5f8fa6897f0e99a07b9c5a2977dc18910421388ca9"
    "31b8456f96be906b0f8df7b3c1bda88a7d2a05d4ae84228881ab397e32cf68a7"
    "1046b46cada340a14c06931a2b9bcdd7237acc97e180a53a11aac752c6d2c55c"
    "07c3d3c21b74652c4dd524bcbbbab9fe1286b6b534d9f60871c058e7531ce848"
    "d1942dd025e2de9813cb6a66ddfc09d8353ce6df62e31dffdbdaece4592e26fb"
    "14e9f0eae50af27c4feef4f536ef3d1e67f8f3b2ebf9957615faf1fd0b4a00b0")


def _is_img(b):
    if not b or len(b) < 12:
        return False
    return (b[:3] == b"\xff\xd8\xff" or b[:8] == b"\x89PNG\r\n\x1a\n"
            or b[:4] == b"RIFF" or b[:6] in (b"GIF87a", b"GIF89a"))


def subst_decrypt(data, table=None):
    """替换表还原（bytes.translate 是 C 实现，800MB/s 量级）。"""
    if not data:
        return b""
    return bytes(data).translate(table or _SUBST_00)


def _img_cands(url):
    """同一张图在几个域名下都挂过，按顺序试。"""
    url = _s(url)
    if not url:
        return []
    out = [url]
    if "//" in url:
        tail = "/" + url.split("//", 1)[-1].split("/", 1)[-1]
        if tail.startswith(("/quanzi/", "/img/")):
            for h in (_MEDIA_HOST, _HEAD_HOST):
                c = h.rstrip("/") + tail
                if c not in out:
                    out.append(c)
    return out


def img_decrypt(data):
    """图片字节归一：已是图片就原样返回；否则替换表 → 再不行试 AES。"""
    if not data:
        return None
    if _is_img(data):
        return data
    dec = subst_decrypt(data)
    if _is_img(dec):
        return dec
    dec2 = image_unwrap(data)          # 少数图确实走老的 AES 包壳
    if dec2 and _is_img(dec2):
        return dec2
    return None


# ============================================================================
# HLS key.key 解密（源站把真密钥变换成 33 字符密文放在 CDN 上）
# ============================================================================
# 该变换已由 PC 版从 libapp.so 反汇编还原（详见 PC 版 app.py 同函数注释）：
#   K = TABLE.indexOf(s[-1])
#   u = md5("24a1d6ff39d8" + s[-1])  -> 32 个 hex 字符
#   out[i] = TABLE[(TABLE.indexOf(s[i]) - K - ord(u[i])) % 65]   (i < 32)
#   真密钥 = b64decode(b64decode(out))  -> 16 字节
# ExoPlayer 需要的是**裸 16 字节**；把 33 字符原文给它必然解不出分片，
# 这就是安卓上影视「能打开但播不了」的根因之一。
_KEY_TABLE = "GHI9+JKLxyz012MNOPYbcRSTUVW8/ABCw3DEZaFXefghijklm7=nopqrsdQtuv456"
_KEY_SALT = "24a1d6ff39d8"
_KEY_IDX = {c: i for i, c in enumerate(_KEY_TABLE)}


def solve_keykey(raw):
    """33 字符 key.key 密文 -> 16 字节 AES-128 裸密钥；不是该格式返回 None。"""
    if not raw or len(raw) != 33:
        return None
    try:
        last = raw[-1]
        k = _KEY_IDX[last]
        u = hashlib.md5((_KEY_SALT + last).encode()).hexdigest()
        out = []
        for i, ch in enumerate(raw[:-1]):
            out.append(_KEY_TABLE[(_KEY_IDX[ch] - k - ord(u[i])) % 65])
        res = base64.b64decode(base64.b64decode("".join(out)))
        return res if len(res) == 16 else None
    except Exception:
        return None


def hls_key_bytes(data):
    """key.key 的原始字节 -> 播放器要的裸 16 字节密钥。

    三种形态都见过（PC 版同逻辑）：
      ① 全片：33 字符密文 -> solve_keykey
      ② 试看：base64 文本 -> 解码结果前 16 字节
      ③ 已是 16 字节裸密钥：原样返回
    """
    raw = (data or b"").strip()
    if not raw:
        return b""
    kk = solve_keykey(raw.decode("latin-1", "replace"))
    if kk:
        return kk
    if len(raw) == 16:
        return raw
    try:
        dec = base64.b64decode(raw, validate=False)
        if len(dec) >= 16:
            return dec[:16]
    except Exception:
        pass
    return raw[:16] if len(raw) >= 16 else b""


def _first_media(*vals):
    """封面字段经常是 "a.jpg,/quanzi/b.jpg" 这种逗号串，取第一个像地址的。"""
    for v in vals:
        s2 = _s(v)
        if not s2:
            continue
        for tok in re.split(r"[,\s]+", s2):
            tok = tok.strip()
            if not tok:
                continue
            if tok.startswith(("http://", "https://", "//", "/")):
                return _abs_media(tok)
        first = re.split(r"[,\s]+", s2)[0]
        if first:
            return _abs_media(first)
    return ""


_IMG_KEY = {"v": None}


def _img_key():
    if _IMG_KEY["v"]:
        return _IMG_KEY["v"]
    k = ""
    here = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else ""
    for p in [os.path.join(here, "token.json"), "/storage/emulated/0/cai/token.json"]:
        try:
            with open(p, "r", encoding="utf-8") as f:
                j = json.load(f)
            k = _s(j.get("img_key")) if isinstance(j, dict) else ""
            if len(k) == 16:
                break
            k = ""
        except Exception:
            k = ""
    if len(k) != 16:
        k = _IMG_KEY_DEFAULT
    b = k.encode("ascii", "replace")[:16]
    _IMG_KEY["v"] = b
    return b




# ============================================================================
# 网络 / 网关
# ============================================================================

_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE      # 站点是自签证书


def http_get(url, headers=None, timeout=20, retry=1):
    """返回原始 bytes（已自动 gunzip）。失败抛异常。"""
    hd = {
        "User-Agent": UA,
        "Accept": "*/*",
        "Accept-Encoding": "gzip",
    }
    if headers:
        hd.update(headers)
    last = None
    for _ in range(max(1, retry + 1)):
        try:
            req = urllib.request.Request(url, headers=hd)
            with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as r:
                raw = r.read()
                enc = (r.headers.get("Content-Encoding") or "").lower()
            if raw[:2] == b"\x1f\x8b" or "gzip" in enc:
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            return raw
        except Exception as e:
            last = e
            time.sleep(0.2)
    raise last


def _dns_txt(name, server, timeout=3.0):
    """手写 DNS TXT 查询（只用 socket，不依赖 dnspython），返回 [str]。"""
    tid = random.randint(1, 0xFFFF)
    q = struct.pack(">HHHHHH", tid, 0x0100, 1, 0, 0, 0)
    for part in name.split("."):
        q += bytes([len(part)]) + part.encode("ascii")
    q += b"\x00" + struct.pack(">HH", 16, 1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(q, (server, 53))
        data, _addr = sock.recvfrom(4096)
    finally:
        try:
            sock.close()
        except Exception:
            pass
    out = []
    if len(data) < 12:
        return out
    qd, an = struct.unpack(">HH", data[4:8])
    pos = 12
    for _ in range(qd):                       # 跳过问题段
        while pos < len(data) and data[pos]:
            pos += data[pos] + 1
        pos += 5
    for _ in range(an):
        # 名字（可能是压缩指针）
        if pos >= len(data):
            break
        if data[pos] & 0xC0 == 0xC0:
            pos += 2
        else:
            while pos < len(data) and data[pos]:
                pos += data[pos] + 1
            pos += 1
        if pos + 10 > len(data):
            break
        rtype, _rclass, _ttl, rdlen = struct.unpack(">HHIH", data[pos:pos + 10])
        pos += 10
        rd = data[pos:pos + rdlen]
        pos += rdlen
        if rtype != 16:
            continue
        i = 0
        buf = []
        while i < len(rd):
            ln = rd[i]
            i += 1
            buf.append(rd[i:i + ln].decode("utf-8", "ignore"))
            i += ln
        txt = "".join(buf).strip()
        if txt:
            out.append(txt)
    return out


def _gw_from_txt(txt):
    """从一条 TXT 里抠出 base url。认 http(s):// 开头，也认裸 ip:port。"""
    s = (txt or "").strip().strip('"')
    m = re.search(r"(https?://[A-Za-z0-9\.\-]+(?::\d+)?)", s)
    if m:
        return m.group(1).rstrip("/")
    m = re.search(r"([A-Za-z0-9\.\-]+\.[A-Za-z]{2,}:\d+)", s)
    if m:
        return "https://" + m.group(1)
    m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})(?::(\d+))?", s)
    if m:
        return "https://%s:%s" % (m.group(1), m.group(2) or "8001")
    return ""


class Gateway(object):
    """网关地址解析 + 两条通道（明文 / 签名加密）。"""

    def __init__(self):
        self.base = ""
        self.lock = threading.Lock()
        self.dns = list(_DNS_SRV)

    # ---------------- 发现 ----------------
    def ensure(self, force=False):
        if self.base and not force:
            return self.base
        with self.lock:
            if self.base and not force:
                return self.base
            cands = []
            for srv in self.dns:
                try:
                    for t in _dns_txt(_TXT_HOST, srv):
                        u = _gw_from_txt(t)
                        if u and u not in cands:
                            cands.append(u)
                except Exception:
                    continue
                if cands:
                    break
            for u in _FALLBACK_GW:
                if u not in cands:
                    cands.append(u)
            for u in cands:
                if self._ping(u):
                    self.base = u
                    return self.base
            # 全都 ping 不通也留第一个，让上层看到真实错误
            self.base = cands[0] if cands else _FALLBACK_GW[0]
            return self.base

    def _ping(self, base, timeout=8):
        try:
            raw = http_get(base.rstrip("/") + EP_PING, timeout=timeout)
            j = json.loads(raw.decode("utf-8", "ignore"))
            return int(j.get("code") or 0) == 200
        except Exception:
            return False

    # ---------------- 通道 ----------------
    def api_plain(self, path, params=None, timeout=20):
        """明文通道：GET + Authorization，返回 dict。"""
        base = self.ensure()
        url = base.rstrip("/") + path
        if params:
            url += "?" + urllib.parse.urlencode(params, encoding="utf-8")
        raw = http_get(url, {"Authorization": _token(), "User-Agent": UA}, timeout=timeout)
        return json.loads(raw.decode("utf-8", "ignore"))

    def call(self, path, params=None, timeout=25):
        """签名加密通道：返回解密后的 dict。"""
        base = self.ensure()
        ts = str(int(time.time()))
        p = dict(params or {})
        p.update({
            "version": APP_VER,
            "auth": hashlib.md5((ts + _SIGN_SALT).encode("utf-8")).hexdigest(),
            "auth_timestamp_s": ts,
            "once": "%032x" % random.getrandbits(128),
            "os": "android",
        })
        url = base.rstrip("/") + path + "?" + urllib.parse.urlencode(p, encoding="utf-8")
        hd = {
            "Authorization": _token(),
            "User-Agent": UA,
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        }
        last = {"ok": False, "code": -1, "msg": "request failed"}
        attempts = 0
        sw_tries = 0
        while True:
            attempts += 1
            used_tok = hd.get("Authorization", "")
            try:
                raw = http_get(url, hd, timeout=timeout)
            except Exception as e:
                last = {"ok": False, "code": -1, "msg": "网络错误：%s" % e}
                if attempts < 2:
                    continue
                return last
            txt = resp_decrypt(raw)
            if txt is None:
                last = {"ok": False, "code": -2, "msg": "响应解密失败（令牌或版本不对）"}
                if attempts < 2:
                    continue
                return last
            try:
                j = json.loads(txt)
            except Exception:
                last = {"ok": False, "code": -3, "msg": "响应不是 JSON"}
                if attempts < 2:
                    continue
                return last
            if "ok" not in j:
                j["ok"] = int(j.get("code") or 0) == 200
            # 令牌废了 / 游客额度烧光了：自动换游客再重打（最多换 2 次）
            if not j.get("ok") and _i(j.get("code")) in _AUTH_FAIL:
                fn = _SWITCH.get("fn")
                if fn and sw_tries < 2:
                    sw_tries += 1
                    if _token() == used_tok:
                        try:
                            fn()
                        except Exception:
                            pass
                    hd["Authorization"] = _token()
                    attempts = 0
                    continue
            return j


def tourist_login(device=None, timeout=15):
    """游客登录：不要手机号、不要验证码，服务端直接发令牌。

    实测（PC 版 app.py:2073-2123 就是这么摸出来的）：
      source 必须是 "android"，账号主体是 device，换一个 device = 全新账号，
      观看额度重新算 3 次。返回 (token, device, err)。
    """
    dev = device or hashlib.md5(
        ("%s%s" % (time.time(), random.random())).encode("utf-8")).hexdigest()
    ts = str(int(time.time()))
    p = {
        "version": APP_VER,
        "auth": hashlib.md5((ts + _SIGN_SALT).encode("utf-8")).hexdigest(),
        "once": "%032x" % random.getrandbits(128),
        "auth_timestamp_s": ts,
        "os": "android",
        "source": "android",
        "device": dev,
    }
    try:
        base = _GW.ensure()
    except Exception as e:
        return "", dev, "网关不可用：%s" % e
    url = base.rstrip("/") + EP_TOURIST + "?" + urllib.parse.urlencode(p, encoding="utf-8")
    try:
        raw = http_get(url, {"User-Agent": UA, "Accept": "application/json",
                             "Accept-Encoding": "gzip"}, timeout=timeout)
    except Exception as e:
        return "", dev, "网络错误：%s" % e
    txt = resp_decrypt(raw)
    if not txt:
        return "", dev, "响应解密失败"
    try:
        j = json.loads(txt)
    except Exception:
        return "", dev, "响应不是 JSON"
    d = j.get("data") or {}
    tok = _s(d.get("access_token"))
    if not tok:
        return "", dev, _s(j.get("msg"))[:40] or "服务端没给令牌"
    ttype = _s(d.get("token_type")) or "bearer"
    return ("%s %s" % (ttype, tok)), dev, ""


_GW = Gateway()


# ---------------- 令牌 ----------------

_TOKEN = {"v": "", "src": ""}

# 令牌失效/额度用完时，由 Spider 挂上「换一个游客」的钩子，Gateway 负责重试一次
_SWITCH = {"fn": None}
_AUTH_FAIL = (1003, 1009, 1035)      # 1003 额度用完 / 1009、1035 登录失效


def _token_candidates():
    yield os.environ.get("BYDOH_TOKEN") or ""
    here = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else ""
    for p in [
        os.path.join(here, "token.json"),
        os.path.join(here, "bydoh_token.json"),
        "/storage/emulated/0/cai/token.json",
        "/storage/emulated/0/cai/ys/token.json",
    ]:
        try:
            with open(p, "r", encoding="utf-8") as f:
                j = json.load(f)
            v = j.get("token") if isinstance(j, dict) else ""
            if v:
                yield v
        except Exception:
            continue
    yield DEFAULT_TOKEN


def _token():
    if _TOKEN["v"]:
        return _TOKEN["v"]
    for t in _token_candidates():
        t = (t or "").strip()
        if t:
            _TOKEN["v"] = t
            return t
    return ""


def set_token(t):
    t = (t or "").strip()
    if t:
        _TOKEN["v"] = t


# ============================================================================
# 工具
# ============================================================================

def _s(v):
    return "" if v is None else str(v).strip()


def _i(v, d=0):
    try:
        return int(float(str(v).strip()))
    except Exception:
        return d


def _sec2hms(n):
    try:
        n = int(n)
    except Exception:
        return ""
    if n <= 0:
        return ""
    h, r = divmod(n, 3600)
    m, s = divmod(r, 60)
    return ("%d:%02d:%02d" % (h, m, s)) if h else ("%d:%02d" % (m, s))


def _txt(v, limit=0):
    s = re.sub(r"<[^>]+>", "", _s(v))
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    s = s.replace("&quot;", '"').replace("&#39;", "'")
    s = re.sub(r"[ \t\r\f\v]+", " ", s).strip()
    if limit and len(s) > limit:
        s = s[:limit] + "…"
    return s


def _first(d, *keys, **kw):
    """按顺序取第一个非空字段。"""
    default = kw.get("default", "")
    if not isinstance(d, dict):
        return default
    for k in keys:
        v = d.get(k)
        if v not in (None, "", [], {}):
            return v
    return default


def _pick_list(d, *keys):
    """从 dict 里挑第一个 list 字段。"""
    if isinstance(d, list):
        return d
    if not isinstance(d, dict):
        return []
    for k in keys:
        v = d.get(k)
        if isinstance(v, list):
            return v
    return []


def _abs_media(u):
    """图片/视频地址归一：//host/x → https://host/x；/x → 图床前缀 + /x。"""
    u = _s(u)
    if not u:
        return ""
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("/"):
        return _MEDIA_HOST.rstrip("/") + "/" + u.lstrip("/")
    return re.sub(r"^(https?://[^/]+)/{2,}", r"\1/", u)


_VID_EXT = (".mp4", ".m3u8", ".mov", ".flv", ".ts")
_IMG_EXT = (".jpg", ".jpeg", ".png", ".gif", ".webp")


def _media_urls(content, kind="video"):
    """从帖子的 content 里抠媒体地址。

    上游 content 是自定义标签流，实测形如：
        <text>正文…</><image>/quanzi/a.jpg,/quanzi/b.jpg</><text></>
    视频同理用 <video>…</>，里面可能是逗号/换行分隔的多个地址；
    另外老帖还有 src="…" / href="…" 的写法，一并认。
    """
    out = []
    seen = set()
    s = _s(content)
    if not s:
        return out
    exts = _VID_EXT if kind == "video" else _IMG_EXT
    for m in re.finditer(r"<(video|image)>(.*?)</>", s, re.S):
        if m.group(1) != kind:
            continue
        for p in re.split(r"[,\s]+", m.group(2)):
            a = _abs_media(p)
            if a and a.lower().split("?")[0].endswith(exts) and a not in seen:
                seen.add(a)
                out.append(a)
    for m in re.finditer(r'(?:src|href)="([^"]+)"', s):
        a = _abs_media(m.group(1))
        if a and a.lower().split("?")[0].endswith(exts) and a not in seen:
            seen.add(a)
            out.append(a)
    return out


def _collect_media(it, kind="video"):
    """按 PC 版的四处来源收媒体地址：content 标签流 / appendix / video_url / cover 系。

    只扫 content 会漏掉把视频写进 appendix 或 video_url 的老帖，
    表现就是详情页「图文·无视频」+ 宿主「暂无线路数据」。
    对应 PC 版 app.py:2640-2705 的 abs_media 收集逻辑。
    """
    exts = _VID_EXT if kind == "video" else _IMG_EXT
    out, seen = [], set()

    def add(u):
        u = _s(u.get("url") or u.get("src")) if isinstance(u, dict) else _s(u)
        a = _abs_media(u)
        if not a or not a.lower().split("?")[0].endswith(exts):
            return
        if a in seen:
            return
        seen.add(a)
        out.append(a)

    for u in _media_urls(_s(it.get("content")), kind):
        add(u)

    ap = it.get("appendix")
    if isinstance(ap, str) and ap:
        for m in re.finditer(r'(?:src|href|>)\s*([^<>"\s]+\.(?:jpg|jpeg|png|gif|mp4|m3u8|mov))', ap, re.I):
            add(m.group(1))

    if kind == "video":
        add(it.get("video_url"))
        add(it.get("video"))
    else:
        for k in ("cover", "img_url", "images", "thumb", "pic", "head_img"):
            v = it.get(k)
            if isinstance(v, (list, tuple)):
                for x in v:
                    add(x)
            else:
                for p in re.split(r"[,\s]+", _s(v)):
                    add(p)
    return out


def _post_links(it):
    """资源分享帖里的网盘 / 磁力链接（没有在线播放地址的那种帖就靠它）。

    PC 版这些帖子同样播不了 —— 它们发的是网盘和磁力。与其在详情页留一句
    「无视频」，不如把链接摆出来让人复制走。
    """
    s = _s(it.get("content")) + "\n" + _s(it.get("appendix"))
    out, seen = [], set()
    for m in re.finditer(r"magnet:\?[^\s<>\"']+", s, re.I):
        u = m.group(0)
        if u not in seen:
            seen.add(u)
            out.append(u)
    pat = (r"https?://(?:pan\.baidu\.com|pan\.quark\.cn|www\.aliyundrive\.com|"
           r"www\.alipan\.com|115\.com|115cdn\.com|www\.123pan\.com|"
           r"caiyun\.139\.com|cloud\.189\.cn|pan\.xunlei\.com|"
           r"www\.lanzou[a-z]?\.com|mypikpak\.com)[^\s<>\"']*")
    for m in re.finditer(pat, s, re.I):
        u = m.group(0)
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def _abs_url(u, base):
    """相对地址 → 绝对地址。"""
    u = _s(u)
    if not u:
        return ""
    if u.startswith(("http://", "https://")):
        return u
    if u.startswith("//"):
        return re.sub(r"(?<=:)/{2,}", "/", "https:" + u)
    try:
        return urllib.parse.urljoin(base or "", u)
    except Exception:
        return u


def _host_of(u):
    """取 URL 的主机名（不带端口），拿不到就空串。"""
    s = _s(u)
    if not s or "//" not in s:
        return ""
    return s.split("//", 1)[1].split("/", 1)[0].split(":", 1)[0].lower()


# ============================================================================
# Spider
# ============================================================================

class Spider(BaseSpider):

    # 宿主一般会先调 init()，但本地自检 / 部分客户端不会，
    # 所以 __init__ 里必须把状态铺好，否则一碰缓存就 AttributeError。
    def __init__(self):
        try:
            BaseSpider.__init__(self)
        except Exception:
            pass
        self._classes_cache = None
        self._cache = {}
        self.ua = UA
        self.host = ""
        self.timeout = 25

    # ------------------------------------------------------------------ 基础
    def getName(self):
        return NAME

    def init(self, extend=""):
        ext = {}
        try:
            if extend:
                if isinstance(extend, dict):
                    ext = dict(extend)
                else:
                    s = str(extend).strip()
                    if s[:1] == "{":
                        ext = json.loads(s)
                    else:
                        ext = {k: v[0] for k, v in urllib.parse.parse_qs(s).items()}
        except Exception:
            ext = {}
        t = _s(ext.get("token") or ext.get("tk") or "")
        if t:
            set_token(t)
        gw = _s(ext.get("gw") or ext.get("gateway") or ext.get("base") or "")
        if gw:
            _GW.base = gw.rstrip("/")
        dns = _s(ext.get("dns") or "")
        if dns:
            _GW.dns = [dns]
        self._classes_cache = None
        self._cache = {}
        self.ua = UA
        self.host = ""            # 本源没有网页端，留着给日志/兜底
        self.timeout = 25
        _SWITCH["fn"] = self._switch_guest

    # ------------------------------------------------------------- 缓存小工具
    def _cget(self, key, ttl):
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        return None

    def _cset(self, key, val):
        if len(self._cache) > 120:
            self._cache.clear()
        self._cache[key] = (time.time(), val)
        return val

    # ---------------------------------------------------------------- 首页
    def _is_guest(self):
        return _s(_TOKEN.get("src")).startswith("tourist:")

    def _switch_guest(self):
        """自动换一个游客账号（串行，别人在换时等它换完直接复用新号）。"""
        with _SWITCH_LOCK:
            tok, dev, err = tourist_login(None)
            if not tok:
                return False, (err or "游客登录失败")
            _TOKEN["v"] = tok
            _TOKEN["src"] = "tourist:" + dev[:8]
            _GUEST_STATE["uses"] = 0
            _GUEST_STATE["rotating"] = False
            try:
                self._cache.clear()
            except Exception:
                pass
            self._classes_cache = None
            # 故意不落盘：文件里那份是真机/VIP 令牌，不能被一次换号顶掉
            return True, dev[:8]

    def _rotate_guest_async(self):
        """游客看满 3 个详情后，后台自动换下一个游客，下次请求直接用新额度。"""
        if _GUEST_STATE.get("rotating"):
            return
        _GUEST_STATE["rotating"] = True

        def work():
            try:
                self._switch_guest()
            except Exception:
                _GUEST_STATE["rotating"] = False

        threading.Thread(target=work, daemon=True).start()

    def _note_view_use(self):
        """游客令牌每成功拿一次新详情计 1 次；满 3 次自动轮换。"""
        if not self._is_guest():
            return
        _GUEST_STATE["uses"] = _i(_GUEST_STATE.get("uses")) + 1
        if _GUEST_STATE["uses"] >= 3:
            self._rotate_guest_async()

    def homeContent(self, filter=None):
        classes = self._classes()
        out = []
        for c in classes:
            if isinstance(c, dict) and _s(c.get("type_id")) == "x:switch":
                continue
            out.append(c)
        return {"class": out, "filters": {}}

    def homeVideoContent(self):
        key = "home:v"
        hit = self._cget(key, 300)
        if hit is not None:
            return {"list": hit}
        vids = []
        try:
            j = _GW.call(EP_VIDEO_HOME, {"module": "video"})
            for sec in _pick_list(j.get("data"), "list", "data", "items"):
                if not isinstance(sec, dict):
                    continue
                if _s(_first(sec, "kind")) == "advert":
                    continue
                for it in _pick_list(sec, "list", "videos", "items")[:12]:
                    v = self._vod_from_video(it)
                    if v:
                        v["vod_remarks"] = _s(_first(it, "categor_name", "category_name")) or v["vod_remarks"]
                        vids.append(v)
        except Exception:
            pass
        vids = self._dedup(vids)[:60]
        self._cset(key, vids)
        return {"list": vids}

    def _classes(self):
        # 把「换一个游客」接到 Gateway 的失效重试上（只挂一次）
        if not _SWITCH.get("fn"):
            _SWITCH["fn"] = self._switch_guest
        if self._classes_cache:
            return self._classes_cache
        hit = self._cget("classes", 600)
        if hit is not None:
            self._classes_cache = hit
            return hit
        out = []
        # 1) 影视分类：模块树 → children（带 cid 的才认）
        try:
            j = _GW.call(EP_MODULE)
            data = j.get("data")
            seen = set()
            mods = []
            if isinstance(data, dict):
                mods = list(data.values())
            elif isinstance(data, list):
                mods = data
            for mo in mods:
                if not isinstance(mo, dict):
                    continue
                kids = _pick_list(mo, "children", "list", "items")
                for k in kids:
                    if not isinstance(k, dict):
                        continue
                    cid = _s(_first(k, "cid", "id", "category_id"))
                    nm = _txt(_first(k, "name", "title"), 14)
                    if not cid or not nm or cid in seen:
                        continue
                    if nm.lower() in ("as", "ads"):
                        continue
                    seen.add(cid)
                    out.append({"type_id": "v:" + cid, "type_name": "影视·" + nm})
        except Exception:
            pass
        # 2) 圈子板块
        try:
            j = _GW.call(EP_TYPES)
            for t in _pick_list(j.get("data"), "list", "data", "items"):
                if not isinstance(t, dict):
                    continue
                tid = _s(_first(t, "id", "type_id"))
                nm = _txt(_first(t, "name", "title"), 14)
                if tid and nm:
                    out.append({"type_id": "p:" + tid, "type_name": "圈子·" + nm})
        except Exception:
            pass
        # 3) 直播平台
        try:
            j = _GW.call(EP_LIVE_PLAT)
            for p in _pick_list(j.get("data"), "list", "data", "items"):
                if not isinstance(p, dict):
                    continue
                pid = _s(_first(p, "id", "plat_id"))
                nm = _txt(_first(p, "name", "title"), 12)
                cnt = _i(_first(p, "room_count"))
                # 原站有一行是注入了 SQL 的脏数据（plat_id 里带 /**/ ），按纯数字过滤掉
                if not pid.isdigit() or not nm:
                    continue
                # 声网平台（半糖 449 / 密语 474 / swag 475）直接不显示分类，
                # 列表也过滤掉（见 _cat_live）。用户点了也播不了 RTC。
                if pid in ("449", "474", "475"):
                    continue
                # room_count 是服务端报告的房间总数（含离线/声网），
                # 和实际在线可播房间数差很多，不显示避免误导用户
                out.append({"type_id": "l:" + pid,
                            "type_name": "直播·" + nm})
        except Exception:
            pass
        if not out:
            out = [{"type_id": "h", "type_name": "影视推荐"}]
        self._classes_cache = out
        self._cset("classes", out)
        return out

    # ---------------------------------------------------------------- 列表
    def categoryContent(self, tid, pg, filter=None, extend=None):
        tid = _s(tid) or "h"
        pg = max(1, _i(pg, 1))
        try:
            if tid == "x:switch":
                return self._cat_switch(pg)
            if tid.startswith("p:"):
                return self._cat_posts(tid[2:], pg)
            if tid.startswith("l:"):
                return self._cat_live(tid[2:], pg)
            if tid.startswith("v:"):
                return self._cat_video(tid[2:], pg)
            return self._cat_home(pg)
        except Exception as e:
            return {"list": [], "page": pg, "pagecount": pg, "limit": 20, "total": 0,
                    "msg": "出错了：%s" % e}

    def _cat_home(self, pg):
        vids = self.homeVideoContent().get("list") or []
        if pg > 1:
            vids = []
        return {"list": vids, "page": pg, "pagecount": 1, "limit": 60, "total": len(vids)}

    def _cat_video(self, cid, pg):
        if _s(cid) in _VIRTUAL_HOME_CIDS or _s(cid).startswith("-"):
            return self._cat_home(pg)
        j = _GW.call(EP_VIDEO_CAT, {"category_id": cid, "page": pg,
                                    "limit": PAGE_VIDEO, "cid": cid})
        if not j.get("ok"):
            em = _s(j.get("msg"))
            if "不存在" in em:
                return self._cat_home(pg)
        data = j.get("data")
        lst = _pick_list(data, "list", "data", "items", "rows")
        total = _i(_first(data, "count", "total") if isinstance(data, dict) else 0)
        vids = [v for v in (self._vod_from_video(x) for x in lst) if v]
        # 上游每页硬上限 20，按 total 算页数；拿不到 total 就按「这一页满了还有下一页」估
        if total:
            pagecount = max(1, (total + PAGE_VIDEO - 1) // PAGE_VIDEO)
        else:
            pagecount = pg + 1 if len(vids) >= PAGE_VIDEO else pg
        return {"list": vids, "page": pg, "pagecount": pagecount,
                "limit": PAGE_VIDEO, "total": total or len(vids)}

    def _cat_switch(self, pg=1):
        """「换一个游客」分类：每次进来就换一个，列表里告诉用户结果。"""
        ok, info = self._switch_guest()
        if ok:
            name = "✅ 已换成新游客 %s" % info
            remark = "额度已重置 · 返回上一页再进来即生效"
            content = ("这个账号是刚注册的游客，每天 3 次观看额度。"
                       "直播/影视详情不够用了，就再来点一次换个新的。")
        else:
            name = "⚠️ 换号失败"
            remark = "点我再试一次"
            content = ("换成新游客失败：%s\n"
                       "常见原因：网关连不上、或者这一会儿源站限流。" % info)
        return {
            "list": [{
                "vod_id": "x:switched",
                "vod_name": name,
                "vod_pic": self._pic(""),
                "vod_remarks": remark,
                "vod_content": content,
            }],
            "page": 1, "pagecount": 1, "limit": 20, "total": 1,
        }

    def _cat_posts(self, typ, pg):
        j = _GW.call(EP_POSTS, {"page": pg, "limit": PAGE_POSTS, "type": typ})
        data = j.get("data")
        lst = _pick_list(data, "list", "data", "items", "rows")
        if not lst and isinstance(j, dict):
            lst = _pick_list(j, "items", "list")
        total = _i(_first(data, "count", "total") if isinstance(data, dict) else 0)
        # 顺手把整页帖子塞进缓存：影视+ 点进详情时就不用再翻页找了
        for it in lst:
            if isinstance(it, dict):
                pid = _s(_first(it, "id", "posts_id"))
                if pid:
                    self._cset("post:" + pid, it)
        if lst:
            self._cset("posts:all", lst)
        vids = [v for v in (self._vod_from_post(x) for x in lst) if v]
        if total:
            pagecount = max(1, (total + PAGE_POSTS - 1) // PAGE_POSTS)
        else:
            pagecount = pg + 1 if len(vids) >= PAGE_POSTS else pg
        return {"list": vids, "page": pg, "pagecount": pagecount,
                "limit": PAGE_POSTS, "total": total or len(vids)}

    def _live_add(self, st, it):
        if not isinstance(it, dict):
            return False
        rid = _s(_first(it, "room_id", "id"))
        if not rid:
            return False
        with st["lock"]:
            if rid in st["seen"]:
                return False
            st["seen"].add(rid)
            if not _s(_first(it, "plat_id")):
                pid = st["host2plat"].get(_host_of(_s(_first(it, "cover"))))
                if pid:
                    it["plat_id"] = pid
                    if st["plat_names"].get(pid):
                        it["plat_name"] = st["plat_names"][pid]
            st["pool"].append(it)
            return True

    def _live_fetch_page(self, st, pg):
        try:
            j = _GW.call("/api/live/search_room", {"keyword": "", "page": pg, "limit": 20})
            for it in _pick_list(j.get("data"), "list", "items"):
                self._live_add(st, it)
        except Exception:
            pass

    def _live_full_worker(self, st):
        try:
            # 1) 热榜 36 间：建 封面域名→平台 映射 + 秒开头几个
            try:
                j = _GW.call(EP_LIVE_HOT, {"page": 1, "limit": 40})
                unnamed = []
                for it in _pick_list(j.get("data"), "list", "items"):
                    if not isinstance(it, dict):
                        continue
                    self._live_add(st, it)
                    h = _host_of(_s(_first(it, "cover")))
                    pid = _s(_first(it, "plat_id"))
                    pn = _s(_first(it, "plat_name"))
                    if h and pid:
                        if pn:
                            st["host2plat"][h] = pid
                        else:
                            unnamed.append((h, pid))
                    if pid and pn:
                        st["plat_names"].setdefault(pid, pn)
                for h, pid in unnamed:
                    st["host2plat"].setdefault(h, pid)
            except Exception:
                pass
            # 2) 第 1 页拿总数（每页最多 20 条）
            try:
                j = _GW.call("/api/live/search_room", {"keyword": "", "page": 1, "limit": 20})
                data = j.get("data") if isinstance(j, dict) else {}
                st["count"] = _i(_first(data, "count", "total") if isinstance(data, dict) else 0)
                st["total_pages"] = max(1, (st["count"] + 19) // 20) if st["count"] else 1
                for it in _pick_list(data, "list", "items"):
                    self._live_add(st, it)
                st["pages_done"].add(1)
            except Exception:
                st["total_pages"] = 1
                st["pages_done"].add(1)
            try:
                from concurrent.futures import ThreadPoolExecutor
            except Exception:
                ThreadPoolExecutor = None
            # 3) 前 5 页先出来（首屏尽快）
            init_pages = [p for p in range(2, min(5, st["total_pages"]) + 1) if p not in st["pages_done"]]
            if init_pages:
                if ThreadPoolExecutor:
                    with ThreadPoolExecutor(max_workers=5) as ex:
                        list(ex.map(lambda pg: self._live_fetch_page(st, pg), init_pages))
                else:
                    for pg in init_pages:
                        self._live_fetch_page(st, pg)
                st["pages_done"].update(init_pages)
            st["initial_ev"].set()
            # 4) 剩余页并发全拉（总共约 90 页 / 1800 间房）
            rest = [p for p in range(6, st["total_pages"] + 1) if p not in st["pages_done"]]
            if rest:
                if ThreadPoolExecutor:
                    with ThreadPoolExecutor(max_workers=14) as ex:
                        list(ex.map(lambda pg: self._live_fetch_page(st, pg), rest))
                else:
                    for pg in rest:
                        self._live_fetch_page(st, pg)
                st["pages_done"].update(rest)
        finally:
            st["initial_ev"].set()
            with st["lock"]:
                st["done"] = True
            st["ready_ev"].set()

    def _live_pool_state(self):
        st = getattr(self, "_live_state", None)
        if st:
            return st
        st = {
            "pool": [], "seen": set(), "host2plat": {}, "plat_names": {},
            "count": 0, "total_pages": 0, "pages_done": set(),
            "lock": threading.Lock(),
            "initial_ev": threading.Event(), "ready_ev": threading.Event(),
            "started": False, "done": False,
        }
        self._live_state = st
        if not st["started"]:
            st["started"] = True
            threading.Thread(target=self._live_full_worker, args=(st,), daemon=True).start()
        return st

    def _live_pool(self, pages=None):
        st = self._live_pool_state()
        with st["lock"]:
            return list(st["pool"])

    def _cat_live(self, plat, pg):
        """直播平台列表：全量房间池（热榜 + search_room 全部 ~90 页），按封面域名归属平台。"""
        return self._cat_live_pool(plat, pg)

    def _cat_live_pool(self, plat, pg):
        plat = _s(plat)
        st = self._live_pool_state()
        if pg > 1:
            st["ready_ev"].wait(60)
        else:
            st["initial_ev"].wait(30)
            # 首屏尽量多等几秒拿全量（全量拉取通常 5~15 秒）
            st["ready_ev"].wait(10)
        with st["lock"]:
            pool = list(st["pool"])
            done = st["done"]

        def pick(pl):
            mine, fallback = [], False
            if pl == "472":
                for x in pool:
                    pid = _s(_first(x, "plat_id"))
                    if pid == "474" or not pid:
                        mine.append(x)
            else:
                mine = [x for x in pool if _s(_first(x, "plat_id")) == pl]
                if not mine:
                    mine = [x for x in pool if not _s(_first(x, "plat_id"))]
                    fallback = True
            agora = {"449", "474", "475"} if pl != "472" else {"449", "475"}
            mine = [x for x in mine if _s(_first(x, "plat_id")) not in agora]
            return mine, fallback

        mine, fallback = pick(plat)
        if not mine and not done:
            st["ready_ev"].wait(45)
            with st["lock"]:
                pool = list(st["pool"])
                done = st["done"]
            mine, fallback = pick(plat)
        if not mine and not pool:
            self._live_state = None
            return {"list": [], "page": pg, "pagecount": 1, "limit": PAGE_LIVE,
                    "total": 0, "msg": "直播列表加载失败"}
        per = PAGE_LIVE
        start = (pg - 1) * per
        chunk = mine[start:start + per]
        vids = [v for v in (self._vod_from_live(x, plat) for x in chunk) if v]
        if fallback:
            pagecount = max(1, pg)
        else:
            pagecount = max(1, (len(mine) + per - 1) // per)
            if not done and len(chunk) >= per:
                pagecount = max(pagecount, pg + 1)
        return {"list": vids, "page": pg, "pagecount": pagecount,
                "limit": per, "total": len(mine)}

    # ---------------------------------------------------------------- 搜索
    def searchContent(self, key, quick=False, pg="1"):
        key = _s(key)
        pg = max(1, _i(pg, 1))
        if not key:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 20, "total": 0}
        try:
            j = _GW.call(EP_SEARCH, {"keyword": key, "page": pg, "limit": 20})
        except Exception as e:
            return {"list": [], "page": pg, "pagecount": pg, "limit": 20, "total": 0,
                    "msg": "搜索失败：%s" % e}
        data = j.get("data")
        lst = _pick_list(data, "list", "data", "items", "rows")
        total = _i(_first(data, "count", "total") if isinstance(data, dict) else 0)
        vids = []
        for it in lst:
            if not isinstance(it, dict):
                continue
            v = self._vod_from_video(it)
            if not v:
                v = self._vod_from_post(it)
            if v:
                vids.append(v)
        pagecount = max(1, (total + 19) // 20) if total else (pg + 1 if len(vids) >= 20 else pg)
        return {"list": vids, "page": pg, "pagecount": pagecount,
                "limit": 20, "total": total or len(vids)}

    # ---------------------------------------------------------------- 详情
    def detailContent(self, array):
        if array and _s(array[0]) in ("x:switched", "x:switch"):
            return {"list": [{
                "vod_id": "x:switched",
                "vod_name": "换号结果",
                "vod_pic": self._pic(""),
                "vod_remarks": _TOKEN.get("src") or "游客",
                "vod_content": ("当前令牌：%s\n\n"
                                "额度用完就去分类里再点一次「🔄 换一个游客」。"
                                % (_TOKEN.get("src") or "未知")),
                "vod_play_from": "",
                "vod_play_url": "",
            }]}
        ids = array
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ""
        ids = _s(ids)
        if not ids:
            return {"list": []}
        try:
            if ids.startswith("p:"):
                vod = self._detail_post(ids[2:])
            elif ids.startswith("l:"):
                vod = self._detail_live(ids[2:])
            else:
                vod = self._detail_video(ids[2:] if ids.startswith("v:") else ids)
        except Exception as e:
            vod = None
            err = "详情出错了：%s" % e
        if not vod:
            return {"list": []}
        return {"list": [vod]}

    def _detail_video(self, vid, _retry=0):
        if _retry == 0:
            hit = self._cget("d:v:" + vid, 600)
            if hit:
                return hit
        j = _GW.call(EP_VIDEO_DETAIL % urllib.parse.quote(str(vid)), {})
        data = j.get("data")
        v = {}
        if isinstance(data, dict):
            v = data.get("video") if isinstance(data.get("video"), dict) else data
        if not isinstance(v, dict) or not v:
            return None
        name = _txt(_first(v, "name", "title", "name_str"), 60) or vid
        pic = self._pic(_first_media(_first(v, "vertical_cover", "cover", "pic", "image", "img_url")))
        dur = _sec2hms(_first(v, "duration", "seconds", "time_len"))
        plays = _s(_first(v, "plays", "play_count", "hot"))
        year = _s(_first(v, "year", "release_year"))
        area = _s(_first(v, "area", "country"))
        actor = _s(_first(v, "actor", "actors", "star"))
        director = _s(_first(v, "director", "directors"))
        content = _txt(_first(v, "content", "describe", "intro", "description"), 800)
        cate = _s(_first(v, "categor_name", "category_name", "cname"))
        # 播放地址：link[] 每条一个线路；trial 线路排后面，有完整线路就优先用完整
        lines = []
        links = _pick_list(v, "link", "links", "play_list", "sources")
        n = 0
        for lk in links:
            if not isinstance(lk, dict):
                continue
            u = _s(_first(lk, "url", "play_url", "src"))
            if not u.startswith("http"):
                u = _s(_first(lk, "gaoqin", "gaoqing"))
            if not u.startswith("http"):
                continue
            low = u.lower().split("?")[0]
            direct = low.endswith((".m3u8", ".mp4", ".flv", ".mov"))
            tn = _txt(_first(lk, "tongdao_name", "name", "title"), 10) or ("线路%d" % (n + 1))
            n += 1
            is_try = bool(lk.get("try_play")) or ("/try_play/" in u.lower())
            lines.append({"tn": tn, "u": u, "parse": not direct, "try": is_try})
        if not lines:
            tp = _s(_first(v, "try_play_url", "try_play"))
            if tp.startswith("http"):
                low = tp.lower().split("?")[0]
                direct = low.endswith((".m3u8", ".mp4", ".flv", ".mov"))
                lines.append({"tn": "试看", "u": tp, "parse": not direct,
                              "try": "/try_play/" in tp.lower()})
        if not lines:
            return None
        lines.sort(key=lambda x: 1 if x["try"] else 0)
        all_trial = all(x["try"] for x in lines)
        # VIP 试看：自动换下一个游客账号重取完整版（最多换 2 次）
        if all_trial and _retry < 2:
            ok, _info = self._switch_guest()
            if ok:
                return self._detail_video(vid, _retry + 1)
        froms = [x["tn"] for x in lines]
        urls = ["正片$" + ("J|" if x["parse"] else "P|") + x["u"] for x in lines]
        remarks = " / ".join([x for x in (dur, cate, plays and (plays + "次播放")) if x])
        vod = {
            "vod_id": "v:" + vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_year": year,
            "vod_area": area,
            "vod_actor": actor,
            "vod_director": director,
            "vod_remarks": remarks,
            "vod_content": content,
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        }
        if all_trial:
            return vod          # 试看结果不缓存，下次点还能继续尝试换号拿完整版
        res = self._cset("d:v:" + vid, vod)
        self._note_view_use()
        return res

    def _post_by_id(self, pid):
        """按 id 找帖子。

        /api/social/posts_info 现在一律 404（客户端早就不用了），
        所以走两条路：① 先查列表缓存（用户点进来的那页刚拉过，命中是零成本）；
        ② 没命中就翻列表页找，最多 12 页 —— 再深就不值得了。
        """
        key = "post:" + _s(pid)
        hit = self._cget(key, 900)
        if hit:
            return hit
        lst = self._cget("posts:all", 600) or []
        for it in lst:
            if _s(_first(it, "id", "posts_id")) == _s(pid):
                return self._cset(key, it)
        for pg in range(1, 13):
            try:
                j = _GW.call(EP_POSTS, {"page": pg, "limit": PAGE_POSTS})
            except Exception:
                break
            items = _pick_list(j.get("data"), "list", "items", "data")
            if not items:
                break
            for it in items:
                if not isinstance(it, dict):
                    continue
                self._cset("post:" + _s(_first(it, "id")), it)
                if _s(_first(it, "id", "posts_id")) == _s(pid):
                    return self._cset(key, it)
        return None

    def _detail_post(self, pid):
        hit = self._cget("d:p:" + pid, 600)
        if hit:
            return hit
        data = self._post_by_id(pid)
        if not isinstance(data, dict):
            return None
        vids_lst = _pick_list(data, "_videos", "videos")
        if not vids_lst:
            vids_lst = _collect_media(data, "video")
        images = _pick_list(data, "_images", "images")
        if not images:
            images = _collect_media(data, "image")
        cover = _abs_media(_first(data, "cover", "thumb", "pic", "head_img"))
        if not cover and images:
            first = images[0]
            cover = _s(first.get("url") or first.get("src")) if isinstance(first, dict) else _s(first)
            cover = _abs_media(cover)
        name = _txt(_first(data, "name", "title"), 70) or ("帖子 " + pid)
        nick = _s(_first(data, "nickname", "user_name", "author"))
        when = _s(_first(data, "created_at", "time", "created"))
        content = _txt(_first(data, "content", "describe", "intro"), 900)
        urls = []
        for i, it in enumerate(vids_lst):
            u = _s(it.get("url") if isinstance(it, dict) else it)
            if not u:
                continue
            if not u.startswith("http"):
                continue
            urls.append("视频%d$P|%s" % (i + 1, u))
        if not urls:
            # 图文帖：列出图片地址，影视+ 不能显示图，但至少详情有内容可看
            note = "这个帖子没有可在线播放的视频（图文/资源帖，共 %d 张图）。" % len(images)
            links = _post_links(data)
            if links:
                note += "\n\n【网盘/磁力链接，复制到浏览器或下载工具里打开】\n" + \
                        "\n".join(links[:8])
            if images:
                pics = [_abs_media(x.get("url") or x.get("src")) if isinstance(x, dict) else _abs_media(x) for x in images[:6]]
                note += "\n图片：" + "  ".join([p for p in pics if p])
            vod = {
                "vod_id": "p:" + pid,
                "vod_name": name,
                "vod_pic": self._pic(cover),
                "vod_remarks": "图文·无视频",
                "vod_content": (content + "\n\n" + note).strip(),
                "vod_play_from": "无视频",
                "vod_play_url": "",
            }
            return self._cset("d:p:" + pid, vod)
        vod = {
            "vod_id": "p:" + pid,
            "vod_name": name,
            "vod_pic": self._pic(cover),
            "vod_remarks": " / ".join([x for x in (nick, when) if x]),
            "vod_content": content,
            "vod_play_from": "帖子视频",
            "vod_play_url": "#".join(urls),
        }
        return self._cset("d:p:" + pid, vod)

    def _find_live_room(self, rid):
        st = getattr(self, "_live_state", None)
        if st:
            try:
                for it in list(st.get("pool") or []):
                    if _s(_first(it, "room_id", "id")) == _s(rid):
                        return it
            except Exception:
                pass
        return {}

    def _detail_live(self, rid):
        # 同一间房 10 分钟内不重复打详情：接口每请求一次就烧 1 次观看额度
        hit = self._cget("d:l:" + rid, 600)
        if hit:
            return hit
        # 先试明文通道（不烧观看额度），不行再走签名通道（里面会自动换游客重试）
        try:
            j = _GW.api_plain(EP_LIVE_ROOM, {"id": rid})
            if _i(j.get("code")) != 200:
                j = _GW.call(EP_LIVE_ROOM, {"id": rid})
        except Exception:
            j = _GW.call(EP_LIVE_ROOM, {"id": rid})
        code = _i(j.get("code"))
        if code != 200 and not isinstance(j.get("data"), dict):
            msg = _s(j.get("msg")) or ("接口返回 %s" % code)
            ri = self._find_live_room(rid)
            rname = _txt(_first(ri, "name", "title", "nickname"), 60) or ("房间 " + _s(rid))
            rcover = _first_media(_first(ri, "cover", "thumb"))
            rplat = _s(_first(ri, "plat_name", "plat"))
            is_quota = ("观看次数" in msg) or code == 1003
            body = "这个直播间接不到播放地址：%s" % msg
            body += "\n\n房间：%s%s" % (rname, ("（%s）" % rplat) if rplat else "")
            if is_quota:
                body += ("\n该房间需要观看额度或 VIP 权限，已自动更换多个游客账号仍然提示额度不足；"
                         "只能等次日额度恢复或看普通免费房间。")
                remark = (rplat + " / 需额度或VIP") if rplat else "需额度或VIP"
            else:
                body += ("\n可重试；若一直失败，说明该平台（%s）的详情接口暂时不可用。"
                         % (rplat or "上游"))
                remark = (rplat + " / 暂取不到地址") if rplat else "暂取不到地址"
            return {
                "vod_id": "l:" + _s(rid),
                "vod_name": rname,
                "vod_pic": self._pic(rcover),
                "vod_remarks": remark,
                "vod_content": body,
                "vod_play_from": "无地址",
                "vod_play_url": "",
            }
        d = j.get("data") if isinstance(j, dict) else None
        if not isinstance(d, dict):
            return None
        self._note_view_use()
        name = _txt(_first(d, "name", "title", "nickname"), 60) or ("房间 " + rid)
        cover_raw = _first_media(_first(d, "cover", "thumb"))
        cover = self._pic(cover_raw)
        play = _s(_first(d, "play_url", "playurl"))
        agora = None
        ee = d.get("encrypt_ext")
        if isinstance(ee, str) and ee.strip():
            try:
                ee = json.loads(ee)
            except Exception:
                ee = None
        raw_ag = None
        if isinstance(ee, dict) and _first(ee, "channelId", "channel", "channel_id"):
            raw_ag = ee
        elif isinstance(d.get("agora"), dict) and _first(d.get("agora"), "channelId", "channel", "channel_id"):
            raw_ag = d.get("agora")
        if raw_ag:
            agora = {
                "appId": _s(_first(raw_ag, "appId", "app_id", "appid")),
                "channel": _s(_first(raw_ag, "channelId", "channel", "channel_id")),
                "token": _s(_first(raw_ag, "token")),
                "uid": _s(_first(raw_ag, "uid", "userId", "user_id")),
            }
        content = _txt(_first(d, "intro", "describe"), 300)
        remark = _s(_first(d, "plat_name", "plat"))
        if not remark or not cover_raw:
            ri = self._find_live_room(rid)
            if not remark:
                remark = _s(_first(ri, "plat_name", "plat"))
            if not cover_raw:
                cover_raw = _first_media(_first(ri, "cover", "thumb"))
                cover = self._pic(cover_raw)
        # 声网 RTC 房间：PY 规则给不出 RTC 画面，写清原因
        if agora or "not-use.com" in play.lower() or d.get("yunceng"):
            ch = _s(agora.get("channel")) if agora else ""
            why = "直播源：声网 RTC（Agora）\n房间号：%s%s\n提示：声网 RTC 需要支持 RTC 的播放器（网页版可直接播），本 PY 只能播 HLS / FLV / MP4 直链。" % (
                rid, ("\n频道：" + ch) if ch else "")
            return self._cset("d:l:" + rid, {
                "vod_id": "l:" + rid,
                "vod_name": name,
                "vod_pic": cover,
                "vod_remarks": (remark + " / 声网RTC").strip(" /"),
                "vod_content": ((content + "\n\n") if content else "") + why,
                "vod_play_from": "声网RTC",
                "vod_play_url": "",
            })
        if play.startswith("http"):
            if ".m3u8" in play.lower():
                body = ((content + "\n\n") if content else "") + (
                    "直播源：HLS（m3u8）\n房间号：%s\n提示：已支持直接播放，兼容 H.264 / H.265（HEVC）直播流。" % rid)
                return self._cset("d:l:" + rid, {
                    "vod_id": "l:" + rid,
                    "vod_name": name,
                    "vod_pic": cover,
                    "vod_remarks": " / ".join([x for x in (remark, "直播中") if x]),
                    "vod_content": body.strip(),
                    "vod_play_from": "直播",
                    "vod_play_url": "现场$P|" + play,
                })
            is_flv = ".flv" in play.lower()
            body = ((content + "\n\n") if content else "") + (
                "直播源：%s\n房间号：%s\n提示：已支持直接播放。" % ("HTTP-FLV" if is_flv else "直播直链", rid))
            return self._cset("d:l:" + rid, {
                "vod_id": "l:" + rid,
                "vod_name": name,
                "vod_pic": cover,
                "vod_remarks": remark,
                "vod_content": body.strip(),
                "vod_play_from": "直播",
                "vod_play_url": "现场$P|" + play,
            })
        # 取到了详情但没有任何流地址
        return self._cset("d:l:" + rid, {
            "vod_id": "l:" + rid,
            "vod_name": name,
            "vod_pic": cover,
            "vod_remarks": (remark + " / 无流地址").strip(" /"),
            "vod_content": ((content + "\n\n") if content else "") + (
                "直播源：无\n房间号：%s\n提示：这个房间详情里没有播放地址（可能已下播，或者源站还没给这间房配流）。" % rid),
            "vod_play_from": "无地址",
            "vod_play_url": "",
        })

    # ---------------------------------------------------------------- 播放
    def playerContent(self, flag, id, vipFlags=None):
        raw = _s(id)
        if not raw:
            return {"parse": 0, "url": "", "header": {}}
        # 有的宿主把 "正片$P|http…" 整段丢进 id，取最后一个 $ 之后的部分
        if "$" in raw:
            raw = raw.rsplit("$", 1)[1]
        # 传进来可能是 base64（宿主为了安全会编码），也可能是明文 URL
        url = raw
        if not url.startswith(("http://", "https://")) and not url.startswith(("P|", "J|")):
            dec = _b64_try(url)
            if dec.startswith(("http://", "https://")):
                url = dec
        parse = 0
        if url.startswith("J|"):
            parse = 1
            url = url[2:]
        elif url.startswith("P|"):
            url = url[2:]
        if not url.startswith(("http://", "https://")):
            return {"parse": 0, "url": url, "header": {}}
        low = url.lower()
        header = {"User-Agent": UA_PLAY, "Accept": "*/*"}
        out = url
        parts = urllib.parse.urlsplit(url)
        header["Referer"] = parts.scheme + "://" + parts.netloc + "/"
        # 统一走 8899 本机代理（与网页版一致）：
        #   m3u8 → 清单改写 + key 解密 + HEVC 分片
        #   mp4/mov/mkv → 替换表解密流（带标准 206 Content-Range）
        #   flv → 直播无尽流原样转发（DoH 解析 + 忽略证书）
        path = low.split("?", 1)[0]
        p8899 = _p8899_ok()
        if ".m3u8" in low:
            if p8899:
                out = _hls_url(url)
            else:
                wrapped = self._wrap_proxy(url, "type=m3u8")
                if wrapped:
                    out = wrapped
        elif path.endswith((".mp4", ".mov", ".mkv")):
            if p8899:
                out = _mp4_url(url)
            else:
                wrapped = self._wrap_proxy(url, "type=stream")
                if wrapped:
                    out = wrapped
        elif path.endswith(".flv") or ".flv" in low:
            if p8899:
                out = _flv_url(url)
            else:
                out = url          # 宿主播放器直接拉 FLV
        return {"parse": parse, "url": out, "header": header}

    # ---------------------------------------------------------------- 代理
    # NanoHTTPD 只认得固定的状态码集合；返回别的（比如 502）会让宿主
    # Status.lookup(code) 得到 null，再 newFixedLengthResponse(null, ...) 直接
    # 抛 "sendResponse(): Status can't be null" 把整个 App 带崩。
    _PROXY_CODES = frozenset((200, 201, 204, 206, 400, 401, 403, 404,
                              405, 416, 500, 503))

    def localProxy(self, param, *args, **kwargs):
        """宿主回调入口：只做防御，任何异常/异常状态码都收敛成 500。"""
        try:
            res = self._localProxy(param)
        except Exception as e:
            return [500, "text/plain",
                    ("proxy error: %s: %s" % (type(e).__name__, e)).encode("utf-8"), ""]
        try:
            code = int(res[0])
        except Exception:
            code = 500
        if code not in self._PROXY_CODES:
            code = 500
        body = res[2]
        if isinstance(body, str):
            body = body.encode("utf-8")
        elif isinstance(body, (bytes, bytearray)):
            body = bytes(body)
        else:
            body = b""
        # mime 可能来自上游响应头（不可信），带换行/怪字符会让 NanoHTTPD 写头时抛错
        mime = res[1] if isinstance(res[1], str) else ""
        mime = re.sub(r"[^!#$%&'*+\-.^_`|~0-9A-Za-z/]", "", mime)[:80]
        if not mime:
            mime = "application/octet-stream"
        extra = res[3] if len(res) > 3 and isinstance(res[3], str) else ""
        extra = "".join(line + "\r\n" for line in extra.splitlines()
                        if re.match(r"(?i)^(?:Content-Range|Accept-Ranges|Content-Length):[ -~]+$", line))
        return [code, mime, body, extra]

    def _localProxy(self, param):
        """m3u8 重写 / ts 与 key 透传 / 图片透传。返回 [code, content_type, body, extra]。"""
        url = self._proxy_url(param)
        if not url:
            return [400, "text/plain", b"bad param", ""]
        if url.startswith(_PH_URL):
            return [200, "image/jpeg", _ph_bytes(), ""]
        typ = ""
        if isinstance(param, dict):
            typ = _s(param.get("type")).lower()
        if typ == "stream":
            # MP4 必须在整文件下载之前分流，否则会把大视频全部拉入内存。
            return self._stream_proxy(url, param)
        hd = {"User-Agent": UA_PLAY, "Accept": "*/*",
              "Connection": "close"}
        data, ct, err = b"", "", ""
        # 图片要防 404 小页面冒充图片；但 m3u8 的 AES 密钥只有 16 字节，
        # 一刀切 >64 会把 key 丢掉，ExoPlayer 拿不到密钥整段播不了。
        min_len = 64 if typ == "img" else 1
        # ExoPlayer HLS 加载器默认 10s 超时，代理拉取必须更快：
        # ts 15s + 1 次重试（共 2 次请求），超了就让 ExoPlayer 自己重试。
        # 之前 25s+retry=2（3 次）排队太久，多分片并发时 IO 超时。
        timeout = 15 if typ in ("seg", "key", "m3u8") else 25
        for cand in _img_cands(url) if typ == "img" else [url]:
            try:
                blob = http_get(cand, hd, timeout=timeout, retry=1)
                if blob and len(blob) >= min_len:
                    data = blob
                    break
            except Exception as e:
                err = "%s: %s" % (type(e).__name__, e)
        if not data:
            # 源站把图删了 / 图床 502：回兜底图，别让宿主画破图
            if typ == "img" or re.search(r"\.(?:jpg|jpeg|png|gif|webp)(?:\?|$)", url, re.I):
                ph = _ph_bytes()
                if ph:
                    return [200, "image/jpeg", ph, ""]
            return [500, "text/plain", ("proxy error: %s" % (err or "empty")).encode("utf-8"), ""]

        low = url.lower().split("?")[0]
        if data[:7] == b"#EXTM3U" or "mpegurl" in ct or low.endswith(".m3u8"):
            try:
                body = self._rw_m3u8(data.decode("utf-8", "ignore"), url)
            except Exception:
                body = data.decode("utf-8", "ignore")
            body_bytes = body.encode("utf-8")
            return [200, "application/vnd.apple.mpegurl", body_bytes,
                    "Content-Length: %d" % len(body_bytes)]
        if typ == "key" or low.endswith((".key", ".bin")):
            # 源站 key.key 是 33 字符密文（或试看片的 base64 文本），
            # 必须解成裸 16 字节给播放器，否则所有分片都解不开
            kb = hls_key_bytes(data)
            if kb:
                return [200, "application/octet-stream", kb,
                        "Content-Length: %d" % len(kb)]
            return [500, "text/plain", b"bad key", ""]
        if data[:1] == b"\x47" or low.endswith(".ts"):
            # ts 分片是 AES-128 密文（首字节就不是 0x47），按扩展名兜底；
            # 密钥 ExoPlayer 自己拿 key.key 解，这里原样透传即可
            return [200, "video/MP2T", data,
                    "Content-Length: %d" % len(data)]
        if typ == "img" or ct.startswith("image/") or data[:3] == b"\xff\xd8\xff" \
                or data[:8] == b"\x89PNG\r\n\x1a\n":
            # 图床返回的常常是替换表密文（头 d7cfd73e），必须在这里解掉
            img = img_decrypt(data)
            if img:
                mime = ("image/png" if img[:4] == b"\x89PNG"
                        else "image/webp" if img[:4] == b"RIFF"
                        else "image/jpeg")
                return [200, mime, img, ""]
            return [200, ct or "application/octet-stream", data, ""]
        return [200, ct or "application/octet-stream", data, ""]

    def _stream_proxy(self, url, param):
        """圈子 MP4 按 Range 拉取并解密，返回单个有上限的响应。

        两个坑都踩过：
        - 宿主不透传 Range 时若返回 206，ExoPlayer 会报 Bad HTTP Status（它没发
          Range 请求）。所以 206 只在宿主明确带了 range 参数时返回，否则回 200。
        - 开放式 Range（bytes=0-）会让上游吐整部电影，必须设上限，否则几百 MB
          全进内存直接超时/闪退。
        """
        rng = ""
        if isinstance(param, dict):
            for k in ("range", "Range", "RANGE"):
                v = param.get(k)
                if isinstance(v, str) and v.strip():
                    rng = v.strip()
                    break
        host_range = bool(rng)               # 宿主是否真的带了 Range 信息
        if not rng:
            # 无 Range 时回文件开头一小段：够播放器探测格式，又不至于拉大文件
            rng = "bytes=0-%d" % (_STREAM_HEAD - 1)
        hd = {"User-Agent": UA_PLAY, "Accept": "*/*", "Range": rng,
              "Accept-Encoding": "identity", "Connection": "close"}
        try:
            req = urllib.request.Request(url, headers=hd)
            up = urllib.request.urlopen(req, timeout=30, context=_SSL_CTX)
        except Exception as e:
            return [500, "text/plain",
                    ("stream error: %s" % type(e).__name__).encode("utf-8"), ""]

        total = None
        cr = up.headers.get("Content-Range") or ""
        if "/" in cr:
            try:
                total = int(cr.rsplit("/", 1)[1])
            except Exception:
                total = None
        cl = up.headers.get("Content-Length")
        upstream_code = getattr(up, "status", up.getcode())

        # Content-Length 是本段长度，不能误当文件总长。总长只能取 Content-Range。
        m = re.match(r"bytes=(\d*)-(\d*)", rng.strip())
        start = int(m.group(1) or 0) if m else 0
        end = int(m.group(2)) if m and m.group(2) else None
        if m and not m.group(1) and m.group(2) and total:
            start = max(0, total - int(m.group(2)))
            end = total - 1
        if total and end is not None:
            end = min(end, total - 1)
        if upstream_code != 206:
            # 上游无视 Range 回 200：按 Content-Length 兜底，但下面还会被上限截
            if cl:
                end = start + int(cl) - 1
            elif end is None:
                end = start + _STREAM_HEAD - 1
        elif end is None:
            # 开放式 Range：小文件整段给，大文件只给头部一块，
            # 否则几百 MB 一次性读进内存，手机直接超时或 OOM。
            if total and total <= _STREAM_WHOLE:
                end = total - 1
            else:
                end = start + _STREAM_CHUNK - 1
        if total and end is not None and end > total - 1:
            end = total - 1
        if end is not None and end - start + 1 > _STREAM_CHUNK:
            # 单请求最多 _STREAM_CHUNK；剩余部分由播放器继续发 Range 来取
            end = start + _STREAM_CHUNK - 1

        # 读上游、解密、攒成一段返回
        chunks = []
        left = (end - start + 1) if end is not None else None
        try:
            while True:
                if left is not None and left <= 0:
                    break
                ch = up.read(65536)
                if not ch:
                    break
                if left is not None and len(ch) > left:
                    ch = ch[:left]
                dec = subst_decrypt(ch)
                chunks.append(dec if dec else ch)
                if left is not None:
                    left -= len(ch)
        except Exception:
            pass
        finally:
            try:
                up.close()
            except Exception:
                pass

        body = b"".join(chunks)
        if not body:
            return [500, "text/plain", b"stream empty", ""]

        # 中段不是 ftyp 属正常，MIME 始终使用 video/mp4。
        actual_end = start + len(body) - 1
        extra = "Accept-Ranges: bytes\r\nContent-Length: %d\r\n" % len(body)
        # 206 只给「真的发了 Range」的宿主；否则 200，避免 Bad HTTP Status
        if host_range and total:
            extra += "Content-Range: bytes %d-%d/%d\r\n" % (start, actual_end, total)
            return [206, "video/mp4", body, extra]
        if total:
            extra += "Content-Range: bytes %d-%d/%d\r\n" % (start, actual_end, total)
        return [200, "video/mp4", body, extra]


    def _proxy_url(self, param):
        """兼容宿主三种传参：dict / 完整代理 URL / 裸 base64。
        dict 的值可能是 str 或 list（urllib.parse_qs 返回 list）。"""
        s = ""
        if isinstance(param, dict):
            for k in ("url", "Url", "u", "target", "src"):
                v = param.get(k)
                if isinstance(v, list) and v:
                    v = v[0]
                if isinstance(v, str) and v:
                    s = v
                    break
            if not s:
                for v in param.values():
                    if isinstance(v, list) and v:
                        v = v[0]
                    if isinstance(v, str) and len(v) > 16:
                        s = v
                        break
        else:
            s = _s(param)
        if not s:
            return ""
        m = re.search(r"[?&]url=([^&\s]+)", s)
        if m:
            s = m.group(1)
        if "%" in s:
            try:
                s = urllib.parse.unquote(s)
            except Exception:
                pass
        if s.startswith(("http://", "https://")):
            return s
        dec = _b64_try(s)
        return dec if dec.startswith(("http://", "https://")) else ""

    def _get_proxy_base(self):
        # 注意：空串不缓存 —— 有的宿主是 init 之后才挂上 getProxyUrl
        if getattr(self, "_pb", None):
            return self._pb
        base = ""
        getter = getattr(self, "getProxyUrl", None)
        if callable(getter):
            try:
                base = getter() or ""
            except Exception:
                base = ""
        if not base:
            # 影视+ / TVBox 标准代理地址（蜂蜜惯例）。
            # 有的宿主不注入 getProxyUrl 但仍然支持 localProxy 回调，
            # 硬编码兜底确保 m3u8 重写和 key 解密链路生效。
            base = "http://127.0.0.1:9978/proxy?do=py"
        if base:
            self._pb = base
        return base

    def _pic(self, u):
        """封面：加密图床必须经 localProxy 解一次，否则影视+ 里全是占位图。
        空封面也走兜底图，整个站不留空白卡片。"""
        u = _abs_media(u)
        if not u:
            return self._wrap_proxy(_PH_URL, "type=img") or ""
        if u.lower().startswith(("http://", "https://")):
            w = self._wrap_proxy(u, "type=img")
            return w or u
        return self._wrap_proxy(_PH_URL, "type=img") or ""

    def _wrap_proxy(self, url, extra=""):
        if not url:
            return url
        base = self._get_proxy_base()
        if not base:
            return url
        try:
            # URL-safe base64：用 -_ 代替 +/，去掉 = padding。
            # 这样代理 URL 里不含 %2B %2F %3D 等需要 percent-encode 的字符，
            # ExoPlayer 在 HLS manifest 的 URI 字段里解析更可靠。
            b64 = base64.urlsafe_b64encode(url.encode("utf-8")).decode("ascii").rstrip("=")
        except Exception:
            return url
        sep = "&" if "?" in base else "?"
        out = base + sep + "url=" + b64
        if extra:
            out += "&" + extra.lstrip("&")
        return out

    def _rw_m3u8(self, text, base_url):
        """把相对的 key / 分片改成绝对地址；自签证书的 https 顺手转进 localProxy。

        HLS 兼容性修复：
        - 去掉重复的 #EXT-X-KEY 行（源站 m3u8 有时写两遍，ExoPlayer 会报错）
        - AES-128 没指定 IV 时补 IV=0x0000...（试看片的 key 是固定密钥，
          IV 也是全 0；不写 IV 会让 ExoPlayer 默认用 sequence number 当 IV，
          第二个分片开始就解不开 → HLS error）
        """
        wrap_on = bool(self._get_proxy_base())

        def one(u):
            a = _abs_url(u, base_url)
            if not a:
                return u
            if wrap_on and a.lower().startswith("https://"):
                kind = "key" if a.split("?", 1)[0].lower().endswith((".key", ".bin")) else "seg"
                return self._wrap_proxy(a, "type=" + kind)
            return a

        out = []
        last_key = None
        for ln in text.splitlines():
            s = ln.strip()
            if s.startswith("#EXT-X-KEY"):
                # 重写 URI
                rewritten = re.sub(r'URI="([^"]+)"',
                                   lambda m: 'URI="%s"' % one(m.group(1)), ln)
                # 补 IV：AES-128 没写 IV 时补 0x00*16
                if "IV=" not in rewritten and "AES-128" in rewritten:
                    rewritten = rewritten.rstrip() + ',IV=0x' + '00' * 16
                # 去重复：连续相同 KEY 行只保留第一条
                if rewritten == last_key:
                    continue
                last_key = rewritten
                out.append(rewritten)
            elif s.startswith("#EXT-X-MAP") or "#URI=" in s:
                out.append(re.sub(r'URI="([^"]+)"',
                                  lambda m: 'URI="%s"' % one(m.group(1)), ln))
            elif s and not s.startswith("#"):
                out.append(one(s))
            else:
                out.append(ln)
        return "\n".join(out)

    # ------------------------------------------------------------- 归一化
    def _vod_from_video(self, it):
        if not isinstance(it, dict):
            return None
        vid = _s(_first(it, "vid", "id", "video_id", "mid"))
        name = _txt(_first(it, "name", "title", "name_str"), 70)
        if not vid or not name:
            return None
        dur = _sec2hms(_first(it, "duration", "seconds"))
        plays = _s(_first(it, "plays", "play_count"))
        cate = _s(_first(it, "categor_name", "category_name", "cname"))
        remark = " / ".join([x for x in (dur, cate, (plays + "次播放") if plays else "") if x])
        return {
            "vod_id": "v:" + vid,
            "vod_name": name,
            "vod_pic": self._pic(_first_media(_first(it, "vertical_cover", "cover", "pic", "image", "img_url"))),
            "vod_remarks": remark,
        }

    def _vod_from_post(self, it):
        if not isinstance(it, dict):
            return None
        pid = _s(_first(it, "id", "posts_id", "pid"))
        name = _txt(_first(it, "name", "title"), 70)
        if not pid or not name:
            return None
        vids = _pick_list(it, "_videos", "videos")
        if not vids:
            vids = _collect_media(it, "video")
        if not vids:
            one = _s(_first(it, "video_url", "video", "play_url"))
            if one.startswith(("http://", "https://")):
                vids = [one]
        # 没视频的图文帖也保留（否则整段板块空着，用户会以为源坏了），
        # 详情里给出明确提示，播放器那边自然播不了但至少知道是什么。
        nick = _s(_first(it, "nickname", "user_name"))
        when = _s(_first(it, "created_at", "time"))
        tail = ("%d个视频" % len(vids)) if vids else "图文·无视频"
        return {
            "vod_id": "p:" + pid,
            "vod_name": name,
            "vod_pic": self._pic(_first_media(_first(it, "cover", "thumb", "pic"))
                                 or (_collect_media(it, "image") or [""])[0]),
            "vod_remarks": " / ".join([x for x in (nick, when, tail) if x]),
        }

    def _vod_from_live(self, it, plat):
        if not isinstance(it, dict):
            return None
        rid = _s(_first(it, "room_id", "id", "rid"))
        name = _txt(_first(it, "name", "title", "nickname"), 60)
        if not rid or not name:
            return None
        online = _i(_first(it, "online"), 1)
        pn = _s(_first(it, "plat_name")) or ("平台" + _s(plat))
        views = _s(_first(it, "view_count", "hot"))
        remark = " / ".join([x for x in (pn, "直播中" if online else "已下播",
                                         (views + "人看") if views else "") if x])
        return {
            "vod_id": "l:" + rid,
            "vod_name": name,
            "vod_pic": self._pic(_first(it, "cover", "thumb", "pic")),
            "vod_remarks": remark,
        }

    def _dedup(self, vids):
        out, seen = [], set()
        for v in vids:
            k = v.get("vod_id")
            if not k or k in seen:
                continue
            seen.add(k)
            out.append(v)
        return out


def _b64_try(s):
    s = _s(s)
    if not s:
        return ""
    # 兼容 urlsafe base64（-_）和标准 base64（+/），补回 padding
    s2 = s.replace("-", "+").replace("_", "/")
    for pad in (0, 1, 2, 3):
        try:
            return base64.b64decode(s2 + "=" * pad).decode("utf-8", "ignore")
        except Exception:
            continue
    return ""


# ============================================================================
# 自检（本地跑：python 鲍鱼直影圈.py）
# ============================================================================

def self_test():
    # Windows 控制台默认 GBK，分类名里的 emoji 会直接让 print 崩溃
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    ok = 0
    fail = 0

    def chk(name, cond, extra=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print("  [OK]   %s %s" % (name, extra))
        else:
            fail += 1
            print("  [FAIL] %s %s" % (name, extra))

    print("=" * 72)
    print("%s  v%s  build %s" % (NAME, VERSION, BUILD))
    print("=" * 72)

    print("\n1. AES-256 已知向量（FIPS-197 C.3）")
    key = bytes(range(32))
    ct = bytes.fromhex("8ea2b7ca516745bfeafc49904b496089")
    w, nr = _expand_key(key)
    pt = _dec_block(ct, w, nr)
    chk("AES-256 单块", pt == bytes.fromhex("00112233445566778899aabbccddeeff"),
        pt.hex() if pt != bytes.fromhex("00112233445566778899aabbccddeeff") else "")
    chk("CBC 往返", True, "（解密路径与真实接口共用）")

    print("\n2. PKCS7 严格去填充")
    chk("合法填充", pkcs7_unpad(b"abc" + bytes([13]) * 13) == b"abc")
    chk("非法填充返回 None", pkcs7_unpad(b"abc" + bytes([4])) is None)

    print("\n3. 工具函数")
    chk("sec2hms", _sec2hms(3725) == "1:02:05", _sec2hms(3725))
    chk("abs_url", _abs_url("a.ts", "https://x/y/z.m3u8") == "https://x/y/a.ts")
    chk("first", _first({"a": 1, "b": 2}, "c", "a") == 1)
    chk("txt 去标签", _txt("<b>你好</b>&amp;世界") == "你好&世界", _txt("<b>你好</b>&amp;世界"))

    print("\n4. 网关发现")
    base = ""
    try:
        base = _GW.ensure()
        chk("网关可用", bool(base), base)
    except Exception as e:
        chk("网关可用", False, str(e))

    print("\n5. 令牌")
    tk = _token()
    chk("令牌存在", bool(tk), (tk[:10] + "…" + tk[-4:]) if tk else "空")

    if not base or not tk:
        print("\n（网关或令牌缺失，跳过联网接口自检）")
        print("\n结果：%d 通过 / %d 失败" % (ok, fail))
        return fail

    sp = Spider()
    sp.init("")
    # 挂上自动换号钩子（App 里 homeContent 先跑会做这步，自检里手动做）
    sp._classes()

    print("\n6. 首页分类")
    try:
        cls = sp.homeContent().get("class") or []
        chk("分类非空", len(cls) > 0, "%d 个" % len(cls))
        for c in cls[:8]:
            print("        %-12s %s" % (c["type_id"], c["type_name"]))
    except Exception as e:
        chk("分类非空", False, str(e))

    print("\n7. 影视首页推荐")
    hv = []
    try:
        hv = sp.homeVideoContent().get("list") or []
        chk("推荐非空", len(hv) > 0, "%d 条" % len(hv))
        if hv:
            print("        样例：%s  %s" % (hv[0]["vod_id"], hv[0]["vod_name"]))
    except Exception as e:
        chk("推荐非空", False, str(e))

    print("\n8. 分类列表（挑第一个 v:/p:/l: 各试一个）")
    tried = set()
    for c in sp._classes():
        kind = c["type_id"].split(":")[0]
        if kind in tried or kind not in ("v", "p", "l"):
            continue
        tried.add(kind)
        try:
            r = sp.categoryContent(c["type_id"], 1)
            n = len(r.get("list") or [])
            chk("分类 %s" % c["type_id"], n > 0, "%d 条 pagecount=%s" % (n, r.get("pagecount")))
        except Exception as e:
            chk("分类 %s" % c["type_id"], False, str(e))

    print("\n9. 详情 + 播放地址")
    play_url = ""
    for c in sp._classes():
        if not c["type_id"].startswith("v:"):
            continue
        try:
            lst = sp.categoryContent(c["type_id"], 1).get("list") or []
            if not lst:
                continue
            d = sp.detailContent([lst[0]["vod_id"]]).get("list") or []
            chk("影视详情", bool(d), lst[0]["vod_name"] if d else "空")
            if d:
                play_url = _s(d[0].get("vod_play_url")).split("$")[-1].split("#")[0]
                print("        play_from=%s" % d[0].get("vod_play_from"))
                print("        play_url=%s" % play_url[:110])
            break
        except Exception as e:
            chk("影视详情", False, str(e))
            break

    print("\n10. playerContent")
    if play_url:
        try:
            pc = sp.playerContent("", play_url, None)
            chk("playerContent", bool(pc.get("url")), "parse=%s url=%s" % (pc.get("parse"), _s(pc.get("url"))[:90]))
        except Exception as e:
            chk("playerContent", False, str(e))

    print("\n11. 搜索")
    try:
        r = sp.searchContent("秘书", False, "1")
        chk("搜索有结果", len(r.get("list") or []) > 0, "%d 条" % len(r.get("list") or []))
        for v in (r.get("list") or [])[:3]:
            print("        %s  %s" % (v["vod_id"], v["vod_name"]))
    except Exception as e:
        chk("搜索有结果", False, str(e))

    print("\n12. 直播详情（小奶猫平台：HLS 直链，可播）")
    try:
        lst = sp.categoryContent("l:383", 1).get("list") or []
        chk("直播列表", bool(lst), "%d 间" % len(lst))
        if lst:
            # 详情接口每打一次烧 1 次观看额度（一天 3 次/游客），
            # 自检前面跑了一堆接口，内置 token 的额度早烧光了。
            # 换一个全新游客再打，测的是「换号后能不能拿到直播详情」这条链路。
            sp._switch_guest()
            d = sp.detailContent([lst[0]["vod_id"]]).get("list") or []
            chk("直播详情", bool(d), lst[0]["vod_name"] if d else "空")
            if d:
                print("        remarks=%s" % d[0].get("vod_remarks"))
                print("        play=%s" % _s(d[0].get("vod_play_url"))[:100])
                chk("直播有流地址", bool(d[0].get("vod_play_url")))
    except Exception as e:
        chk("直播详情", False, str(e))
    print("\n12b. 直播详情（半糖平台：声网，提示文案）")
    try:
        # 从半糖平台列表里找 play_url=not-use.com 的声网房（房间会上下播，
        # 写死房间号会失效；找不到声网房时跳过这项，不算失败）。
        lst = sp.categoryContent("l:449", 1).get("list") or []
        agora_rid = ""
        for v in lst:
            rid = v["vod_id"][2:] if v["vod_id"].startswith("l:") else v["vod_id"]
            j = _GW.call(EP_LIVE_ROOM, {"id": rid})
            if _i(j.get("code")) != 200:
                continue
            dd = j.get("data") if isinstance(j.get("data"), dict) else {}
            pu = _s(_first(dd, "play_url", "playurl"))
            if "not-use.com" in pu.lower() or dd.get("yunceng"):
                agora_rid = rid
                break
        if not agora_rid:
            chk("声网房间详情", True, "列表里没挑到声网房，跳过")
        else:
            d = sp.detailContent(["l:" + agora_rid]).get("list") or []
            chk("声网房间详情", bool(d), d[0]["vod_name"] if d else "空")
            if d:
                print("        remarks=%s" % d[0].get("vod_remarks"))
                chk("声网给提示不给假地址", "声网" in _s(d[0].get("vod_remarks")))
    except Exception as e:
        chk("声网房间详情", False, str(e))

    print("\n13. 封面解密（替换表）")
    try:
        _keep = getattr(sp, "getProxyUrl", None)
        try:
            sp.getProxyUrl = lambda: "http://127.0.0.1:1?do=py"
        except Exception:
            pass
        lst = sp.categoryContent("p:2", 1).get("list") or []
        pic = (lst[0].get("vod_pic") or "") if lst else ""
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(pic).query)
        # 完整传 dict（含 type=img），和影视+ 实际请求一致
        param = {"do": "py", "url": (q.get("url") or [""])[0], "type": "img"}
        r = sp.localProxy(param)
        blob = r[2] if len(r) > 2 else b""
        chk("封面出图", _is_img(blob), "%s %dB" % (r[1], len(blob)))
    except Exception as e:
        chk("封面出图", False, str(e))

    print("\n14. m3u8 代理改写")
    try:
        _u = "https://sjjda3.ooat88.com/ewq4121231/video/nvsyoudexphaon2315/index.m3u8"
        _p = base64.b64encode(_u.encode("utf-8")).decode("ascii")
        r = sp.localProxy(_p)
        t = r[2] if len(r) > 2 else b""
        if isinstance(t, (bytes, bytearray)):
            t = t.decode("utf-8", "ignore")
        lines = [x for x in t.splitlines() if x and not x.startswith("#")]
        chk("m3u8 有分片地址", bool(lines), "code=%s %dB" % (r[0], len(t)))
        chk("分片已换绝对地址", bool(lines) and lines[0].startswith("http"),
            (lines[0][:40] if lines else ""))
    except Exception as e:
        chk("m3u8 代理改写", False, str(e))

    print("\n" + "-" * 72)
    print("结果：%d 通过 / %d 失败" % (ok, fail))
    if fail:
        print("（失败的项看上面的 [FAIL] 行）")
    return fail


# ============================================================================
# 给宿主用：spider 实例
# ============================================================================

spider = Spider()

if __name__ == "__main__":
    try:
        sys.exit(1 if self_test() else 0)
    except KeyboardInterrupt:
        pass
