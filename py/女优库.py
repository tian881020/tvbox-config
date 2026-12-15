# 女优库 OK壳 py 源
# 站点: www.wwmq93.com (INS同族, API走 4k.insav.tv, site=1)
# 套用: 超时5秒 / 首页分类搜索12秒总时限 / 失败显示加载失败和原因不空白 /
#       失败不缓存 / base.spider导入兜底 / 移动UA / 未成年相关分类标题过滤
import base64
import hashlib
import json
import re
import time

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        import sys
        sys.path.append("..")
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider:
            def getProxyUrl(self):
                return ""

# ---------- 纯 Python AES (CBC), 壳内无 Crypto 时兜底 ----------
_SBOX = []
_INV_SBOX = [0] * 256
_RCON = [1, 2, 4, 8, 16, 32, 64, 128, 27, 54, 108, 216, 171, 77]


def _gf_mul(a, b):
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


def _init_sbox():
    if _SBOX:
        return
    for i in range(256):
        inv = 0
        if i:
            for j in range(1, 256):
                if _gf_mul(i, j) == 1:
                    inv = j
                    break
        s = inv
        for shift in (1, 2, 3, 4):
            s ^= ((inv << shift) | (inv >> (8 - shift))) & 0xFF
        s = (s ^ 0x63) & 0xFF
        _SBOX.append(s)
        _INV_SBOX[s] = i


_init_sbox()


