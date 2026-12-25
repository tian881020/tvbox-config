# -*- coding: utf-8 -*-
"""
母狗园 (aty.mgy4.xyz/mgy/ -> 当前跳转 fcp.mgy9.best) - Py影视/TVBox 单文件源
结构实测(2026-12-25): MacCMS 类站, 分类 /vodtype/{tid}[-{pg}].html,
详情=播放页 /{id}.html (隐藏 textarea#__v3_u 内含 m3u8 直链),
搜索 /s/{词}.html, 翻页 /s/{词}/page/{pg}.html。
- 首页快照秒开 + 后台线程刷新栏目/推荐
- 移动 UA, 单请求 5 秒, 单接口总预算 12 秒
- 失败返回可见错误条目, 不空白
- 过滤未成年/偷拍/乱伦等分类与标题
"""
import html as htmllib
import json
import re
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request

# ---- 三重 import fallback: base.spider -> 加路径重试 -> 空基类 ----
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        for _p in ("..", ".", "/storage/emulated/0/tvbox"):
            if _p not in sys.path:
                sys.path.append(_p)
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            def init(self, extend=""):
                pass

try:
    import requests
except Exception:
    requests = None
try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass

UA = ("Mozilla/5.0 (Linux; Android 13; Redmi Note 12) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")
HOSTS = ["https://fcp.mgy9.best", "https://aty.mgy4.xyz"]
REQ_TIMEOUT = 5
TOTAL_BUDGET = 12

# 过滤: 未成年 / 偷拍 / 乱伦 / 非自愿 (分类名与标题都查)
BANNED = ["未成年", "幼女", "幼童", "儿童", "小学生", "初中生", "高中生",
          "萝莉", "loli", "偷拍", "偷录", "乱伦", "强奸", "迷奸", "强暴",
          "下药", "童颜"]
# 栏目快照 (2026-12-25 实测 19 个, 已剔除 禁忌乱伦/童颜巨乳)
SNAP_CLASSES = [
    ("26", "日本无码"), ("22", "吃瓜黑料"), ("27", "亚洲有码"),
    ("25", "中文字幕"), ("37", "精选解说"), ("38", "AI短剧"),
    ("21", "国产传媒"), ("29", "人妻熟女"), ("20", "国产原创"),
    ("24", "美女主播"), ("28", "丝袜诱惑"), ("36", "三级伦理"),
    ("34", "欧美性爱"), ("32", "群交口爆"), ("33", "暗黑调教"),
    ("35", "卡通动漫"), ("23", "精品探花"),
]
SNAP_LIST = [
    {"vod_id": "1200207", "vod_name": "莫莉·德文 恰到好处的时机", "vod_pic": "https://jp98jpg5.bar/upload/vod/20261223-1/14ad71f5625b274964199461299239e6.jpg", "vod_remarks": ""},
    {"vod_id": "1200205", "vod_name": "LVVW 685 抖音女神聂小雨无码潮喷", "vod_pic": "https://jp1009.vip/m2/20261223/ikdSLpMr/1.jpg", "vod_remarks": ""},
    {"vod_id": "1200201", "vod_name": "反差清纯网红美少女优咪捆绑调教sm强制高潮后入爆肏", "vod_pic": "https://pp2.xbp261216.top/upload/vod/20261224-1/6d53b4b93c9d85c6482cf1b560053588.jpg", "vod_remarks": ""},
    {"vod_id": "341303", "vod_name": "HMN266C 新人 ただのエッチな秘書でもAV女優になれますか？？", "vod_pic": "https://sghiwygwns.com/20230226/xdMfAZu9/1.jpg", "vod_remarks": ""},
    {"vod_id": "295629", "vod_name": "MMGH280 顔面S級的女孩", "vod_pic": "https://pic15.ufshuiyin.com/pic/20220129/209b3994eb9b4cf1f39e1a73fcdf7ab9/1.jpg", "vod_remarks": ""},
    {"vod_id": "315337", "vod_name": "刘涛 性交舔脚", "vod_pic": "https://sghiwygwns.com/20230123/n4NBlq9I/1.jpg", "vod_remarks": ""},
    {"vod_id": "315339", "vod_name": "JVID湿透巨乳娘黎菲儿漫画身材菲儿，湿透清晰可见", "vod_pic": "https://sghiwygwns.com/20230123/pUISVGxA/1.jpg", "vod_remarks": ""},
    {"vod_id": "315351", "vod_name": "HNDS069 美少女中出島10周年完全版！240分鐘特別編", "vod_pic": "", "vod_remarks": ""},
]


