# -*- coding: utf-8 -*-
# xsys 源 (2026-12-25 新写, Py影视/碎光 type=3)
# 站点: 入口 https://www.xsys5.makeup/xsys/ 301 -> https://www.xsys5.skin/xsys/
#   2026-12-25 本机实测: 入口跳转正常, 落地域名被 Cloudflare 按本机出口 IP
#   拦截 (403 Attention Required, 移动/桌面/iPhone UA 与 Node 栈均同),
#   故本机无法抓到真实栏目/片单; 手机网络通常不受此拦截。
#   同族站 (rjsq 日久生情 / wmrq 完美人妻, 同日实测) 为 MacCMS 两种模板:
#     A) /vodtype/{tid}.html, 详情播放 /{id}.html, m3u8 在 textarea#__v3_u
#     B) /index.php/vod/type/id/{tid}/page/{pg}.html,
#        详情 /index.php/vod/detail/id/{id}.html,
#        播放 /index.php/vod/play/id/{id}/sid/1/nid/1.html 内 player_data
#   本源双模板自适应: 首页动态解析真实栏目导航 (过滤后), 分类/详情/搜索/
#   播放逐个试两种路径, 命中后记住模板; 入口跳转可发现新落地域名。
# 手机优化: 首页快照秒开+后台刷新、移动UA、单请求5秒/总12秒、
#   失败显示「加载失败: 原因」不空白、只缓存成功、域名轮换+入口跳转发现、
#   base.spider 三重import兜底、无requests降级urllib、extend可注入镜像域名。
# 过滤: 未成年/偷拍/乱伦/强奸/换脸/黑料流出 分类与标题一律不进壳。
import base64
import html as _html
import json
import re
import ssl
import threading
import time
import urllib.parse
import urllib.request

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
        try:
            import sys
            sys.path.append("../..")
            from base.spider import Spider as BaseSpider
        except Exception:
            class BaseSpider(object):
                def getProxyUrl(self):
                    return ""

BAD = re.compile(
    r"未成年|幼女|幼童|萝莉|少女|嫩妹|学生妹|学生|高三|高中|初中|小学"
    r"|女子高生|校服少女|清纯少女|嫩模少女"
    r"|偷拍|偷录|偷窥|针孔|更衣室|厕所偷|厕拍|酒店偷"
    r"|乱伦|强奸|迷奸|侵犯|母子|父女|兄妹|姐弟|继母|继父|继姐|继妹"
    r"|义母|义姐|义妹|岳母|儿媳|嫂子|小叔子|妈妈|爸爸|女儿|儿子"
    r"|姐姐.{0,24}弟弟|哥哥.{0,24}妹妹|母亲.{0,16}儿子|父亲.{0,16}女儿"
    r"|换脸|黑料|网曝|曝光流出|流出"
    r"|loli|lolita|teen|preteen|underage|jailbait|schoolgirl|incest"
    r"|stepmom|stepsister|stepbrother|stepmother|stepfather|voyeur|deepfake",
    re.I)

# 首页快照栏目: 同族站通用栏目兜底 (本机被 CF 拦, 未能实测本站栏目),
# 后台刷新抓到本站真实导航后立即覆盖; 抓不到时分类仍按 tid 双路径尝试。
SNAP_CLASSES = [
    ("20", "国产"), ("21", "华语"), ("26", "日韩"), ("27", "精品"),
    ("25", "中字"), ("34", "欧美"), ("28", "制服丝袜"), ("32", "口交颜射"),
    ("33", "捆绑调教"), ("35", "动漫"), ("38", "AI短剧"), ("24", "直播"),
    ("23", "探花"), ("29", "熟女人妻"),
]
HOME_PATHS = ["/xsys/", "/cn/home/web/", "/cn/home/web", "/"]


def _clean(text):
    return _html.unescape(re.sub(r"<[^>]+>", "", str(text or ""))).strip()


def _bad(text):
    return bool(text and BAD.search(str(text)))


