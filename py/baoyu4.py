# coding=utf-8
# //@name:鲍鱼盒子
# //@version:1.5-key
# 优化: 原线key.key解密(localProxy改写m3u8/key/分片)排第一, 采集补线兜底; 详情硬截止2.7s, 快照秒开, 强过滤
# 修复: init不联网(懒登录), 首页快照秒开带列表, 单请求5s, gzip, 失败显示原因, 栏目去重, 强过滤
# //@desc: HLS AES-128, key.key为33字符变换密文, 经localProxy解成16字节裸密钥给播放器。个人研究用。

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider:
        def getName(self): return ""
        def init(self, extend=""): pass
        def homeContent(self, filter=None): return {}
        def homeVideoContent(self): return {}
        def categoryContent(self, tid, pg, filter=None, extend=None): return {}
        def detailContent(self, ids): return {}
        def searchContent(self, key, quick=False, pg="1"): return {}
        def playerContent(self, flag, id, vipFlags=None): return {}
        def localProxy(self, param): return [404, "text/plain", ""]
        def getDependence(self): return ""
        def isVideoFormat(self, url): return False
        def manualVideoCheck(self): return False


import re
import time
import json
import ssl
import uuid
import base64
import hashlib
import http.cookiejar
import urllib.request
import urllib.parse
import zlib
import gzip
import threading

