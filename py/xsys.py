# -*- coding: utf-8 -*-
# xsys 源 (2026-12-25 新写, 2026-12-25 晚修复版, Py影视/碎光 type=3)
# 站点: 入口 https://www.xsys5.makeup/xsys/ 曾 301 -> https://www.xsys5.skin/xsys/
# 本机实测 (2026-12-25 22:52): 两域名均被 Cloudflare 按本机出口 IP 拦
#   (403 Attention Required), 入口 https 还出现 TLS 握手超时; 故本机仍
#   抓不到真实栏目/片单, 无法在本机验证 category/detail/player 真实数据,
#   也无法确认本站真实栏目构成 (快照栏目来自同族站 rjsq/wmrq 通用栏目,
#   其中无未成年/偷拍/乱伦类目; 本源对该三类分类与标题强过滤)。
# 同族站为 MacCMS 两种模板, 本源双模板自适应:
#   A) /vodtype/{tid}.html, 详情播放 /{id}.html, m3u8 在 textarea#__v3_u
#   B) /index.php/vod/type/id/{tid}/page/{pg}.html,
#      详情 /index.php/vod/detail/id/{id}.html,
#      播放 /index.php/vod/play/id/{id}/sid/1/nid/1.html 内 player_data
#
# 本次修复 (针对手机加载不出来/空白):
#   1. 纯标准库 urllib, 彻底去掉 requests 优先路径 (旧版 requests
#      connect 超时只有 1.5 秒, 手机网络/CF TLS 握手很容易超时;
#      且每请求新建 Session)。无任何第三方依赖。
#   2. 首页不再返回空 list: 旧版快照只有栏目、list=[] 且只靠后台线程
#      刷新, 壳不会重绘, 手机上就是一直空白。现: 首次进首页同步抓取
#      (总预算 8 秒, 单请求 <=5 秒) 拿到真实列表或明确失败原因卡;
#      之后快照秒开 + 后台刷新; 失败结果缓存 60 秒, 避免
#      homeContent/homeVideoContent 连调两次重复抓取卡两遍。
#   3. 域名轮换改交错尝试: 旧版先把一个域名的全部路径试完才轮到
#      第二域名, 第一域名挂起时预算耗尽、第二域名没机会。现按
#      路径优先交错两域名; 某域名命中 Cloudflare 403 后本轮跳过其
#      其余路径, 不浪费预算。入口域名 makeup 排第一 (Avery 给的入口),
#      落地域名 skin 第二; 成功域名提升为首选并记在类变量上
#      (壳可能每调用新建实例, 实例变量记不住)。
#   4. urllib 的 HTTPError 读出响应体判 Cloudflare 并给出中文原因;
#      失败 (含 403 跳转) 时仍从 final URL 学习新落地域名。
#   5. 移动 UA、单请求 5 秒、总预算分类/详情/搜索/播放 9 秒;
#      所有失败都返回「加载失败: 原因」卡片, 不返回空白。
#   6. base.spider 多重 import 兜底, 无 base 时也能独立运行。
#   7. 强过滤未成年/偷拍/乱伦 (及强奸/换脸/黑料流出) 分类与标题。
import base64
import gzip
import html as _html
import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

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
            try:
                from spider import Spider as BaseSpider
            except Exception:
                class BaseSpider(object):
                    def getProxyUrl(self):
                        return ""