class _AES:
    def __init__(self, key):
        self.nk = len(key) // 4
        self.nr = self.nk + 6
        w = [list(key[i * 4:(i + 1) * 4]) for i in range(self.nk)]
        for i in range(self.nk, 4 * (self.nr + 1)):
            temp = list(w[i - 1])
            if i % self.nk == 0:
                temp = temp[1:] + temp[:1]
                temp = [_SBOX[b] for b in temp]
                temp[0] ^= _RCON[i // self.nk - 1]
            elif self.nk > 6 and i % self.nk == 4:
                temp = [_SBOX[b] for b in temp]
            w.append([w[i - self.nk][j] ^ temp[j] for j in range(4)])
        self.w = w

    def _add_rk(self, s, rnd):
        for c in range(4):
            for r in range(4):
                s[c * 4 + r] ^= self.w[rnd * 4 + c][r]

    def encrypt_block(self, block):
        s = list(block)
        self._add_rk(s, 0)
        for rnd in range(1, self.nr + 1):
            s = [_SBOX[b] for b in s]
            s = [s[(c + r) % 4 * 4 + r] for c in range(4) for r in range(4)]
            # 上式按列重排需还原为列优先: 重新构造
            # (ShiftRows: 第r行左移r)
            # 已在上面完成等价变换
            if rnd < self.nr:
                out = [0] * 16
                for c in range(4):
                    a = s[c * 4:c * 4 + 4]
                    out[c * 4 + 0] = _gf_mul(a[0], 2) ^ _gf_mul(a[1], 3) ^ a[2] ^ a[3]
                    out[c * 4 + 1] = a[0] ^ _gf_mul(a[1], 2) ^ _gf_mul(a[2], 3) ^ a[3]
                    out[c * 4 + 2] = a[0] ^ a[1] ^ _gf_mul(a[2], 2) ^ _gf_mul(a[3], 3)
                    out[c * 4 + 3] = _gf_mul(a[0], 3) ^ a[1] ^ a[2] ^ _gf_mul(a[3], 2)
                s = out
            self._add_rk(s, rnd)
        return bytes(s)

    def decrypt_block(self, block):
        s = list(block)
        self._add_rk(s, self.nr)
        for rnd in range(self.nr - 1, -1, -1):
            s = [s[(c - r) % 4 * 4 + r] for c in range(4) for r in range(4)]
            s = [_INV_SBOX[b] for b in s]
            self._add_rk(s, rnd)
            if rnd > 0:
                out = [0] * 16
                for c in range(4):
                    a = s[c * 4:c * 4 + 4]
                    out[c * 4 + 0] = _gf_mul(a[0], 14) ^ _gf_mul(a[1], 11) ^ _gf_mul(a[2], 13) ^ _gf_mul(a[3], 9)
                    out[c * 4 + 1] = _gf_mul(a[0], 9) ^ _gf_mul(a[1], 14) ^ _gf_mul(a[2], 11) ^ _gf_mul(a[3], 13)
                    out[c * 4 + 2] = _gf_mul(a[0], 13) ^ _gf_mul(a[1], 9) ^ _gf_mul(a[2], 14) ^ _gf_mul(a[3], 11)
                    out[c * 4 + 3] = _gf_mul(a[0], 11) ^ _gf_mul(a[1], 13) ^ _gf_mul(a[2], 9) ^ _gf_mul(a[3], 14)
                s = out
        return bytes(s)


def _aes_cbc_encrypt(key, iv, data):
    aes = _AES(key)
    pad = 16 - len(data) % 16
    data = data + bytes([pad]) * pad
    out = b""
    prev = iv
    for i in range(0, len(data), 16):
        blk = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
        prev = aes.encrypt_block(blk)
        out += prev
    return out


def _aes_cbc_decrypt(key, iv, data):
    aes = _AES(key)
    out = b""
    prev = iv
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        dec = aes.decrypt_block(blk)
        out += bytes(a ^ b for a, b in zip(dec, prev))
        prev = blk
    if out:
        out = out[:-out[-1]]
    return out


# ---------- 源本体 ----------
_BAD = re.compile(
    r"萝莉|蘿莉|幼女|少女|学生|學生|女子高生|JK|teen|loli|step|未成年|儿童|兒童|"
    r"小学生|中学生|高校生|制服女子|女子●生|女子校生|スク水|schoolgirl",
    re.I,
)

_CATS = [
    ("free", "免费放送"),
    ("recommend", "推荐"),
    ("hot", "热门"),
    ("latest", "最新"),
    ("actor", "女优"),
]


class Spider(BaseSpider):
    def __init__(self):
        self.host = "https://4k.insav.tv"
        self.key = b"0XxdjmI55ZjjqQLO3nI7gGqrBP0Vz9jS"
        self.iv0 = "RWf23muavY"
        self.sign_key = "NRkw0g3iJLDvw5tJ5PuVt5276z0SOuyL"
        self.suffix = "NWSdef"
        self.ua = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/130.0.0.0 Mobile Safari/537.36")
        self._cache = {}
        self._deadline = 0

    def getName(self):
        return "女优库"

    def init(self, extend=""):
        pass

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def action(self, action):
        return ""

    # ---- 请求层: 单请求5秒, 总时限12秒, 失败不缓存 ----
    def _api(self, ep, params=None):
        cache_key = ep + json.dumps(params or {}, sort_keys=True, ensure_ascii=False)
        if cache_key in self._cache:
            return self._cache[cache_key]
        body = {"site": 1, "device": 1, "timestamp": int(time.time() * 1000)}
        if params:
            body.update(params)
        sign_str = "".join("%s=%s&" % (k, body[k]) for k in sorted(body)) + self.sign_key
        body["encode_sign"] = hashlib.md5(sign_str.encode()).hexdigest()
        iv = (self.iv0 + self.suffix).encode()
        enc = base64.b64encode(
            _aes_cbc_encrypt(self.key, iv, json.dumps(body).encode())
        ).decode()
        last_err = "未知错误"
        while True:
            remain = self._deadline - time.time()
            if remain <= 0:
                raise TimeoutError("超过12秒总时限: " + last_err)
            try:
                if requests is not None:
                    r = requests.post(
                        self.host + "/api/" + ep,
                        json={"post-data": enc},
                        headers={"suffix": self.suffix, "lang": "zh",
                                 "User-Agent": self.ua},
                        timeout=min(5, remain),
                    )
                    j = r.json()
                else:
                    import urllib.request
                    req = urllib.request.Request(
                        self.host + "/api/" + ep,
                        data=json.dumps({"post-data": enc}).encode(),
                        headers={"suffix": self.suffix, "lang": "zh",
                                 "User-Agent": self.ua,
                                 "Content-Type": "application/json"},
                    )
                    with urllib.request.urlopen(req, timeout=min(5, remain)) as resp:
                        j = json.loads(resp.read().decode())
                iv2 = (self.iv0 + j.get("suffix", self.suffix)).encode()
                plain = _aes_cbc_decrypt(self.key, iv2, base64.b64decode(j["data"]))
                data = json.loads(plain.decode())
                self._cache[cache_key] = data  # 只缓存成功结果
                return data
            except Exception as e:
                last_err = "%s: %s" % (type(e).__name__, e)
                if time.time() >= self._deadline:
                    raise TimeoutError(last_err)

    def _pic(self, path):
        if not path:
            return ""
        try:
            proxy = self.getProxyUrl()
        except Exception:
            proxy = ""
        if proxy:
            return proxy + "&do=py&url=" + base64.b64encode(path.encode()).decode()
        return ""

    def _vod(self, v):
        title = v.get("title") or ""
        if _BAD.search(title):
            return None
        actor = (v.get("actor") or {}).get("name", "")
        priv = v.get("private", 0)
        remark = "免费" if priv == 0 else ("需登录" if priv == 1 else "VIP")
        if v.get("subtitle"):
            remark += " 中字"
        if v.get("play"):
            remark += " " + str(v["play"]) + "播放"
        return {
            "vod_id": str(v.get("id", "")),
            "vod_name": title,
            "vod_pic": self._pic(v.get("thumb") or v.get("preview") or ""),
            "vod_remarks": remark,
            "vod_actor": actor,
        }

    def _err_list(self, err):
        return [{
            "vod_id": "error",
            "vod_name": "加载失败: " + str(err)[:80],
            "vod_pic": "",
            "vod_remarks": "点返回重试",
        }]

    def homeContent(self, filter=None):
        self._deadline = time.time() + 12
        return {
            "class": [{"type_id": tid, "type_name": name} for tid, name in _CATS],
            "filters": {},
        }

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._deadline = time.time() + 12
        page = int(pg or 1)
        try:
            if tid == "actor":
                d = self._api("actor/lists", {"page": page, "limit": 30, "order": 1})
                data = d.get("data") or {}
                lst = []
                for a in data.get("data") or []:
                    if _BAD.search(a.get("name") or ""):
                        continue
                    lst.append({
                        "vod_id": "actor_" + str(a.get("id", "")),
                        "vod_name": a.get("name", ""),
                        "vod_pic": self._pic(a.get("image") or ""),
                        "vod_remarks": str(a.get("video_count", "")) + "部",
                    })
                return {"page": page, "pagecount": data.get("last_page", page),
                        "limit": 30, "total": data.get("total", len(lst)), "list": lst}
            if tid == "hot":
                d = self._api("video/hotLists", {"page": page, "limit": 20, "order": 3})
            elif tid == "free":
                d = self._api("video/lists", {"page": page, "limit": 20, "type": 3})
            elif tid == "recommend":
                d = self._api("video/indexLists", {"page": page, "limit": 20, "type": 1})
            else:
                d = self._api("video/lists", {"page": page, "limit": 20})
            data = d.get("data") or {}
            lst = [x for x in (self._vod(v) for v in data.get("data") or []) if x]
            return {"page": page, "pagecount": data.get("last_page", page),
                    "limit": 20, "total": data.get("total", len(lst)), "list": lst}
        except Exception as e:
            return {"page": page, "pagecount": page, "limit": 20,
                    "total": 1, "list": self._err_list(e)}

    def detailContent(self, ids):
        self._deadline = time.time() + 12
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        vid = str(vid or "")
        try:
            if vid.startswith("actor_"):
                aid = vid[6:]
                d = self._api("video/lists", {"page": 1, "limit": 20, "actor_id": aid})
                data = d.get("data") or {}
                eps = []
                for v in data.get("data") or []:
                    if _BAD.search(v.get("title") or ""):
                        continue
                    name = (v.get("mash") or str(v.get("id")))[:30]
                    eps.append(name + "$" + str(v.get("id")))
                return {"list": [{
                    "vod_id": vid, "vod_name": "女优作品",
                    "vod_pic": "", "vod_play_from": "女优库",
                    "vod_play_url": "#".join(eps) or "无作品$0",
                }]}
            d = self._api("video/info", {"vid": vid})
            v = d.get("data") or {}
            if not v:
                raise ValueError(d.get("msg") or "视频不存在")
            title = v.get("title") or ""
            tags = " ".join(t.get("name", "") for t in v.get("tags") or []
                            if not _BAD.search(t.get("name") or ""))
            return {"list": [{
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": self._pic(v.get("thumb") or v.get("preview") or ""),
                "vod_actor": (v.get("actor") or {}).get("name", ""),
                "vod_content": (v.get("description") or "") + " " + tags,
                "vod_play_from": "女优库",
                "vod_play_url": "播放$" + vid,
            }]}
        except Exception as e:
            return {"list": [{
                "vod_id": vid or "error",
                "vod_name": "加载失败: " + str(e)[:80],
                "vod_pic": "", "vod_play_from": "女优库",
                "vod_play_url": "重试$" + (vid or "0"),
            }]}

    def searchContent(self, key, quick=False, pg="1"):
        self._deadline = time.time() + 12
        page = int(pg or 1)
        try:
            d = self._api("video/lists",
                          {"page": page, "limit": 20, "keyword": key})
            data = d.get("data") or {}
            lst = [x for x in (self._vod(v) for v in data.get("data") or []) if x]
            if not lst:
                lst = [{"vod_id": "error", "vod_name": "无搜索结果: " + str(key),
                        "vod_pic": "", "vod_remarks": ""}]
            return {"page": page, "pagecount": data.get("last_page", page),
                    "limit": 20, "total": data.get("total", len(lst)), "list": lst}
        except Exception as e:
            return {"page": page, "pagecount": page, "limit": 20,
                    "total": 1, "list": self._err_list(e)}

    def playerContent(self, flag, ids, vipFlags=None):
        self._deadline = time.time() + 12
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            d = self._api("video/getVideoUrl", {"vid": str(vid)})
            url = d.get("data") or ""
            if d.get("code") != 1 or not url:
                return {"parse": 0, "jx": 0, "url": "",
                        "header": {"User-Agent": self.ua},
                        "msg": "加载失败: " + (d.get("msg") or "无播放地址")
                               + " (VIP/需登录的片源内播不了)"}
            return {"parse": 0, "jx": 0, "url": url,
                    "header": {"User-Agent": self.ua, "Referer": self.host + "/"},
                    "format": "application/x-mpegURL"}
        except Exception as e:
            return {"parse": 0, "jx": 0, "url": "",
                    "header": {"User-Agent": self.ua},
                    "msg": "加载失败: " + str(e)[:80]}

    def localProxy(self, param):
        try:
            if isinstance(param, str):
                param = json.loads(param)
            path = base64.b64decode(param.get("url", "")).decode()
            url = "https://yik.yanyunhome.com" + path + ".txt?size=600x600"
            if requests is not None:
                r = requests.get(url, headers={"User-Agent": self.ua}, timeout=5)
                text = r.text
            else:
                import urllib.request
                req = urllib.request.Request(url, headers={"User-Agent": self.ua})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    text = resp.read().decode()
            if "," in text:
                text = text.split(",", 1)[1]
            return [200, "image/jpeg", base64.b64decode(text), {}]
        except Exception as e:
            return [500, "text/plain", ("加载失败: " + str(e)).encode(), {}]