class Spider(BaseSpider):
    HOSTS = ["https://www.xsys5.skin", "https://www.xsys5.makeup"]
    ENTRY = "https://www.xsys5.makeup/xsys/"
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    _classes = list(SNAP_CLASSES)
    _home_list = []
    _home_t = 0
    _refreshing = False
    _mode = ""          # 命中的模板: "a"=vodtype, "b"=index.php/vod
    _lock = threading.Lock()

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.hosts = list(self.HOSTS)
        self._sess = None
        if requests is not None:
            try:
                self._sess = requests.Session()
            except Exception:
                self._sess = None
        self.s = self.session = self.sess = self._sess

    # ---------- 基础 ----------
    def getName(self):
        return "xsys"

    def getDependence(self):
        return []

    def init(self, extend=""):
        try:
            ext = extend
            if isinstance(ext, str) and ext.strip().startswith("{"):
                ext = json.loads(ext)
            host = ""
            if isinstance(ext, dict):
                host = str(ext.get("host") or "").rstrip("/")
            elif isinstance(ext, str) and ext.strip().startswith("http"):
                host = ext.strip().rstrip("/")
            if host.startswith("http"):
                self.hosts = [host] + [h for h in self.hosts if h != host]
        except Exception:
            pass
        self._kick_refresh()
        return None

    def destroy(self):
        return None

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)", str(url or ""), re.I))

    def action(self, action=""):
        return ""

    def localProxy(self, param=None):
        return [404, "text/plain", b"not supported", {}]

    # ---------- 请求层: 单请求5秒, 总预算12秒 ----------
    def _raw_get(self, url, timeout):
        headers = {"User-Agent": self.UA, "Accept-Language": "zh-CN,zh;q=0.9",
                   "Accept": "text/html,application/xhtml+xml",
                   "Accept-Encoding": "gzip", "Referer": self.hosts[0] + "/xsys/"}
        if requests is not None:
            sess = requests.Session()  # 新连接, 避免复用连接在 CDN 上卡死
            r = sess.get(url, headers=headers,
                         timeout=(min(1.5, timeout), max(1.0, timeout - 1.5)),
                         verify=False, allow_redirects=True)
            if r.status_code != 200:
                raise IOError("HTTP %s%s" % (
                    r.status_code,
                    "(Cloudflare拦截,换网络/节点再试)"
                    if "Attention Required" in r.text[:2000] else ""))
            return r.text, r.url
        ctx = ssl._create_unverified_context()
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                import gzip
                raw = gzip.decompress(raw)
            return raw.decode("utf-8", "ignore"), resp.geturl()

    @staticmethod
    def _err(e):
        s = str(e) or e.__class__.__name__
        low = s.lower()
        if "timed out" in low or "timeout" in low:
            return "连接超时(站点慢或需换网络/节点)"
        if "name or service" in low or "getaddrinfo" in low or "nodename" in low:
            return "域名解析失败(换网络/节点再试)"
        return s[:120]

    def _get_paths(self, paths, deadline, need_cards=False):
        """依次试 paths x hosts; 返回 (html, host, path)。失败抛带原因异常。"""
        last = "无可用域名"
        tried_entry = False
        queue = [(self.hosts[0], p) for p in paths] + [(h, paths[0]) for h in list(self.hosts[1:])]
        idx = 0
        while idx < len(queue):
            host, path = queue[idx]
            idx += 1
            remain = deadline - time.time()
            if remain <= 0.3:
                break
            try:
                text, final = self._raw_get(host + path, min(5.0, remain))
                m = re.match(r"(https?://[^/]+)", final or "")
                if m and m.group(1) not in self.hosts:
                    self.hosts.insert(0, m.group(1))  # 跳转发现的新落地域名
                if len(text) < 500 or "Attention Required" in text[:2000]:
                    last = "%s 返回异常内容(可能被拦截)" % host
                    continue
                if need_cards and not self._cards(text):
                    last = "%s%s 无列表内容" % (host, path)
                    continue
                if host != self.hosts[0]:
                    self.hosts.remove(host)
                    self.hosts.insert(0, host)
                return text, host, path
            except Exception as e:
                last = "%s: %s" % (host, self._err(e))
            # 全部域名都失败时, 跟一次入口跳转发现新域名再试首个路径
            if idx >= len(queue) and not tried_entry:
                tried_entry = True
                remain = deadline - time.time()
                if remain > 1.0:
                    try:
                        _, final = self._raw_get(self.ENTRY, min(5.0, remain))
                        m = re.match(r"(https?://[^/]+)", final or "")
                        if m and m.group(1) not in self.hosts:
                            self.hosts.insert(0, m.group(1))
                            queue.append((m.group(1), paths[0]))
                    except Exception as e:
                        last = "入口跳转失败: %s" % self._err(e)
        raise IOError(last)

    # ---------- 解析 ----------
    def _cards(self, text):
        text = re.sub(r"<script.*?</script>", "", text or "", flags=re.S)
        out, seen = [], set()
        pat = re.compile(
            r'<a\b([^>]*href="([^"]*?(?:vod/(?:play|detail)/id/(\d+)|'
            r'vod(?:detail|play)/(\d+)|/(\d+)\.html)[^"]*)"[^>]*)>(.{0,900}?)</a>',
            re.S)
        for attrs, href, id1, id2, id3, chunk in pat.findall(text):
            vid = id1 or id2 or id3
            if not vid or vid in seen:
                continue
            tm = re.search(r'title="([^"]*)"', attrs)
            title = _clean(tm.group(1)) if tm else ""
            if not title:
                am = re.search(r'alt="([^"]*)"', chunk)
                title = _clean(am.group(1)) if am else ""
            if not title:
                title = _clean(chunk)
            # 导航/分页等短文本锚点不是卡片: 要求有图或标题足够长
            pic_m = re.search(
                r'(?:data-(?:echo|background|original|src)|src)="([^"]+)"', chunk)
            if not pic_m and len(title) < 6:
                continue
            if not title or _bad(title):
                continue
            seen.add(vid)
            pic = _html.unescape(pic_m.group(1)) if pic_m else ""
            if pic.startswith("//"):
                pic = "https:" + pic
            elif pic and not pic.startswith("http"):
                pic = urllib.parse.urljoin(self.hosts[0] + "/", pic)
            if "loading" in pic or "logo" in pic:
                pic = ""
            rem = re.search(
                r'(?:video-duration|pic-text|remarks|duration)[^>]*>([^<]+)<', chunk)
            out.append({"vod_id": vid, "vod_name": title, "vod_pic": pic,
                        "vod_remarks": _clean(rem.group(1)) if rem else ""})
        return out

    def _parse_nav(self, text):
        classes, seen = [], set()
        pats = [r'href="[^"]*/vodtype/(\d+)(?:-\d+)?\.html"[^>]*>([^<]+)</a>',
                r'href="[^"]*/vod/(?:type|show)/id/(\d+)(?:/[^"]*)?"[^>]*>([^<]+)</a>',
                r'href="[^"]*/vodshow/(\d+)[^"]*"[^>]*>([^<]+)</a>']
        for pat in pats:
            for tid, name in re.findall(pat, text or ""):
                name = _clean(name)
                if tid in seen or not name or len(name) > 12 or _bad(name):
                    continue
                seen.add(tid)
                classes.append((tid, name))
            if len(classes) >= 5:
                break
        return classes

    @staticmethod
    def _fail(msg):
        return {"vod_id": "err", "vod_name": "加载失败: " + msg,
                "vod_pic": "", "vod_remarks": "点开重试或换网络/节点"}

    @staticmethod
    def _pagecount(text, pg):
        pages = [int(x) for x in re.findall(r'/page/(\d+)\.html', text or "")]
        pages += [int(x) for x in re.findall(r'/vodtype/\d+-(\d+)\.html', text or "")]
        return max(pages) if pages else pg + 1

    # ---------- 首页: 快照秒开 + 后台刷新 ----------
    def _kick_refresh(self):
        now = time.time()
        with Spider._lock:
            if Spider._refreshing or now - Spider._home_t < 600:
                return
            Spider._refreshing = True

        def work():
            try:
                text, _, _ = self._get_paths(HOME_PATHS, time.time() + 12)
                classes = self._parse_nav(text)
                cards = self._cards(text)
                with Spider._lock:
                    if len(classes) >= 5:
                        Spider._classes = classes
                    if cards:
                        Spider._home_list = cards[:60]
                    Spider._home_t = time.time()  # 只缓存成功
            except Exception:
                pass
            finally:
                with Spider._lock:
                    Spider._refreshing = False

        try:
            threading.Thread(target=work, daemon=True).start()
        except Exception:
            with Spider._lock:
                Spider._refreshing = False

    def homeContent(self, filter=None):
        self._kick_refresh()
        return {"class": [{"type_id": t, "type_name": n}
                           for t, n in Spider._classes],
                "filters": {}, "list": list(Spider._home_list)}

    def homeVideoContent(self):
        self._kick_refresh()
        return {"list": list(Spider._home_list)}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        tid = str(tid or "").strip()
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        if not tid.isdigit():
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._fail("分类id无效")]}
        a = "/vodtype/%s.html" % tid if pg == 1 else "/vodtype/%s-%d.html" % (tid, pg)
        b = "/index.php/vod/type/id/%s/page/%d.html" % (tid, pg)
        c = "/index.php/vod/show/id/%s/page/%d.html" % (tid, pg)
        paths = [b, a, c] if Spider._mode == "b" else [a, b, c]
        try:
            text, _, hit = self._get_paths(paths, time.time() + 12, need_cards=True)
        except Exception as e:
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._fail(str(e))]}
        Spider._mode = "a" if hit.startswith("/vodtype") else "b"
        items = self._cards(text)[:90]
        if not items:
            items = [self._fail("分类页无可显示内容(已过滤或站方改版)")]
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": items}
        return {"page": pg, "pagecount": self._pagecount(text, pg),
                "limit": len(items), "total": len(items) * (pg + 1),
                "list": items}

    # ---------- 详情 / 播放 ----------
    def _extract_media(self, text):
        """从详情/播放页提取 m3u8/mp4 直链, 无则返回空串。"""
        if not text:
            return ""
        # 模板A: textarea#__v3_u
        m = re.search(r'id="__v3_u"[^>]*>([^<]+)<', text)
        raw = _html.unescape(m.group(1).strip()) if m else ""
        # 模板B: player_data / player_aaaa JSON (encrypt 0明文 1解码 2base64)
        if not raw:
            pm = re.search(r'player_(?:data|aaaa)\s*=\s*(\{.*?\})\s*</script>',
                           text, re.S)
            if pm:
                try:
                    obj = json.loads(pm.group(1))
                    u = str(obj.get("url") or "")
                    enc = str(obj.get("encrypt") or "0")
                    if enc == "1":
                        u = urllib.parse.unquote(u)
                    elif enc == "2":
                        u = base64.b64decode(u).decode("utf-8", "ignore")
                        u = urllib.parse.unquote(u)
                    raw = u
                except Exception:
                    raw = ""
        for cand in (raw, text.replace("\\/", "/")):
            mm = re.search(r"https?://[^\s\"'<>$#]+\.(?:m3u8|mp4)"
                           r"(?:\?[^\s\"'<>$#]*)?", cand or "", re.I)
            if mm and "ad" not in mm.group(0).split("/")[2]:
                return mm.group(0)
        return ""

    def _detail_paths(self, vid):
        a, b = "/%s.html" % vid, "/index.php/vod/detail/id/%s.html" % vid
        c = "/voddetail/%s.html" % vid
        return [b, a, c] if Spider._mode == "b" else [a, b, c]

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = vid.strip()
        m = re.search(r"(\d+)", vid)
        vid = m.group(1) if m else ""
        if not vid:
            return {"list": [{"vod_id": "err", "vod_name": "⚠ 加载失败",
                              "vod_pic": "", "vod_remarks": "",
                              "vod_content": "上一步请求失败(超时/被拦截/已过滤),返回重试即可。",
                              "vod_play_from": "提示", "vod_play_url": "重试$err"}]}
        try:
            text, _, hit = self._get_paths(self._detail_paths(vid),
                                           time.time() + 12)
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "⚠ 加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "",
                              "vod_content": "详情请求失败: %s" % e,
                              "vod_play_from": "提示", "vod_play_url": "重试$err"}]}
        Spider._mode = "a" if hit == "/%s.html" % vid else "b"
        tm = re.search(r"<title>(.*?)</title>", text, re.S)
        title = _clean(tm.group(1)) if tm else vid
        title = re.sub(r"^正在播放[:：]", "", title)
        title = re.split(r"\s*[-_|]\s*", title)[0].strip() or vid
        if _bad(title):
            return {"list": [{"vod_id": vid, "vod_name": "⚠ 该内容已过滤",
                              "vod_pic": "", "vod_remarks": "",
                              "vod_content": "命中过滤规则,不显示。",
                              "vod_play_from": "提示", "vod_play_url": "返回$err"}]}
        pic = ""
        pm = re.search(r'id="__v3_p"[^>]*>([^<]+)<', text)
        if pm:
            pic = _html.unescape(pm.group(1).strip())
        if not pic:
            om = re.search(r'property="og:image"[^>]+content="([^"]+)"', text)
            pic = _html.unescape(om.group(1)) if om else ""
        media = self._extract_media(text)
        play_id = media if media else vid  # 无直链时播放阶段再试播放页
        return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": pic,
                          "vod_remarks": "HD", "vod_content": title,
                          "vod_play_from": "线路1",
                          "vod_play_url": "播放$%s" % play_id}]}

    def playerContent(self, flag, ids, vipFlags=None):
        if isinstance(ids, (list, tuple)):
            pid = str(ids[0]) if ids else ""
        else:
            pid = str(ids or "")
        pid = pid.strip()
        header = {"User-Agent": self.UA, "Referer": self.hosts[0] + "/xsys/"}
        if pid.startswith("http"):
            return {"parse": 0, "jx": 0, "playUrl": "", "url": pid,
                    "header": header,
                    "format": "application/x-mpegURL" if ".m3u8" in pid else ""}
        if pid.isdigit():
            paths = ["/index.php/vod/play/id/%s/sid/1/nid/1.html" % pid,
                     "/vodplay/%s-1-1.html" % pid, "/%s.html" % pid]
            if Spider._mode == "a":
                paths = paths[::-1]
            try:
                text, _, _ = self._get_paths(paths, time.time() + 12)
                media = self._extract_media(text)
                if media:
                    return {"parse": 0, "jx": 0, "playUrl": "", "url": media,
                            "header": header,
                            "format": "application/x-mpegURL"
                            if ".m3u8" in media else ""}
                err = "播放页未找到直链"
            except Exception as e:
                err = str(e)
            return {"parse": 1, "jx": 0, "playUrl": "",
                    "url": self.hosts[0] + paths[0], "header": header,
                    "msg": "直链提取失败(%s),交壳嗅探" % err}
        return {"parse": 0, "jx": 0, "playUrl": "", "url": "",
                "header": header, "msg": "无可播放地址,请返回重试"}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        key = str(key or "").strip()
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        if not key or _bad(key):
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._fail("关键词为空或已过滤")]}
        q = urllib.parse.quote(key)
        paths = ["/s/%s.html" % q if pg == 1 else "/s/%s-%d.html" % (q, pg),
                 "/index.php/vod/search/wd/%s/page/%d.html" % (q, pg),
                 "/index.php/vod/search.html?wd=%s&page=%d" % (q, pg),
                 "/vodsearch/%s.html" % q]
        if Spider._mode == "b":
            paths = paths[1:] + paths[:1]
        try:
            text, _, _ = self._get_paths(paths, time.time() + 12, need_cards=True)
        except Exception as e:
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._fail(str(e))]}
        items = self._cards(text)[:90]
        if not items:
            items = [self._fail("没搜到可显示内容")]
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": items}
        return {"page": pg, "pagecount": self._pagecount(text, pg),
                "limit": len(items), "total": len(items) * (pg + 1),
                "list": items}