_SKIP = ("萝莉","幼女","小学生","儿童","未成年","幼幼","女童","小孩","幼齿","偷拍","偷窥","暗藏","摄像头","针孔","高中","初中","女生宿舍","女宿舍","寝室","宿舍卫生间","卫生间偷","厕所偷","更衣室偷","洗澡偷","乱伦","强奸","侵犯","童颜","少女","嫩妹","学生妹","teen","student","step","loli","schoolgirl","voyeur")
_SNAP="eNqlWFlv49YV/iuBgb5FMVeR1NsgQIG0SNGHYPpQBIXWqdtxPLDdJkEwgChZsiRrseVFkq3xLi+S99HY2vXQf1LyXpJP8xdyLukMWl8yyGiAC1sizyHPd5bvnKOfpsIvgwsLU4HP/vrT1OKPr6J/m4nAl6n5aHjq88+cK98FZ6PkGi6emYXVqdeff/Z/omEfxzC/WZinJNHOUO+dmstNvFKg5QVKfuH74AsvaZGSNnbauHyJrnbRcJOWZxVKwer1zdu0PthHzbKL+TKNdLeO0n1PBfoNuLpnnPe8FATal+j43BgVPRVYSsGs1/FB0lOBo710N9I7dTS81TvbLgq0W599ZWz0zfYZOtxFg56LioufcltWte0iSnsIDeJonLQuBl4QRJeEe1NCq6cuoi7uGT/ow33PZ7u4J98yMk1wD0qWaAU/rfDNX549dxGkk9l4uwVIn7+ce+Ei7pLNmVt04hlYv5/2yv25Ptj2VJDoN2wvo6t7VCjqPZew+umwmoksHM830MH9+qs/feUlLrnENXsEx1OBjm5wwUWMDlEwQsvNznwXif5AJ7tLLH2sC+k9e+7z4j3JTRjd7QD74cq+sa/SKvKvqNSzriqKm8qz53rnEm8to8sK6rqRoN9N6/dfci7hdMVsHdZRfIAab4HZ8DsVLbtlDuumafRLKNXBgxbe6NLR+D66sEjnw8UpkKFLQHi3LmQLewZF5D017H+ebUb4dT2UPcXJlIue7KVn9deM2hAdn+JMlXbEYnR+cSY4/yOlrXeyRs+F9HyCizMcYU9nsLKnRqVh7Z17vUv0e+k5nd1Lz897vs/2iYfebHhudoYeTlDuDNLIjc1dPOEIe3qCUzw1bE94vGt2YS48E3xJ69Yz6HLVBUhwMfpiziWqKJM2bvsuz18MztMJtHFvVuiuNPtqfi428zJKy2fWjO2lqdffwo2XM1Bg9uj377nIoyLLsYzdeMilDxY13qKrY1RaAVUcPzVqW6gx/EXoFYQDZP6+uPhqITA9/eN30r9++GJuLrgoy19AsKZnZl9McwzH+hjWx7HTLOsTJB/j9/kZRo4pfJAJsYz8xT9evfjlgfPR2eD8P8lQOiUyAf6Rh/7HREaW5Kcmmsk8Ku2g3p6RPTc2HsBWK1W20lm0Wnw/yOPsCC5CTzNWEqh7Z+R3cKlMri+VjFwX15voZmiOd+GW3jk2EleTYGN4go1lgIl8YizG8mLQr8TEEOuBTeADgvQUmyTzLAUts2t2M2ZcRZ0M9FrjvG2OqyjeM3st/GYVHTdxsmuoLYCDbkr44QEOUhvkbmYM05neyZm3Tb37ljATkPTWDa6twAd9UDWLLXSVhfOReBkfIOW4aZbzCQKQDeANKdFwSJb8MUXxwMsJAeAKGi9DZVtqAwoGpTLGxp6xs4Yy9wBN7yyj+pGZS5AUHMeBX81EGt0swS2jdwIhw7sqWlcdXKhQwXvb8BAjk8brhU9Ax/sY6RGdGAoLfn/IK1P5gKhQmcoL0lN00O7N7DXOZ/HaOQSUQBts42wc5+LwFakP0HKsgxG6OtR7LVSq4HoB5Q5Q6sw4W3G2GVCBfqF33pjXtzi5htt9o76ndwrWRg3ESNyLZ/iu67yCJPl12RrVUOlI7x1Di7E6B+ihDfLmiQoq5nj5o/0DPmGkaZb3CRykPfiHEZgQFwrJYljyij4TgD3iqX9YmeYa9cFoNqAS0UkGtyt4dIALh+bBEfjBToM35mHdam7DXVQ/Q+q21bg0D1sAlnzt5cxRF5c3jWTCkSQeKzaABFCqAclgFrIkYYrnqNFFjXvIEPPK/ryadNwykStEUvgcFIJMXMEKMsNI/ijHe7kCCp9KFYXOFKtVhckNMhrqAF2NzUwBFVrw2aq08XYFWB+vLcFGgo7b3/wZXb8BhoaeqXea6KQLwMB31kkNjoMTrsMx7rKodT4RSHaaUUg9EJDRWCgaFAVe4CMRD5D+AMs8xSgrFLeh9R4wE67vWZtjY6djbNQJS9kAUCkPhI02m3BI5Ps3gBRoG1XbfsXJZpLc+WMYOMkzbtWPx+X3cco0UDYwOKsQXIrIsDG/LITDHrjYAAdHoaFRNGYenKHTVaArYGVIWKBtvROHXZ5UHiTsegHd3KLSmlEp404K187I15URGmxCi8bv2hBOuAjEZjeluN5ZAeZAjcpjLu+0rYN7M3dr5q4fczydAjokCQPz98SOYGUfbwdYEWJSNCyHRS86F1iXgpZlqjGzEgOxNVNjc6UEx4mwuZr/EGRC2b0yBNahMxJTIPf7I/MohbMrOL+Mrrt4qwtboBUfELFSDnCj1Q4ktpnZQAO7B6yTJCfZkWqQsT1149yy+kvGen1yf0DOM6Ljj4jACpIseba3gABHpjxC1zVK12AXw42BdbyKiikyXBU3HeJ3WjSqVuHAoIWX9ki7u9kw22ewH1iHacgoOBPhkUlD4wWfaMdXZiMxThEjPOfV0BSX0UvwU/FFmaoB2VfOW5WeWa+TZL8dGP0aaVFQvqtd46rlFPFj/tp56gjj/QfSpOt7+KEFJTIRLGaaBeZVfABOjEYjIdYvc2xEEjzrl4Uj08BoarLXl2fPnW3O54SDRGfcsuJlKGEzqZpjMnZBI4VGZGRucbYAyPXeBmzCMCGb10uTQ+JEmEFsSMFQhGMUKcR4ZZ4U4HkKkKhQk0cGukBPH+4TTlruGac2mtKKQ0u4cg+NBaJj7TQh14xiVh+u6/0+yOO1NJTS5FBYyZ6iCBQlyoej4WjIe0qgpyhBpKf9+xQ+KoOBVjP/fqAaoyG+a+F63JkMSc3k16x4xTxNm6flTzBc8PH+R8OFsBIUPRcVISAItN0STYbil187k6pDinqnbmaaxnkPqtqpD6u5pneraJSxx8JLWDbNesJM3di/R8Qd9oe7KAVT3+AToLE+nnWgyQrPhljWa09h5QBLxYTeUqz1e/MgjwoH6LKKL0bmu30rrvK/e2Khy/MptynC02dDhuK3Ob2XhwVci6uEJW/W7KU0DxOv3ssY7SVYE7R4AleLIAP9QUtcaslzOBO5iLWHAr8PRlxwEcz+UE4c/PNwER/guADD0Eh4qgYp+/5TsbZW8MZIS9zYF3bJ30T3E8zmP5gtKKygKCHvliUKrmbTXJg711SYuHofzEZb97hxqalNTU3ToCBIWuJCSw60ZEtL9LTkKvmsnqJkQVPhjDS1BtGaHCSpTMkBycmREEANecaGVVxBUgMbLl+h4a2mJjT1TFOv/xs/AWp5P9hzgafmtWTFDtSxlqzZODMAT1MPtMTy++EuAZxoWWdlTS3aD3HcoQLborWBllgnwuAj4pctLdmEJ+CbCsqkyfVEX0te2NfhIbeT+wg+wHZu+4gJwYIW85xd+ADDuvlIoirxD380m2O8WcP7B9AqIG2N4ZXtigviCvXUeHdv7Scgo41azwE+KUVB+4PZi3GaejAUlsVQ1LupizIcyn6Bahw4/gZXG7BvkHZ+cQcroWMoI0xqJ+/jFfLzj02lTExUxFgo5mEnJKJEGyn9ZiP5TzAS+hjzaKTECWxU9NrcoFw4/9Trb1//DLD5jIk="