BAD = re.compile(
    # 未成年
    r"未成年|未满\s*1[0-7]\s*岁|1[0-7]\s*岁以下|幼女|幼童|儿童|萝莉|少女"
    r"|嫩妹|学生妹|女学生|中学生|小学生|高中生|女高中|高三|高中|初中|小学"
    r"|女子高生|校服少女|清纯少女|嫩模少女|\bJK\b"
    # 偷拍
    r"|偷拍|偷录|偷窥|暗拍|偷摄|盗摄|针孔|更衣室|浴室偷|厕所偷|厕拍|酒店偷"
    r"|摄像头偷|偷装摄像头"
    # 乱伦 / 近亲
    r"|乱伦|近亲|强奸|迷奸|侵犯|母子|父女|兄妹|姐弟|继母|继父|继姐|继妹"
    r"|义母|义姐|义妹|岳母|儿媳|嫂子|小叔子|妈妈|爸爸|女儿|儿子"
    r"|姐姐.{0,24}弟弟|哥哥.{0,24}妹妹|母亲.{0,16}儿子|父亲.{0,16}女儿"
    # 其他不进壳
    r"|换脸|黑料|网曝|曝光流出|流出"
    r"|loli|lolita|teen|preteen|underage|jailbait|schoolgirl|school\s*girl"
    r"|incest|stepmom|stepsister|stepbrother|stepmother|stepfather"
    r"|voyeur|deepfake|\bminor\b|\bchild\b",
    re.I)

# 首页快照栏目: 同族站通用栏目兜底 (本机被 CF 拦, 未能实测本站栏目),
# 抓到本站真实导航后立即覆盖; 抓不到时分类仍按 tid 双路径尝试。
SNAP_CLASSES = [
    ("20", "国产"), ("21", "华语"), ("26", "日韩"), ("27", "精品"),
    ("25", "中字"), ("34", "欧美"), ("28", "制服丝袜"), ("32", "口交颜射"),
    ("33", "捆绑调教"), ("35", "动漫"), ("38", "AI短剧"), ("24", "直播"),
    ("23", "探花"), ("29", "熟女人妻"),
]
HOME_PATHS = ["/xsys/", "/"]
CF_MARKS = ("Attention Required", "Just a moment", "cf-challenge",
            "challenge-platform", "Cloudflare")


def _clean(text):
    return _html.unescape(re.sub(r"<[^>]+>", "", str(text or ""))).strip()


def _bad(text):
    return bool(text and BAD.search(str(text)))


class _FetchError(IOError):
    """带 final URL 的请求失败, 便于从跳转中学习新域名。"""

    def __init__(self, msg, final=""):
        super().__init__(msg)
        self.final = final or ""