def _banned(text):
    t = (text or "").lower()
    return any(k in t for k in BANNED)


def _clean(text):
    t = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", htmllib.unescape(t)).strip()


class Spider(BaseSpider):
    # 类属性默认值: 壳不调 init 也能跑
    host = HOSTS[0]
    _classes = None
    _home_list = None
    _play_cache = {}
    _last_refresh = 0
    _refreshing = False
    _lock = threading.Lock()
    _session = None
    _ctx = None

    def getName(self):
        return "母狗园"

    def getDependence(self):
        return []

    def init(self, extend=""):
        cfg = None
        if isinstance(extend, dict):
            cfg = extend
        elif isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                cfg = json.loads(extend)
            except Exception:
                cfg = None
        if isinstance(cfg, dict):
            h = cfg.get("host") or cfg.get("site")
            if isinstance(h, str) and h.startswith("http"):
                self.host = h.rstrip("/")
        self._ensure()
        self._refresh_async()

    def _ensure(self):
        if self._ctx is None:
            try:
                self._ctx = ssl._create_unverified_context()
            except Exception:
                self._ctx = None
        if requests is not None and self._session is None:
            try:
                s = requests.Session()
                s.verify = False
                self._session = s
            except Exception:
                self._session = None

    # ---------- 网络: 单请求 5s / 总预算 12s, requests 缺失走 urllib ----------
    def _get(self, path, deadline=None):
        """返回 (html, final_host) 或抛异常带原因。path 为站内路径。"""
        self._ensure()
        if deadline is None:
            deadline = time.time() + TOTAL_BUDGET
        # 站点间歇卡顿: 同域名重试一次再换备用域名, 总预算内完成
        hosts = [self.host, self.host] + [h for h in HOSTS if h != self.host]
        last_err = "无可用域名"
        for host in hosts:
            remain = deadline - time.time()
            if remain <= 0.3:
                break
            url = host + path
            timeout = max(1.0, min(float(REQ_TIMEOUT), remain))
            headers = {"User-Agent": UA, "Referer": host + "/mgy/",
                       "Accept-Language": "zh-CN,zh;q=0.9"}
            try:
                # 流式读: 分类/搜索页滴流慢, 读到够用就停, 不等整页
                req_deadline = time.time() + timeout
                if self._session is not None:
                    r = self._session.get(url, headers=headers,
                                          timeout=timeout, stream=True)
                    if r.status_code != 200:
                        last_err = "HTTP %s (%s)" % (r.status_code, host)
                        r.close()
                        continue
                    chunks, size = [], 0
                    try:
                        for chunk in r.iter_content(16384):
                            if chunk:
                                chunks.append(chunk)
                                size += len(chunk)
                            if size >= 600000 or time.time() > req_deadline:
                                break
                    finally:
                        r.close()
                    final = urllib.parse.urlparse(r.url)
                    self.host = "%s://%s" % (final.scheme, final.netloc)
                    return b"".join(chunks).decode("utf-8", "ignore"), self.host
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=timeout,
                                            context=self._ctx) as resp:
                    chunks, size = [], 0
                    while size < 600000 and time.time() <= req_deadline:
                        chunk = resp.read(16384)
                        if not chunk:
                            break
                        chunks.append(chunk)
                        size += len(chunk)
                    final = urllib.parse.urlparse(resp.geturl())
                    self.host = "%s://%s" % (final.scheme, final.netloc)
                    return b"".join(chunks).decode("utf-8", "ignore"), self.host
            except Exception as e:
                last_err = "%s (%s)" % (str(e)[:120], host)
                continue
        raise RuntimeError(last_err)

    # ---------- 解析 ----------
    def _parse_cards(self, page):
        items, seen = [], set()
        for m in re.finditer(
                r'<a([^>]*href="/(\d+)\.html"[^>]*)>(.*?)</a>',
                page, re.S | re.I):
            attrs, vid, inner = m.group(1), m.group(2), m.group(3)
            tm = re.search(r'title="([^"]*)"', attrs)
            title = _clean(tm.group(1)) if tm else ""
            if vid in seen:
                continue
            if not title:
                t = re.search(r'class="[^"]*item-title[^"]*"[^>]*>(.*?)</', inner, re.S)
                title = _clean(t.group(1)) if t else ""
            if not title or _banned(title):
                continue
            pic = ""
            im = re.search(r'<img[^>]+(?:data-original|data-src|src)="([^"]+)"', inner)
            if im:
                pic = im.group(1)
                if pic.startswith("//"):
                    pic = "https:" + pic
            remark = ""
            rm = re.search(r'([\d,]+\s*人观看)', inner)
            if rm:
                remark = rm.group(1)
            seen.add(vid)
            items.append({"vod_id": vid, "vod_name": title,
                          "vod_pic": pic, "vod_remarks": remark})
        return items

    def _pagecount(self, page, cur):
        counts = [int(x) for x in re.findall(r'(?:vodtype/\d+-|/page/)(\d+)\.html', page)]
        return max(counts) if counts else cur

    def _err_item(self, msg):
        return [{"vod_id": "__error__", "vod_name": "加载失败：" + msg,
                 "vod_pic": "", "vod_remarks": "返回重试/换网络"}]

    # ---------- 首页快照 + 后台刷新 ----------
    def _refresh_async(self):
        now = time.time()
        with self._lock:
            if self._refreshing or now - self._last_refresh < 600:
                return
            self._refreshing = True

        def work():
            try:
                page, _ = self._get("/mgy/", time.time() + TOTAL_BUDGET)
                classes, seen = [], set()
                for m in re.finditer(
                        r'<a[^>]+href="/vodtype/(\d+)\.html"[^>]*>(.*?)</a>',
                        page, re.S | re.I):
                    tid, name = m.group(1), _clean(m.group(2))
                    if tid in seen or not name or _banned(name):
                        continue
                    seen.add(tid)
                    classes.append({"type_id": tid, "type_name": name})
                lst = self._parse_cards(page)[:24]
                with self._lock:
                    if len(classes) >= 5:
                        self._classes = classes
                    if lst:
                        self._home_list = lst
                    self._last_refresh = time.time()
            except Exception:
                pass
            finally:
                with self._lock:
                    self._refreshing = False

        try:
            threading.Thread(target=work, daemon=True).start()
        except Exception:
            with self._lock:
                self._refreshing = False

    def homeContent(self, filter=None):
        self._refresh_async()
        classes = self._classes or [{"type_id": t, "type_name": n}
                                     for t, n in SNAP_CLASSES]
        return {"class": classes, "filters": {}}

    def homeVideoContent(self):
        self._refresh_async()
        return {"list": self._home_list or list(SNAP_LIST)}

    # ---------- 分类 / 搜索 ----------
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        tid = re.sub(r"\D", "", str(tid or ""))
        if not tid:
            return {"list": self._err_item("分类 id 为空"), "page": pg,
                    "pagecount": pg, "limit": 0, "total": 0}
        path = ("/vodtype/%s.html" % tid if pg == 1
                else "/vodtype/%s-%d.html" % (tid, pg))
        try:
            page, _ = self._get(path)
            items = self._parse_cards(page)
            if not items:
                items = self._err_item("分类页无可显示条目（可能全被过滤或站方改版）")
            return {"list": items, "page": pg,
                    "pagecount": self._pagecount(page, pg),
                    "limit": len(items), "total": len(items)}
        except Exception as e:
            return {"list": self._err_item(str(e)), "page": pg,
                    "pagecount": pg, "limit": 0, "total": 0}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        kw = str(key or "").strip()
        if not kw or _banned(kw):
            return {"list": self._err_item("关键词为空或含过滤词"), "page": pg,
                    "pagecount": pg, "limit": 0, "total": 0}
        q = urllib.parse.quote(kw)
        path = "/s/%s.html" % q if pg == 1 else "/s/%s/page/%d.html" % (q, pg)
        try:
            page, _ = self._get(path)
            items = self._parse_cards(page)
            if not items:
                items = self._err_item("没搜到「%s」" % kw)
            return {"list": items, "page": pg,
                    "pagecount": self._pagecount(page, pg),
                    "limit": len(items), "total": len(items)}
        except Exception as e:
            return {"list": self._err_item(str(e)), "page": pg,
                    "pagecount": pg, "limit": 0, "total": 0}

    # ---------- 详情 / 播放 ----------
    def _detail_page(self, vid, deadline=None):
        page, _ = self._get("/%s.html" % vid, deadline)
        title = ""
        m = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S | re.I)
        if m:
            title = _clean(m.group(1))
        if not title:
            m = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
            title = _clean(m.group(1)).split("-")[0] if m else vid
        pic = ""
        m = re.search(r'<textarea id="__v3_p"[^>]*>([^<]+)</textarea>', page)
        if m:
            pic = m.group(1).strip()
        if not pic:
            m = re.search(r'<img[^>]+(?:data-original|data-src|src)="(https?://[^"]+\.(?:jpg|png|webp)[^"]*)"',
                          page, re.I)
            pic = m.group(1) if m else ""
        play = ""
        m = re.search(r'<textarea id="__v3_u"[^>]*>([^<]+)</textarea>', page)
        if m:
            cand = m.group(1).strip().replace("\\/", "/")
            mm = re.search(r'https?://[^\s$#]+\.(?:m3u8|mp4)(?:\?[^\s$#]*)?', cand, re.I)
            play = mm.group(0) if mm else ""
        if not play:
            mm = re.search(r'https?://[^\s"\'<>$#]+\.m3u8(?:\?[^\s"\'<>$#]*)?',
                           page.replace("\\/", "/"), re.I)
            play = mm.group(0) if mm else ""
        return title, pic, play

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = vid.strip()
        if vid == "__error__" or not vid:
            return {"list": [{"vod_id": "__error__",
                              "vod_name": "加载失败：请返回重试",
                              "vod_pic": "", "vod_remarks": "",
                              "vod_play_from": "母狗园",
                              "vod_play_url": "重试$__error__"}]}
        vid = re.sub(r"\D", "", vid) or vid
        try:
            title, pic, play = self._detail_page(vid)
            if _banned(title):
                return {"list": [{"vod_id": vid, "vod_name": "该内容已按规则过滤",
                                  "vod_pic": "", "vod_remarks": "",
                                  "vod_play_from": "母狗园",
                                  "vod_play_url": "已过滤$__error__"}]}
            if play:
                self._play_cache[vid] = play
            return {"list": [{"vod_id": vid, "vod_name": title,
                              "vod_pic": pic, "vod_remarks": "",
                              "vod_content": "",
                              "vod_play_from": "母狗园",
                              "vod_play_url": "播放$" + vid}]}
        except Exception as e:
            return {"list": [{"vod_id": vid,
                              "vod_name": "加载失败：" + str(e),
                              "vod_pic": "", "vod_remarks": "返回重试",
                              "vod_play_from": "母狗园",
                              "vod_play_url": "重试$" + vid}]}

    def playerContent(self, flag, ids, vipFlags=None):
        if isinstance(ids, (list, tuple)):
            pid = str(ids[0]) if ids else ""
        else:
            pid = str(ids or "")
        pid = pid.strip()
        headers = {"User-Agent": UA, "Referer": self.host + "/"}
        if pid.startswith("http"):
            return {"parse": 0, "jx": 0, "playUrl": "", "url": pid,
                    "header": headers,
                    "format": "application/x-mpegURL" if ".m3u8" in pid else ""}
        vid = re.sub(r"\D", "", pid)
        if not vid:
            return {"parse": 0, "jx": 0, "playUrl": "", "url": "",
                    "header": headers, "msg": "播放 id 为空"}
        play = self._play_cache.get(vid, "")
        if not play:
            try:
                _, _, play = self._detail_page(vid)
                if play:
                    self._play_cache[vid] = play
            except Exception as e:
                return {"parse": 0, "jx": 0, "playUrl": "", "url": "",
                        "header": headers, "msg": "取播放地址失败：" + str(e)}
        if not play:
            return {"parse": 0, "jx": 0, "playUrl": "", "url": "",
                    "header": headers, "msg": "详情页未找到 m3u8/mp4 直链"}
        headers["Referer"] = "%s/%s.html" % (self.host, vid)
        return {"parse": 0, "jx": 0, "playUrl": "", "url": play,
                "header": headers,
                "format": "application/x-mpegURL" if ".m3u8" in play else ""}

    # ---------- 契约补齐 ----------
    def localProxy(self, param):
        if isinstance(param, str):
            try:
                param = json.loads(param)
            except Exception:
                param = {}
        url = (param or {}).get("url", "") if isinstance(param, dict) else ""
        if not url:
            return [404, "text/plain", b"no url", {}]
        try:
            self._ensure()
            headers = {"User-Agent": UA, "Referer": self.host + "/"}
            if self._session is not None:
                r = self._session.get(url, headers=headers, timeout=REQ_TIMEOUT)
                return [r.status_code, r.headers.get("Content-Type", "text/plain"),
                        r.content, {}]
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=REQ_TIMEOUT,
                                        context=self._ctx) as resp:
                return [resp.status, resp.headers.get("Content-Type", "text/plain"),
                        resp.read(), {}]
        except Exception as e:
            return [502, "text/plain", ("proxy error: " + str(e)).encode(), {}]

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv)(\?|$)", str(url or ""), re.I))

    def action(self, action):
        return ""

    def destroy(self):
        pass