# --- HLS key.key 变换: 33字符密文 -> 16字节AES-128裸密钥 ---
# 变换表/盐为源站协议常量(互操作必需); 算法: 末字符定偏移, md5(盐+末字符)逐位移位还原, 双层base64
_KT = "GHI9+JKLxyz012MNOPYbcRSTUVW8/ABCw3DEZaFXefghijklm7=nopqrsdQtuv456"
_KI = {c: i for i, c in enumerate(_KT)}

def _solve_keykey(raw):
    if not raw or len(raw) != 33:
        return None
    try:
        last = raw[-1]
        k = _KI[last]
        u = hashlib.md5(("24a1d6ff39d8" + last).encode()).hexdigest()
        out = "".join(_KT[(_KI[ch] - k - ord(u[i])) % 65] for i, ch in enumerate(raw[:-1]))
        res = base64.b64decode(base64.b64decode(out))
        return res if len(res) == 16 else None
    except Exception:
        return None

def _hls_key(data):
    raw = (data or b"").strip()
    if not raw:
        return b""
    kk = _solve_keykey(raw.decode("latin-1", "replace"))
    if kk:
        return kk
    if len(raw) == 16:
        return raw
    try:
        dec = base64.b64decode(raw)
        if len(dec) >= 16:
            return dec[:16]
    except Exception:
        pass
    return raw[:16] if len(raw) >= 16 else b""