class Spider(BaseSpider):
    # 入口域名在前, 已知落地域名在后; 成功域名会被提升到最前。
    HOSTS = ["https://www.xsys5.makeup", "https://www.xsys5.skin"]
    ENTRY = "https://www.xsys5.makeup/xsys/"
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    # 类变量缓存: 壳可能每次调用新建实例, 只有类变量能跨调用保留。
    _hosts = list(HOSTS)
    _classes = list(SNAP_CLASSES)
    _home_list = []
    _home_err = ""
    _home_t = 0          # 上次首页抓取成功时间
    _home_fail_t = 0     # 上次首页抓取失败时间
    _refreshing = False
    _refresh_t = 0
    _mode = ""           # 命中的模板: "a"=vodtype, "b"=index.php/vod
    _lock = threading.Lock()

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.hosts = Spider._hosts
        self.s = self.session = self.sess = None  # 纯 urllib, 无 session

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
                with Spider._lock:
                    Spider._hosts = [host] + [h for h in Spider._hosts
                                               if h != host]
                    self.hosts = Spider._hosts
        except Exception:
            pass
        return None

    def destroy(self):
        return None

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)",
                              str(url or ""), re.I))

    def action(self, action=""):
        return ""

    def localProxy(self, param=None):
        return [404, "text/plain", b"not supported", {}]

    # ---------- 请求层: 纯 urllib, 单请求 <=5 秒 ----------
    def _raw_get(self, url, timeout):
        origin = re.match(r"(https?://[^/]+)", url)
        referer = (origin.group(1) if origin else self.hosts[0]) + "/xsys/"
        headers = {"User-Agent": self.UA,
                   "Accept-Language": "zh-CN,zh;q=0.9",
                   "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                   "Accept-Encoding": "gzip, deflate",
                   "Referer": referer,
                   "Connection": "close"}
        try:
            ctx = ssl._create_unverified_context()
        except Exception:
            ctx = None
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=max(0.5, timeout),
                                        context=ctx) as resp:
                raw = resp.read(2_000_000)
                enc = (resp.headers.get("Content-Encoding") or "").lower()
                final = resp.geturl()
                ctype = resp.headers.get("Content-Type") or ""
        except urllib.error.HTTPError as e:
            final = ""
            try:
                final = e.geturl() or ""
            except Exception:
                final = getattr(e, "url", "") or ""
            body = b""
            try:
                body = e.read(65536) or b""
            except Exception:
                pass
            text = body.decode("utf-8", "ignore")
            hdrs = {}
            try:
                hdrs = {k.lower(): v for k, v in (e.headers or {}).items()}
            except Exception:
                pass
            is_cf = (hdrs.get("server", "").lower() == "cloudflare"
                     or "cf-ray" in hdrs
                     or any(m in text for m in CF_MARKS))
            if e.code in (403, 429, 503) and is_cf:
                raise _FetchError(
                    "HTTP %s Cloudflare拦截(换网络/节点再试)" % e.code, final)
            raise _FetchError("HTTP %s" % e.code, final)
        except Exception as e:
            raise _FetchError(self._err(e), url)
        try:
            if "gzip" in enc:
                raw = gzip.decompress(raw)
            elif "deflate" in enc:
                raw = zlib.decompress(raw)
        except Exception:
            pass
        charset = "utf-8"
        m = re.search(r"charset=([\w-]+)", ctype, re.I)
        if m:
            charset = m.group(1)
        try:
            text = raw.decode(charset, "ignore")
        except Exception:
            text = raw.decode("utf-8", "ignore")
        if text.count("\ufffd") > 50:  # 编码猜错时换 GB 系再解
            alt = raw.decode("gb18030", "ignore")
            if alt.count("\ufffd") < text.count("\ufffd"):
                text = alt
        return text, final

    @staticmethod
    def _err(e):
        s = str(e) or e.__class__.__name__
        low = s.lower()
        if "timed out" in low or "timeout" in low or "handshake" in low:
            return "连接超时(站点慢或需换网络/节点)"
        if ("name or service" in low or "getaddrinfo" in low
                or "nodename" in low or "name resolution" in low):
            return "域名解析失败(换网络/节点再试)"
        if "certificate" in low or "ssl" in low:
            return "TLS握手失败(换网络/节点再试)"
        if "refused" in low:
            return "连接被拒绝(换网络/节点再试)"
        if "remote end closed" in low or "connection reset" in low:
            return "连接被站点关闭(可能被拦截,换网络/节点再试)"
        return s[:120]

    def _learn_host(self, final):
        m = re.match(r"(https?://[^/]+)", final or "")
        if m and m.group(1) not in Spider._hosts:
            with Spider._lock:
                if m.group(1) not in Spider._hosts:
                    Spider._hosts.insert(0, m.group(1))
                    self.hosts = Spider._hosts
            return m.group(1)
        return ""

    def _promote(self, host):
        with Spider._lock:
            if host in Spider._hosts and Spider._hosts[0] != host:
                Spider._hosts.remove(host)
                Spider._hosts.insert(0, host)
                self.hosts = Spider._hosts

    def _get_paths(self, paths, deadline, need_cards=False):
        """路径优先交错试各域名; 返回 (html, host, path)。失败抛带原因异常。"""
        hosts = list(Spider._hosts)
        queue = [(h, p) for p in paths for h in hosts]
        tried_urls = set()
        blocked = set()   # 本轮命中 CF 403 的域名, 跳过其其余路径
        reasons = []
        idx = 0
        while idx < len(queue):
            host, path = queue[idx]
            idx += 1
            if host in blocked or (host + path) in tried_urls:
                continue
            remain = deadline - time.time()
            if remain <= 0.8:
                break
            tried_urls.add(host + path)
            try:
                text, final = self._raw_get(host + path, min(5.0, remain))
                self._learn_host(final)
                if len(text) < 500 or any(m in text[:20000]
                                           for m in CF_MARKS[:4]):
                    reasons.append("%s 返回拦截/异常页" % host)
                    blocked.add(host)
                    continue
                if need_cards and not self._cards(text):
                    reasons.append("%s%s 无列表内容" % (host, path))
                    continue
                self._promote(host)
                return text, host, path
            except _FetchError as e:
                new_host = self._learn_host(e.final)
                if new_host and (new_host, paths[0]) not in queue:
                    queue.append((new_host, paths[0]))
                if "Cloudflare" in str(e):
                    blocked.add(host)
                reasons.append("%s: %s" % (host, e))
            except Exception as e:
                reasons.append("%s: %s" % (host, self._err(e)))
            # 全部失败后跟一次入口跳转发现新域名 (入口未试过时)
            entry_host = re.match(r"(https?://[^/]+)", self.ENTRY).group(1)
            if (idx >= len(queue) and self.ENTRY not in tried_urls
                    and entry_host not in blocked
                    and len(blocked) < len(hosts)):
                remain = deadline - time.time()
                if remain > 1.0:
                    tried_urls.add(self.ENTRY)
                    try:
                        text, final = self._raw_get(self.ENTRY,
                                                    min(5.0, remain))
                        new_host = self._learn_host(final)
                        if new_host:
                            queue.append((new_host, paths[0]))
                        elif paths[0] == "/xsys/" and len(text) >= 500:
                            return text, Spider._hosts[0], "/xsys/"
                    except _FetchError as e:
                        new_host = self._learn_host(e.final)
                        if new_host:
                            queue.append((new_host, paths[0]))
                        else:
                            reasons.append("入口跳转失败: %s" % e)
                    except Exception as e:
                        reasons.append("入口跳转失败: %s" % self._err(e))
        # 去重后拼原因, 截断避免卡片标题过长
        seen, uniq = set(), []
        for r in reasons:
            if r not in seen:
                seen.add(r)
                uniq.append(r)
        raise IOError("; ".join(uniq)[:180] or "无可用域名")

    # ---------- 解析 ----------
    def _cards(self, text):
        text = re.sub(r"<script.*?</script>", "", text or "", flags=re.S)
        out, seen = [], set()
        pat = re.compile(
            r'<a\b([^>]*href=["\']([^"\']*?(?:vod/(?:play|detail)/id/(\d+)'
            r'|vod(?:detail|play)/(\d+)|/(\d+)\.html)[^"\']*)["\'][^>]*)>'
            r'(.{0,900}?)</a>', re.S)
        for attrs, href, id1, id2, id3, chunk in pat.findall(text):
            vid = id1 or id2 or id3
            if not vid or vid in seen:
                continue
            if re.search(r"vodtype|vodshow|vodsearch|/type/id/|/show/id/"
                         r"|/search", href):
                continue
            tm = re.search(r'title=["\']([^"\']*)["\']', attrs)
            title = _clean(tm.group(1)) if tm else ""
            if not title:
                am = re.search(r'alt=["\']([^"\']*)["\']', chunk)
                title = _clean(am.group(1)) if am else ""
            if not title:
                title = _clean(chunk)
            title = title[:120]
            pic_m = re.search(
                r'(?:data-(?:echo|background|original|src)|src)'
                r'=["\']([^"\']+)["\']', chunk)
            # 导航/分页等短文本锚点不是卡片: 要求有图或标题足够长
            if not pic_m and len(title) < 6:
                continue
            if not title or _bad(title):
                continue
            seen.add(vid)
            pic = _html.unescape(pic_m.group(1)) if pic_m else ""
            if pic.startswith("//"):
                pic = "https:" + pic
            elif pic and not pic.startswith("http"):
                pic = urllib.parse.urljoin(Spider._hosts[0] + "/", pic)
            if "loading" in pic or "logo" in pic or "placeholder" in pic:
                pic = ""
            rem = re.search(
                r'(?:video-duration|pic-text|remarks|duration)[^>]*>([^<]+)<',
                chunk)
            out.append({"vod_id": vid, "vod_name": title, "vod_pic": pic,
                        "vod_remarks": _clean(rem.group(1)) if rem else ""})
        return out

    def _parse_nav(self, text):
        classes, seen = [], set()
        pats = [r'href=["\'][^"\']*/vodtype/(\d+)(?:-\d+)?\.html["\']'
                r'[^>]*>([^<]+)</a>',
                r'href=["\'][^"\']*/vod/(?:type|show)/id/(\d+)'
                r'(?:/[^"\']*)?["\'][^>]*>([^<]+)</a>',
                r'href=["\'][^"\']*/vodshow/(\d+)[^"\']*["\'][^>]*>([^<]+)</a>']
        for pat in pats:
            for tid, name in re.findall(pat, text or ""):
                name = _clean(name)
                if (tid in seen or not name or len(name) > 12
                        or _bad(name)):
                    continue
                seen.add(tid)
                classes.append((tid, name))
            if len(classes) >= 5:
                break
        return classes[:30]

    @staticmethod
    def _fail(msg):
        return {"vod_id": "err", "vod_name": "加载失败: " + str(msg),
                "vod_pic": "", "vod_remarks": "点分类重试或换网络/节点"}

    @staticmethod
    def _pagecount(text, pg):
        pages = [int(x) for x in re.findall(r"/page/(\d+)\.html", text or "")]
        pages += [int(x) for x in
                  re.findall(r"/vodtype/\d+-(\d+)\.html", text or "")]
        return max(pages) if pages else pg + 1

    # ---------- 首页: 快照秒开 + 首次同步抓取 + 后台刷新 ----------
    def _fetch_home(self, deadline):
        """抓首页并更新缓存; 返回 True/False, 失败原因记入 _home_err。"""
        try:
            text, _, _ = self._get_paths(HOME_PATHS, deadline)
            classes = self._parse_nav(text)
            cards = self._cards(text)
            with Spider._lock:
                if len(classes) >= 5:
                    Spider._classes = classes
                if cards:
                    Spider._home_list = cards[:60]
                Spider._home_t = time.time()
                Spider._home_err = "" if cards else "首页无可显示内容(已过滤或站方改版)"
                if not cards:
                    Spider._home_fail_t = time.time()
            return bool(cards)
        except Exception as e:
            with Spider._lock:
                Spider._home_err = str(e)
                Spider._home_fail_t = time.time()
            return False

    def _kick_refresh(self):
        now = time.time()
        with Spider._lock:
            if Spider._refreshing and now - Spider._refresh_t < 15:
                return
            if Spider._home_list and now - Spider._home_t < 600:
                return
            if not Spider._home_list and now - Spider._home_fail_t < 60:
                return
            Spider._refreshing = True
            Spider._refresh_t = now

        def work():
            try:
                self._fetch_home(time.time() + 10)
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

    def _home_list_or_fail(self):
        """有缓存秒开; 无缓存首次同步抓 (<=8 秒); 失败给原因卡不空白。"""
        if Spider._home_list:
            self._kick_refresh()
            return list(Spider._home_list)
        if time.time() - Spider._home_fail_t < 60 and Spider._home_err:
            self._kick_refresh()
            return [self._fail(Spider._home_err)]
        # 首次: 同步抓取, 避免旧版空 list + 后台线程不重绘的空白首页。
        # 若后台刷新正在跑, 等它最多 8 秒, 不重复发请求。
        if Spider._refreshing and time.time() - Spider._refresh_t < 15:
            end = time.time() + 8
            while Spider._refreshing and time.time() < end:
                time.sleep(0.1)
        else:
            with Spider._lock:
                Spider._refreshing = True
                Spider._refresh_t = time.time()
            try:
                self._fetch_home(time.time() + 8)
            finally:
                with Spider._lock:
                    Spider._refreshing = False
        if Spider._home_list:
            return list(Spider._home_list)
        return [self._fail(Spider._home_err or "首页抓取失败")]

    def homeContent(self, filter=None):
        lst = self._home_list_or_fail()
        return {"class": [{"type_id": t, "type_name": n}
                           for t, n in Spider._classes],
                "filters": {}, "list": lst}

    def homeVideoContent(self):
        return {"list": self._home_list_or_fail()}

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
        a = ("/vodtype/%s.html" % tid if pg == 1
             else "/vodtype/%s-%d.html" % (tid, pg))
        b = "/index.php/vod/type/id/%s/page/%d.html" % (tid, pg)
        c = "/index.php/vod/show/id/%s/page/%d.html" % (tid, pg)
        paths = [b, a, c] if Spider._mode == "b" else [a, b, c]
        try:
            text, _, hit = self._get_paths(paths, time.time() + 9,
                                           need_cards=True)
        except Exception as e:
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._fail(str(e))]}
        Spider._mode = "a" if hit.startswith("/vodtype") else "b"
        items = self._cards(text)[:90]
        if not items:
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._fail("分类页无可显示内容(已过滤或站方改版)")]}
        pc = self._pagecount(text, pg)
        return {"page": pg, "pagecount": pc, "limit": len(items),
                "total": len(items) * pc, "list": items}

    # ---------- 详情 / 播放 ----------
    def _extract_media(self, text):
        """从详情/播放页提取 m3u8/mp4 直链, 无则返回空串。"""
        if not text:
            return ""
        m = re.search(r'id="__v3_u"[^>]*>([^<]+)<', text)
        raw = _html.unescape(m.group(1).strip()) if m else ""
        if not raw:
            pm = re.search(r"player_(?:data|aaaa)\s*=\s*(\{.*?\})\s*</script>",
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

    @staticmethod
    def _detail_fail(vid, msg):
        return {"list": [{"vod_id": vid or "err",
                          "vod_name": "⚠ 加载失败: %s" % msg,
                          "vod_pic": "", "vod_remarks": "",
                          "vod_content": "请求失败: %s。返回重试或换网络/节点。" % msg,
                          "vod_play_from": "提示", "vod_play_url": "重试$err"}]}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        m = re.search(r"(\d+)", vid.strip())
        vid = m.group(1) if m else ""
        if not vid:
            return self._detail_fail(
                "err", "上一步请求失败(超时/被拦截/已过滤),返回重试即可")
        try:
            text, _, hit = self._get_paths(self._detail_paths(vid),
                                           time.time() + 9)
        except Exception as e:
            return self._detail_fail(vid, str(e))
        Spider._mode = "a" if hit == "/%s.html" % vid else "b"
        tm = re.search(r"<title>(.*?)</title>", text, re.S)
        title = _clean(tm.group(1)) if tm else vid
        title = re.sub(r"^正在播放[:：]", "", title)
        title = re.split(r"\s*[-_|]\s*", title)[0].strip() or vid
        if _bad(title):
            return {"list": [{"vod_id": vid, "vod_name": "⚠ 该内容已过滤",
                              "vod_pic": "", "vod_remarks": "",
                              "vod_content": "命中过滤规则,不显示。",
                              "vod_play_from": "提示",
                              "vod_play_url": "返回$err"}]}
        pic = ""
        pm = re.search(r'id="__v3_p"[^>]*>([^<]+)<', text)
        if pm:
            pic = _html.unescape(pm.group(1).strip())
        if not pic:
            om = re.search(r'property="og:image"[^>]+content="([^"]+)"', text)
            pic = _html.unescape(om.group(1)) if om else ""
        media = self._extract_media(text)
        play_id = media if media else vid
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
        header = {"User-Agent": self.UA,
                  "Referer": Spider._hosts[0] + "/xsys/"}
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
                text, _, _ = self._get_paths(paths, time.time() + 9)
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
                    "url": Spider._hosts[0] + paths[0], "header": header,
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
            text, _, _ = self._get_paths(paths, time.time() + 9,
                                         need_cards=True)
        except Exception as e:
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._fail(str(e))]}
        items = self._cards(text)[:90]
        if not items:
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._fail("没搜到可显示内容")]}
        pc = self._pagecount(text, pg)
        return {"page": pg, "pagecount": pc, "limit": len(items),
                "total": len(items) * pc, "list": items}