class Spider(BaseSpider):
    _caiji_cache = {}
    _name_cache = {}
    _info_cache = {}
    def getName(self):
        return "鲍鱼盒子"

    def init(self, extend=""):
        self.hosts = [
            "https://103.44.236.131:8001",
            "https://kk.zzijzn.com:8001",
        ]
        self.host = self.hosts[0]
        self.device = "byhz-" + uuid.uuid4().hex[:16]
        self.token = ""
        self.token_ts = 0
        self.ua = "Dart/3.5 (dart:io)"
        self._ctx = ssl._create_unverified_context()
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=self._ctx),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )
        if extend:
            try:
                ext = json.loads(extend) if isinstance(extend, str) else (extend or {})
                if isinstance(ext, dict):
                    if ext.get("host"):
                        self.host = str(ext["host"]).rstrip("/")
                    if ext.get("device"):
                        self.device = str(ext["device"])
            except Exception:
                pass
        self._lock=threading.Lock()
        # 后台预登录: 不阻塞init, 免首个详情现登录拖慢
        threading.Thread(target=self._login, daemon=True).start()

    def getDependence(self):
        return ""

    def _headers(self, auth=True):
        h = {
            "User-Agent": self.ua,
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "Content-Type": "application/json",
        }
        if auth and self.token:
            h["Authorization"] = "Bearer " + self.token
        return h

    def _req(self, method, path, data=None, auth=True, retry=1):
        if auth and (not self.token or time.time() - self.token_ts > 86400):
            with self._lock:
                if not self.token:
                    self._login()
        url = path if str(path).startswith("http") else (self.host + path)
        body = None
        if data is not None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        last = None
        for i in range(retry + 1):
            try:
                req = urllib.request.Request(url, data=body, headers=self._headers(auth), method=method)
                with self._opener.open(req, timeout=5) as resp:
                    rb = resp.read()
                    if resp.headers.get("Content-Encoding")=="gzip" or rb[:2]==b"\x1f\x8b":
                        try: rb=gzip.decompress(rb)
                        except Exception: pass
                    raw = rb.decode("utf-8", "ignore")
                obj = json.loads(raw) if raw.strip()[:1] in "{[" else {}
                if obj.get("code") in (1009, 1035) and auth:
                    self._login()
                    continue
                return obj
            except Exception as e:
                last = e
                time.sleep(0.3 * (i + 1))
        return {"code": -1, "msg": str(last), "data": None}

    def _login(self):
        for h in [self.host] + [x for x in self.hosts if x != self.host]:
            try:
                self.host = h
                url = h + "/api/tourist_login"
                body = json.dumps({"source": "android", "device": self.device}).encode("utf-8")
                req = urllib.request.Request(
                    url, data=body,
                    headers={"User-Agent": self.ua, "Accept": "application/json", "Content-Type": "application/json"},
                    method="POST",
                )
                with self._opener.open(req, timeout=5) as resp:
                    rb = resp.read()
                    if resp.headers.get("Content-Encoding")=="gzip" or rb[:2]==b"\x1f\x8b":
                        try: rb=gzip.decompress(rb)
                        except Exception: pass
                    raw = rb.decode("utf-8", "ignore")
                obj = json.loads(raw)
                if obj.get("code") == 200:
                    data = obj.get("data") or {}
                    self.token = data.get("access_token") or data.get("token") or ""
                    if self.token:
                        self.token_ts = time.time()
                        return True
            except Exception:
                continue
        self.token = ""
        return False

    @staticmethod
    def _bad(name):
        n = (name or "").lower()
        return any(k in n for k in _SKIP)

    @staticmethod
    def _fix_pic(url):
        if not url:
            return ""
        u = str(url).replace("\\/", "/").strip()
        u = re.sub(r"(https?://[^/]+)/+", r"\1/", u)
        if u.startswith("//"):
            u = "https:" + u
        elif u.startswith("/"):
            u = "https://yn7ux.ooat88.com" + u
        return u

    def _vod(self, it):
        if not isinstance(it, dict):
            return None
        vid = it.get("id") or it.get("vid") or it.get("video_id")
        name = it.get("name") or ""
        if not vid or self._bad(name):
            return None
        Spider._name_cache[str(vid)] = name
        Spider._info_cache[str(vid)] = (name, self._fix_pic(it.get("cover") or it.get("vertical_cover") or it.get("img_url") or ""))
        pic = self._fix_pic(it.get("cover") or it.get("vertical_cover") or it.get("img_url") or "")
        remarks = "VIP" if it.get("is_vip") else ""
        dur = it.get("duration")
        if dur and not remarks:
            try:
                m, s = divmod(int(dur), 60)
                remarks = "%d:%02d" % (m, s % 60) if m < 60 else "%d:%02d:%02d" % (m // 60, m % 60, s % 60)
            except Exception:
                pass
        return {
            "vod_id": str(vid),
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": remarks or it.get("categor_name") or "",
        }

    def homeContent(self, filter=None):
        try:
            snap=json.loads(zlib.decompress(base64.b64decode(_SNAP)).decode("utf-8"))
            snap["list"]=[v for v in snap.get("list",[]) if not self._bad(v.get("vod_name",""))]
            for v in snap["list"]:
                Spider._name_cache[str(v.get("vod_id"))]=v.get("vod_name","")
                Spider._info_cache[str(v.get("vod_id"))]=(v.get("vod_name",""), v.get("vod_pic",""))
            threading.Thread(target=self._refresh_home,daemon=True).start()
            return {"class":snap.get("class",[]),"filters":{},"list":snap.get("list",[])}
        except Exception as e:
            return {"class":[{"type_id":"rec","type_name":"推荐"}],"filters":{},"list":[self._err("加载失败: "+str(e)[:60])]}

    def _refresh_home(self):
        try: self._home_live()
        except Exception: pass

    def _err(self,msg):
        return {"vod_id":"err","vod_name":msg,"vod_pic":"","vod_remarks":"点分类重试"}

    def _home_live(self, filter=None):
        classes = [{"type_id": "rec", "type_name": "推荐"}]
        obj = self._req("GET", "/api/module/app_module")
        data = obj.get("data") or {}
        video = data.get("video") if isinstance(data, dict) else None
        if isinstance(video, dict):
            for ch in video.get("children") or []:
                cid, name = ch.get("id"), ch.get("name") or ""
                if cid is None or not name:
                    continue
                classes.append({"type_id": "c%s" % cid, "type_name": name})
        if isinstance(data, dict):
            for k, mod in data.items():
                if k == "video" or not isinstance(mod, dict):
                    continue
                code, name = mod.get("code") or k, mod.get("name") or k
                classes.append({"type_id": "m%s" % code, "type_name": name})
                for ch in mod.get("children") or []:
                    cid, cn = ch.get("id"), ch.get("name") or ""
                    if cid is None or not cn:
                        continue
                    classes.append({"type_id": "c%s" % cid, "type_name": "%s-%s" % (name, cn)})
        rec = self._req("GET", "/api/video/home_recommend?page=1&limit=24")
        videos, rows = [], []
        rd = rec.get("data")
        if isinstance(rd, list):
            for block in rd:
                if isinstance(block, dict) and isinstance(block.get("list"), list):
                    rows.extend(block["list"])
                elif isinstance(block, dict) and (block.get("vid") or block.get("id")):
                    rows.append(block)
        elif isinstance(rd, dict):
            rows = rd.get("list") or []
        for it in rows:
            v = self._vod(it)
            if v:
                videos.append(v)
        seen=set(); uniq=[]
        for c in classes:
            if c["type_id"] in seen or self._bad(c["type_name"]): continue
            seen.add(c["type_id"]); uniq.append(c)
        if not videos: videos=[self._err("加载失败: 接口无数据,检查网络后重试")]
        return {"class": uniq, "filters": {}, "list": videos}

    def homeVideoContent(self):
        return {"list": (self.homeContent().get("list") or [])}

    def categoryContent(self, tid, pg, filter=None, extend=None):
        page = int(pg) if str(pg).isdigit() else 1
        tid = str(tid or "rec")
        videos, total = [], 0
        if tid in ("rec", "-200", "c-200"):
            obj = self._req("GET", "/api/video/home_recommend?page=%d&limit=20" % page)
            rd, rows = obj.get("data"), []
            if isinstance(rd, list):
                for block in rd:
                    if isinstance(block, dict) and isinstance(block.get("list"), list):
                        rows.extend(block["list"])
                    elif isinstance(block, dict):
                        rows.append(block)
            elif isinstance(rd, dict):
                rows = rd.get("list") or []
            for it in rows:
                v = self._vod(it)
                if v:
                    videos.append(v)
            total = page * 20 + (20 if videos else 0)
        elif tid.startswith("c"):
            obj = self._req("GET", "/api/category/category_video?category_id=%s&page=%d&limit=20" % (tid[1:], page))
            data = obj.get("data") or {}
            if isinstance(data, dict):
                total = int(data.get("count") or 0)
                for it in data.get("list") or []:
                    v = self._vod(it)
                    if v:
                        videos.append(v)
        else:
            obj = self._req("GET", "/api/video/home_recommend?page=%d&limit=20" % page)
            rd = obj.get("data")
            if isinstance(rd, list):
                for block in rd:
                    if isinstance(block, dict) and isinstance(block.get("list"), list):
                        for it in block["list"]:
                            v = self._vod(it)
                            if v:
                                videos.append(v)
        if not videos: videos=[self._err("加载失败: 本栏目无数据或网络超时,重试")]
        pagecount = max(1, (total + 19) // 20) if total else (page + 1 if len(videos) >= 15 else page)
        return {"list": videos, "page": page, "pagecount": pagecount, "limit": 20, "total": total or len(videos)}

    _CAIJI = ("http://xingba111.com", "https://155api.com")

    def _caiji_get(self, url, timeout=1.4):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/131.0.0.0 Mobile Safari/537.36", "Accept-Encoding": "gzip"})
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=self._ctx))
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        return json.loads(raw.decode("utf-8", "ignore"))

    def _caiji_lines(self, name, deadline=None):
        # 采集补线兜底(原线key已解密). 硬截止: 手机详情总预算3s, 补线最多到deadline
        if deadline is None:
            deadline = time.time() + 2.4
        cache_key = re.sub(r"\s+", "", name or "")
        if cache_key in Spider._caiji_cache:
            return list(Spider._caiji_cache[cache_key])
        lines = []
        try:
            norm = lambda x: re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", (x or "").lower())
            target = norm(name)
            if len(target) < 4:
                return lines
            m = re.search(r"([A-Za-z]{2,6})[-_ ]?(\d{2,4})", name or "")
            code = norm(m.group(1) + m.group(2)) if m else ""
            segs = [norm(x) for x in re.split(r"[，。！？、；：,.!?;:\s\-—_~·/\\|()（）【】\[\]]+", name or "")]
            segs = sorted([x for x in segs if len(x) >= 4], key=lambda x: -len(x))
            # 关键词精简: 编号/最长段/标题头/中段, 最多4个
            # 短分片关键词: 采集站标题常改写, 长词搜不到; 全并行不增加墙钟
            queries = []
            if code: queries.append(code)
            queries.append(target[:6])
            if len(target) >= 12: queries.append(target[6:12])
            if len(target) >= 18: queries.append(target[12:18])
            if segs: queries.append(segs[0][:8])
            queries = list(dict.fromkeys([q for q in queries if len(q) >= 4]))[:5]
            extra = []
            if len(segs) > 1: extra.append(segs[1][:8])
            if len(target) >= 24: extra.append(target[18:24])
            extra.append(target[:10])
            extra = [q for q in dict.fromkeys(extra) if len(q) >= 4 and q not in queries]
            tgrams = set(target[i:i+2] for i in range(len(target)-1))
            def score(vn):
                nn = norm(vn)
                if len(nn) < 4: return 0
                if code and code in nn: return 100
                if nn in target or target in nn: return 90
                grams = set(nn[i:i+2] for i in range(len(nn)-1))
                common = len(tgrams & grams)
                dice = 2.0 * common / (len(tgrams) + len(grams)) if grams else 0
                return dice * 100 if common >= 3 else 0
            def extract(it):
                urls = []
                for group in (it.get("vod_play_url") or "").replace("\\/", "/").split("$$$"):
                    for part in group.split("#"):
                        if "$" in part:
                            u = part.split("$", 1)[1].strip()
                            if u.startswith("http") and ".m3u8" in u:
                                urls.append(u); break
                return urls
            def search(args):
                site, q, tout = args
                try:
                    # ac=detail&wd 一次带vod_play_url, 免二次详情请求
                    obj = self._caiji_get(site + "/api.php/provide/vod/at/json?ac=detail&wd=" + urllib.parse.quote(q), timeout=tout)
                    out = []
                    for it in obj.get("list") or []:
                        vn = it.get("vod_name") or ""
                        if self._bad(vn): continue
                        sc = score(vn)
                        if sc >= 25:
                            for u in extract(it):
                                out.append((sc, u))
                    return out
                except Exception:
                    return []
            def run_phase(jobs, phase_deadline):
                found = []
                if not jobs: return found
                cf = __import__("concurrent.futures").futures
                ex = cf.ThreadPoolExecutor(max_workers=min(4, len(jobs)))  # 限并发防采集站限流
                try:
                    futs = [ex.submit(search, j) for j in jobs]
                    remain = max(0.05, phase_deadline - time.time())
                    try:
                        for f in cf.as_completed(futs, timeout=remain):
                            try: found.extend(f.result())
                            except Exception: pass
                    except Exception:
                        pass  # 到截止就走, 慢线程后台自生自灭
                finally:
                    ex.shutdown(wait=False)
                return found
            # 一阶段: 杏吧全关键词 + 155前2关键词, 单请求1.4s无重试
            jobs = [(self._CAIJI[0], queries[0], 1.6), (self._CAIJI[1], queries[0], 1.6)]
            if len(queries) > 1: jobs.append((self._CAIJI[0], queries[1], 1.6))
            if len(queries) > 3: jobs.append((self._CAIJI[0], queries[3], 1.6))
            cands = run_phase(jobs, min(deadline, time.time() + 1.7))
            # 二阶段(仅一阶段无命中): 155重试(常断连)+备用关键词, 不超总截止
            if not cands and time.time() < deadline - 0.3:
                jobs2 = [(self._CAIJI[1], queries[0], 1.2)]
                if len(queries) > 1: jobs2.append((self._CAIJI[1], queries[1], 1.2))
                if len(queries) > 2: jobs2.append((self._CAIJI[0], queries[2], 1.2))
                jobs2 += [(self._CAIJI[0], q, 1.2) for q in extra[:1]]
                cands = run_phase(jobs2, deadline)
            cands.sort(key=lambda x: -x[0])
            for sc, u in cands:
                if u not in lines: lines.append(u)
                if len(lines) >= 3: break
            if lines:
                Spider._caiji_cache[cache_key] = list(lines)
            return lines
        except Exception:
            return lines

    def detailContent(self, ids):
        vid = re.sub(r"\D", "", str(ids[0] if isinstance(ids, (list, tuple)) and ids else ids or ""))
        if not vid:
            return {"list": []}
        t0 = time.time()
        deadline = t0 + 2.7
        hint = Spider._name_cache.get(vid, "")
        holder = {}
        th = None
        if hint and not self._bad(hint):
            def _run():
                holder["lines"] = self._caiji_lines(hint, deadline)
            th = threading.Thread(target=_run, daemon=True)
            th.start()
        obj_holder = {}
        def _fetch():
            obj_holder["obj"] = self._req("GET", "/api/video/detail/%s" % vid, retry=0)
        ft = threading.Thread(target=_fetch, daemon=True)
        ft.start()
        ft.join(max(0.0, deadline - time.time()))
        obj = obj_holder.get("obj")
        if obj is None:
            # 冷启动登录+接口超截止: 用缓存片名/封面+补线先返回, 原线播放时再取
            if th is not None:
                th.join(0.1)
            caiji = holder.get("lines") or []
            if hint and not self._bad(hint):
                pf = ["VIP高速"] + ["采集补线%d" % (i + 1) for i in range(len(caiji))]
                pu = ["正片$%s" % vid] + ["正片$%s" % u for u in caiji]
                return {"list": [{"vod_id": vid, "vod_name": hint,
                    "vod_pic": (Spider._info_cache.get(vid) or ("", ""))[1],
                    "vod_content": hint, "vod_remarks": "", "vod_actor": "", "vod_area": "",
                    "vod_play_from": "$$$".join(pf), "vod_play_url": "$$$".join(pu)}]}
            ft.join(2)
            obj = obj_holder.get("obj") or {}
        data = obj.get("data") or {}
        video = data.get("video") if isinstance(data, dict) else None
        if not isinstance(video, dict):
            return {"list": []}
        name = video.get("name") or ""
        if self._bad(name):
            return {"list": []}
        pic = self._fix_pic(video.get("cover") or video.get("vertical_cover") or "")
        content = video.get("brief") or ""
        tags = [t.get("name") for t in (video.get("interest_tags_text") or []) if isinstance(t, dict) and t.get("name")]
        cats = [c.get("name") for c in (video.get("categorys") or []) if isinstance(c, dict) and c.get("name")]
        area = (video.get("area") or {}).get("name") if isinstance(video.get("area"), dict) else ""
        links = video.get("link") or []
        play_from, play_url = [], []
        if isinstance(links, list):
            for i, lk in enumerate(links):
                if not isinstance(lk, dict):
                    continue
                flag = lk.get("tongdao_name") or lk.get("tongdao") or ("线路%d" % (i + 1))
                u = (lk.get("url") or lk.get("gaoqin") or "").replace("\\/", "/")
                if u:
                    play_from.append(flag)
                    play_url.append("正片$%s" % u)
        try_url = (video.get("try_play_url") or "").replace("\\/", "/")
        if try_url and not play_url:
            play_from.append("试看")
            play_url.append("试看$%s" % try_url)
        if not play_url:
            play_from, play_url = ["鲍鱼"], ["正片$%s" % vid]
        if th is not None and re.sub(r"\s+", "", hint) == re.sub(r"\s+", "", name):
            th.join(max(0.0, deadline - time.time()))
            caiji = holder.get("lines") or []
        else:
            caiji = self._caiji_lines(name, deadline)
        if caiji:
            # 原线已解密排第一, 采集补线兜底
            play_from = play_from + ["采集补线%d" % (i + 1) for i in range(len(caiji))]
            play_url = play_url + ["正片$%s" % u for u in caiji]
        return {"list": [{
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_content": content or name,
            "vod_remarks": "/".join(cats) or area,
            "vod_actor": video.get("actors") or "",
            "vod_area": area,
            "vod_tag": ",".join(tags),
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }]}

    def searchContent(self, key, quick=False, pg="1"):
        key = (key or "").strip()
        if not key:
            return {"list": []}
        page = int(pg) if str(pg).isdigit() else 1
        q = urllib.parse.urlencode({"keyword": key, "page": page, "limit": 20})
        obj = self._req("GET", "/api/index/word_search?%s" % q)
        data = obj.get("data") or {}
        videos = []
        if isinstance(data, dict):
            for it in data.get("list") or []:
                v = self._vod(it)
                if v:
                    videos.append(v)
        if not videos: videos=[self._err("加载失败: 搜索无结果或网络超时")]
        return {
            "list": videos, "page": page,
            "pagecount": page + 1 if len(videos) >= 15 else page,
            "limit": 20,
            "total": int(data.get("count") or len(videos)) if isinstance(data, dict) else len(videos),
        }


    def _proxy_base(self):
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
            base = "http://127.0.0.1:9978/proxy?do=py"
        self._pb = base
        return base

    def _wrap(self, url, typ):
        base = self._proxy_base()
        b64 = base64.urlsafe_b64encode(url.encode("utf-8")).decode("ascii").rstrip("=")
        sep = "&" if "?" in base else "?"
        return base + sep + "url=" + b64 + "&type=" + typ + "&x=." + ("m3u8" if typ=="m3u8" else "key" if typ=="key" else "ts")

    def _http_get(self, url, headers=None):
        h = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/131.0.0.0 Mobile Safari/537.36",
            "Referer": "https://sjjda3.ooat88.com/",
            "Origin": "https://sjjda3.ooat88.com",
        }
        if headers:
            h.update(headers)
        req = urllib.request.Request(url, headers=h)
        with self._opener.open(req, timeout=5) as resp:
            return resp.read(), dict(resp.headers)

    def _resolve_media_m3u8(self, url):
        try:
            raw, _ = self._http_get(url)
            text = raw.decode("utf-8", "ignore")
        except Exception:
            return url
        if "#EXT-X-STREAM-INF" not in text:
            return url
        base = url.rsplit("/", 1)[0] + "/"
        best = None
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if not line.startswith("#EXT-X-STREAM-INF"):
                continue
            for j in range(i + 1, min(i + 5, len(lines))):
                u = lines[j].strip()
                if u and not u.startswith("#"):
                    best = u if u.startswith("http") else urllib.parse.urljoin(base, u)
                    break
        return best or url

    def _rewrite_m3u8(self, text, base_url):
        out = []
        last_key = None
        def one(u):
            a = u if u.startswith("http") else urllib.parse.urljoin(base_url, u)
            if a.lower().startswith("https://"):
                kind = "key" if a.split("?", 1)[0].lower().endswith((".key", ".bin")) else "seg"
                return self._wrap(a, kind)
            return a
        for line in text.splitlines():
            st = line.strip()
            if st.startswith("#EXT-X-KEY"):
                rw = re.sub(r'URI="([^"]+)"', lambda m: 'URI="%s"' % one(m.group(1)), line)
                if "IV=" not in rw and "AES-128" in rw:
                    rw = rw.rstrip() + ",IV=0x" + "00" * 16
                if rw == last_key:
                    continue
                last_key = rw
                out.append(rw)
            elif st.startswith("#EXT-X-MAP") or "#URI=" in st:
                out.append(re.sub(r'URI="([^"]+)"', lambda m: 'URI="%s"' % one(m.group(1)), line))
            elif st and not st.startswith("#"):
                out.append(one(st))
            else:
                out.append(line)
        return "\n".join(out) + "\n"

    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or "").strip()
        if "$" in url and not url.startswith("http"):
            url = url.split("$", 1)[1].strip()
        header = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
            "Referer": "https://sjjda3.ooat88.com/",
            "Origin": "https://sjjda3.ooat88.com",
            "Accept": "*/*",
        }
        if re.match(r"^\d+$", url):
            # 冷启动详情占位id: 直取详情接口原线, 不走补线/截止逻辑
            try:
                obj = self._req("GET", "/api/video/detail/%s" % url, retry=1)
                video = ((obj.get("data") or {}).get("video") or {})
                if self._bad(video.get("name") or ""):
                    return {"parse": 0, "jx": 0, "url": "", "msg": "已过滤"}
                for lk in video.get("link") or []:
                    if isinstance(lk, dict) and (lk.get("url") or lk.get("gaoqin")):
                        url = (lk.get("url") or lk.get("gaoqin")).replace("\\/", "/")
                        break
                if re.match(r"^\d+$", url) and video.get("try_play_url"):
                    url = str(video["try_play_url"]).replace("\\/", "/")
            except Exception:
                pass
        if url.startswith("http") and (".m3u8" in url.lower() or "/hls" in url.lower() or "/video/" in url):
            media = self._resolve_media_m3u8(url)
            # 原线走localProxy: 改写清单, key.key解成裸密钥; 采集补线直链不绕代理
            if str(flag or "").startswith("采集补线"):
                return {"parse": 0, "jx": 0, "url": media, "header": header}
            return {"parse": 0, "jx": 0, "url": self._wrap(media, "m3u8"), "header": header}
        if url.startswith("http"):
            return {"parse": 0, "jx": 0, "url": url, "header": header}
        return {"parse": 0, "jx": 0, "url": "", "msg": "无播放地址"}

    def isVideoFormat(self, url):
        u = str(url or "").lower()
        return any(x in u for x in (".m3u8", ".mp4", "/video/", "/hls/"))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param, *args, **kwargs):
        try:
            return self._local_proxy(param)
        except Exception as e:
            return [500, "text/plain", ("proxy error: %s" % e).encode("utf-8"), {}]

    def _proxy_target(self, param):
        s = ""
        if isinstance(param, dict):
            for k in ("url", "Url", "u", "target", "src", "path"):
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
            s = str(param or "")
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
        s2 = s.replace("-", "+").replace("_", "/")
        for pad in (0, 1, 2, 3):
            try:
                dec = base64.b64decode(s2 + "=" * pad).decode("utf-8", "ignore")
                if dec.startswith(("http://", "https://")):
                    return dec
            except Exception:
                continue
        return ""

    def _local_proxy(self, param):
        raw = self._proxy_target(param)
        if not raw:
            return [400, "text/plain", b"bad param", {}]
        typ = ""
        if isinstance(param, dict):
            typ = str(param.get("type") or param.get("name") or "").lower()
        headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/131.0.0.0 Mobile Safari/537.36",
            "Referer": "https://sjjda3.ooat88.com/",
        }
        body, _ = self._http_get(raw, headers)
        low = raw.lower().split("?")[0]
        if typ == "key" or low.endswith((".key", ".bin")):
            kb = _hls_key(body)
            if kb:
                return [200, "application/octet-stream", kb, {}]
            return [500, "text/plain", b"bad key", {}]
        if body[:7] == b"#EXTM3U" or typ == "m3u8" or low.endswith(".m3u8"):
            text = self._rewrite_m3u8(body.decode("utf-8", "ignore"), raw)
            return [200, "application/vnd.apple.mpegurl", text.encode("utf-8"), {}]
        if typ == "seg" or low.endswith(".ts") or body[:1] == b"\x47":
            return [200, "video/MP2T", body, {}]
        return [200, "application/octet-stream", body, {}]


if __name__ == "__main__":
    sp = Spider()
    sp.init()
    print("token", bool(sp.token), "host", sp.host)
    h = sp.homeContent()
    print("list", len(h.get("list") or []))
    if h.get("list"):
        vid = h["list"][0]["vod_id"]
        d = sp.detailContent([vid])
        vod = (d.get("list") or [{}])[0]
        print("detail", vod.get("vod_name"), (vod.get("vod_play_url") or "")[:100])
        play = sp.playerContent("x", (vod.get("vod_play_url") or "").split("$")[-1])
        print("play", play.get("url", "")[:120])
        # resolve leaf
        if play.get("url"):
            media = sp._resolve_media_m3u8(play["url"])
            print("leaf", media[:120])
            raw, _ = sp._http_get(media)
            print("leaf head", raw[:120])
