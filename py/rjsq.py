# -*- coding: utf-8 -*-
# 日久生情源 (2026-12-25 实测新写, Py影视/碎光 type=3)
# 站点: 入口 https://aej.rjsq2.skin/rjsq/ 301 -> https://shm.rjsq6.lat/rjsq/
#   MacCMS v10 移动模板, 真实路径前缀 /cn/home/web
#   分类 /index.php/vod/type/id/{tid}/page/{pg}.html (每页约99条)
#   排序 /index.php/vod/show/by/{time|hits|score}/id/{tid}/page/{pg}.html
#   详情 /index.php/vod/detail/id/{id}.html
#   播放 /index.php/vod/play/id/{id}/sid/{sid}/nid/{nid}.html
#        页内 player_data JSON, encrypt=0, url 为 m3u8 直链 (实测可拉清单)
#   搜索 /index.php/vod/search/wd/{词}/page/{pg}.html
#   卡片: a[href*=vod/play/id/N] title=片名, data-echo/data-background=封面
# 手机优化: 首页快照秒开+后台刷新、移动UA、单请求5秒/总10秒、
#   失败显示「加载失败: 原因」不空白、只缓存成功、域名顺序轮换+入口跳转发现、
#   base.spider 三重import兜底、extend可注入镜像域名。
# 2026-12-25 修复版: 纯标准库 urllib (去掉 requests 依赖)。
#   原版 requests 优先且 trust_env=False、失败不降级: 手机壳里 requests
#   路径一挂 (SSL/代理/版本问题) 分类详情播放全失败。现 urllib 单路径,
#   先走环境代理 (无环境代理时即直连), 快速失败再试直连; 不再双域名
#   线程竞速 (壳超时/线程兼容风险), 主域名优先顺序试, 总预算10秒。
# 过滤: 未成年/偷拍/乱伦/强奸 分类与标题 (强奸乱伦、嫩妹少女两栏不进壳)。
import base64
import gzip
import html as _html
import json
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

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
    r"未成年|幼女|萝莉|少女|嫩妹|学生|高三|高中|初中|女子高生|校服少女"
    r"|偷拍|偷录|针孔|更衣室|厕所偷|酒店偷"
    r"|乱伦|强奸|母子|父女|兄妹|姐弟|继母|继父|继姐|继妹|义母|义姐|义妹"
    r"|岳母|儿媳|嫂子|小叔子|妈妈|爸爸|女儿|儿子"
    r"|姐姐.{0,24}弟弟|哥哥.{0,24}妹妹|母亲.{0,16}儿子|父亲.{0,16}女儿"
    r"|loli|lolita|teen|preteen|underage|jailbait|schoolgirl|incest"
    r"|stepmom|stepsister|stepbrother|stepmother|stepfather|voyeur",
    re.I)

# 官网19栏, 过滤 强奸乱伦(31)/嫩妹少女(30) 后17栏
CLASSES = [
    ("25", "精选字幕"), ("21", "国产大片"), ("20", "华人自拍"),
    ("26", "亚洲无码"), ("34", "欧美大片"), ("38", "成人AI短剧"),
    ("32", "口交颜射"), ("22", "吃瓜黑料"), ("23", "探花约炮"),
    ("27", "女优精品"), ("33", "捆绑调教"), ("35", "二次元动漫"),
    ("29", "熟女人妻"), ("37", "明星换脸"), ("36", "三级电影"),
    ("24", "直播大秀"), ("28", "制服丝袜"),
]

# 首页快照 (2026-12-25 实测抓取, 已过滤) 秒开用, 后台刷新覆盖
SNAP = [
 {
  "vod_id": "1228333",
  "vod_name": "《鱿鱼黄戏》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261021-1/dcc2e359628ec1d794fc1324b012f3fc.jpg",
  "vod_remarks": ""
 },
 {
  "vod_id": "1221125",
  "vod_name": "《韵母攻略第二季》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261215-1/d2a70aaab2b26d6a5cd9451cb411b15e.jpg",
  "vod_remarks": ""
 },
 {
  "vod_id": "1228323",
  "vod_name": "《性爱启蒙》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261113-1/97fc8f8a5ddb3a32171a000e007516ab.jpg",
  "vod_remarks": ""
 },
 {
  "vod_id": "1228993",
  "vod_name": "精油SPA 按摩女技师被顾客强行拉下海 下",
  "vod_pic": "https://ybmaokljhq.com/20261221/HNPllbtL/1.jpg",
  "vod_remarks": "12-24"
 },
 {
  "vod_id": "1228311",
  "vod_name": "《只要不发射就爆炸》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261221-1/7326ea739813d15d5009d750b08be66b.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1228343",
  "vod_name": "《熟女自助餐》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261113-1/0254474e160fa7fa2a500b9625d538d8.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1220609",
  "vod_name": "《恋综肉蒲记》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261221-1/daf427c2de09af1421ae004daae54820.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1228991",
  "vod_name": "“爽吗刺激不快点”精彩对话，约炮PUA大神网撩结识的眼镜反差御姐，还会给毒龙家里肏完跑到楼顶露天啪啪颜射，说精液好腥啊",
  "vod_pic": "https://fqjpg12.top/upload/vod/20261223-1/f004be59e112e1cf3a18f6ae453eb663.png",
  "vod_remarks": "12-24"
 },
 {
  "vod_id": "1228329",
  "vod_name": "《双面欲镜》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261126-1/432aafdb5106b238c1068200a8af05d7.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1220865",
  "vod_name": "《一场意想不到的自驾旅行》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261119-1/57f155f5856fdf60a57357dd6f76b088.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1228341",
  "vod_name": "《温柔反击指南》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261113-1/6cb0a81e598781786f95b0c059356e0e.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1221379",
  "vod_name": "《人妻攻略》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261113-1/b9b4002a13bca489fa931aa3162ed901.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1224453",
  "vod_name": "《沈腾林允秘密情事》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261211-1/1939de3cdd14bfcdb30bc47ebd7dedd8.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1222145",
  "vod_name": "《性转水浒》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261205-1/b84ee1a38911abd39897ad9b3e6a42d1.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1222401",
  "vod_name": "《泰式按摩挑战》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261119-1/72f3528600eff82e822bc45912ed42ab.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1220097",
  "vod_name": "《开局壮阳神功》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261113-1/258a72200119f8a9f89166a0aa3a7c10.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1228803",
  "vod_name": "《与师姐一同修炼 朝夕相处情愫暗生》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261222-1/4244f1fed45deeed5bdfcaf9f9bfb714.jpg",
  "vod_remarks": "12-24"
 },
 {
  "vod_id": "1219841",
  "vod_name": "《荒岛邂逅女明星 命运安排的重逢让求生旅程迎来关键变化》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261111-1/4a23343504910a7b4694a7d98c812194.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1228953",
  "vod_name": "《圣诞树上的飞机杯》",
  "vod_pic": "https://98jpg1.vip/upload/vod/20261223-1/b9703fc778b291e3a193521b785e9dca.jpg",
  "vod_remarks": "12-24"
 },
 {
  "vod_id": "1228345",
  "vod_name": "《锁情咒》",
  "vod_pic": "https://jp98jpg5.bar/upload/vod/20261114-1/1c0f16d63eb1467e0a1ceec1c82cf51c.jpg",
  "vod_remarks": "12-23"
 },
 {
  "vod_id": "1229869",
  "vod_name": "醉酒的滋味来一炮真爽",
  "vod_pic": "https://lfwyxiwxwx.com/20261223/Tt8zEg48/1.jpg",
  "vod_remarks": "12-25"
 },
 {
  "vod_id": "1229867",
  "vod_name": "最强户外漏出",
  "vod_pic": "https://guzwiayz.com/20261223/IrN3qvN1/1.jpg",
  "vod_remarks": "12-25"
 },
 {
  "vod_id": "1229865",
  "vod_name": "手指抽插是不是看的更明显一些",
  "vod_pic": "https://aliyun.cctv05.com/i/a1002700.jpg",
  "vod_remarks": "12-25"
 },
 {
  "vod_id": "1229863",
  "vod_name": "【NicoLove】和自己一起玩，但最终射精在我身上",
  "vod_pic": "https://img.omutf.com/upload/vod/20261224-1/46e10ecee4dd313e1474d695481f609d.jpg",
  "vod_remarks": "12-25"
 }
]


class Spider(BaseSpider):
    HOSTS = ["https://shm.rjsq6.lat", "https://aej.rjsq2.skin"]
    ENTRY = "https://aej.rjsq2.skin/rjsq/"
    PREFIX = "/cn/home/web"
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    _home_cache = None
    _home_t = 0
    _refreshing = False

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.hosts = list(self.HOSTS)
        # 纯标准库 urllib: 一个走环境代理 (手机无环境代理时等同直连),
        # 一个强制直连作快速失败时的兜底。SSL 不校验 (站点证书链不稳)。
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        self._opener_env = urllib.request.build_opener(
            urllib.request.ProxyHandler(),
            urllib.request.HTTPSHandler(context=ctx))
        self._opener_direct = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=ctx))
        self._has_env_proxy = bool(
            os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
            or os.environ.get("all_proxy") or os.environ.get("ALL_PROXY"))

    # ---------- 基础 ----------
    def getName(self):
        return "日久生情"

    def getDependence(self):
        return []

    def init(self, extend=""):
        try:
            ext = extend
            if isinstance(ext, str) and ext.strip().startswith("{"):
                ext = json.loads(ext)
            if isinstance(ext, dict):
                host = str(ext.get("host") or "").rstrip("/")
                if host.startswith("http"):
                    self.hosts = [host] + [h for h in self.hosts if h != host]
            elif isinstance(ext, str) and ext.strip().startswith("http"):
                host = ext.strip().rstrip("/")
                self.hosts = [host] + [h for h in self.hosts if h != host]
        except Exception:
            pass
        return None

    def destroy(self):
        return None

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)", str(url or ""), re.I))

    def action(self, action):
        return ""

    def localProxy(self, param):
        return [404, "text/plain", b"not supported", {}]

    # ---------- 请求层: 纯urllib, 单请求5秒, 总预算10秒, 域名顺序轮换 ----------
    def _open_once(self, opener, url, timeout):
        headers = {"User-Agent": self.UA,
                   "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                   "Accept-Language": "zh-CN,zh;q=0.9",
                   "Accept-Encoding": "gzip",
                   "Referer": self.hosts[0] + "/"}
        req = urllib.request.Request(url, headers=headers)
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(3000000)
            enc = (resp.headers.get("Content-Encoding") or "").lower()
            if "gzip" in enc or raw[:2] == b"\x1f\x8b":
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            return raw.decode("utf-8", "ignore"), resp.geturl()

    def _raw_get(self, url, timeout):
        """先环境代理 opener (手机无环境代理=直连); 快速失败且有环境
        代理时再试直连。HTTP 错误码直接抛带码原因。"""
        t0 = time.time()
        try:
            return self._open_once(self._opener_env, url, timeout)
        except urllib.error.HTTPError as e:
            raise IOError("HTTP %s" % e.code)
        except Exception as e:
            remain = timeout - (time.time() - t0)
            if self._has_env_proxy and remain > 0.5 and time.time() - t0 < 2.0:
                try:
                    return self._open_once(self._opener_direct, url, remain)
                except urllib.error.HTTPError as e2:
                    raise IOError("HTTP %s" % e2.code)
            raise

    def _get(self, path, deadline):
        """path 以 / 开头拼 PREFIX; 返回 (html, host)。失败抛带原因异常。
        主域名优先顺序试 (无线程竞速), 每域名单请求<=5秒。"""
        last = "无可用域名"
        hosts = list(self.hosts)
        for i, host in enumerate(hosts):
            remain = deadline - time.time()
            if remain <= 0.3:
                break
            # 站点偶发卡顿且双域名同后端: 前面域名最多4秒, 留预算给后面重试
            cap = 5.0 if i == len(hosts) - 1 else 4.0
            try:
                text, _ = self._raw_get(host + self.PREFIX + path,
                                        min(cap, remain))
                if len(text) >= 500 and "vod" in text:
                    if host != self.hosts[0]:
                        self.hosts.remove(host)
                        self.hosts.insert(0, host)
                    return text, host
                last = "%s: 返回异常内容" % host
            except Exception as e:
                last = "%s: %s" % (host, self._err(e))
        # 域名全挂且预算还够: 跟入口跳转发现新域名再试一次
        remain = deadline - time.time()
        if remain > 2.0:
            try:
                _, final = self._raw_get(self.ENTRY, min(5.0, remain - 1.0))
                m = re.match(r"(https?://[^/]+)", final or "")
                if m and m.group(1) not in self.hosts:
                    self.hosts.insert(0, m.group(1))
                    remain = deadline - time.time()
                    if remain > 0.3:
                        text, _ = self._raw_get(
                            m.group(1) + self.PREFIX + path, min(5.0, remain))
                        if len(text) >= 500 and "vod" in text:
                            return text, m.group(1)
                        last = "%s: 返回异常内容" % m.group(1)
            except Exception as e:
                last = "入口跳转失败: %s" % self._err(e)
        raise IOError(last)

    @staticmethod
    def _err(e):
        s = str(e) or e.__class__.__name__
        low = s.lower()
        if "timed out" in low or "timeout" in low:
            return "连接超时(站点慢或需换网络/节点)"
        if "name or service" in low or "getaddrinfo" in low or "nodename" in low:
            return "域名解析失败(换网络/节点再试)"
        if "ssl" in low or "certificate" in low or "wrong_version" in low:
            return "SSL连接失败(换网络/节点再试)"
        if "reset" in low or "refused" in low or "eof" in low:
            return "连接被断开(换网络/节点再试)"
        if s.startswith("HTTP "):
            return s + "(站点拦截或改版)"
        return s[:120]

    # ---------- 解析 ----------
    def _cards(self, text):
        text = re.sub(r"<script.*?</script>", "", text, flags=re.S)
        out, seen = [], set()
        for m in re.finditer(
                r'<a\b([^>]*vod/play/id/(\d+)/sid/\d+/nid/\d+\.html[^>]*)>'
                r'(.{0,700}?)</a>', text, re.S):
            attrs, vid, chunk = m.group(1), m.group(2), m.group(3)
            tm = re.search(r'title="([^"]*)"', attrs)
            if not tm or vid in seen:
                continue
            title = _html.unescape(tm.group(1)).strip()
            if not title or BAD.search(title):
                continue
            pic = re.search(r'data-(?:echo|background|original)="([^"]+)"',
                            attrs + chunk)
            rem = re.search(r'video-duration[^>]*>([^<]+)<', chunk)
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": title,
                        "vod_pic": pic.group(1) if pic else "",
                        "vod_remarks": rem.group(1).strip() if rem else ""})
        return out

    @staticmethod
    def _fail(msg):
        return {"vod_id": "err", "vod_name": "加载失败: " + msg,
                "vod_pic": "", "vod_remarks": "点开重试或换网络/节点"}

    @staticmethod
    def _pagecount(text, pg):
        pages = [int(x) for x in re.findall(r'/page/(\d+)\.html', text)]
        return max(pages) if pages else pg

    # ---------- 首页: 快照秒开 + 后台刷新 ----------
    def homeContent(self, filter=None):
        self._kick_refresh()
        lst = Spider._home_cache or SNAP
        filters = {}
        sort_filter = [{"key": "by", "name": "排序", "value": [
            {"n": "最新", "v": "time"}, {"n": "人气", "v": "hits"},
            {"n": "评分", "v": "score"}]}]
        for tid, _ in CLASSES:
            filters[tid] = sort_filter
        return {"class": [{"type_id": t, "type_name": n} for t, n in CLASSES],
                "filters": filters, "list": list(lst)}

    def homeVideoContent(self):
        self._kick_refresh()
        return {"list": list(Spider._home_cache or SNAP)}

    def _kick_refresh(self):
        if Spider._refreshing or time.time() - Spider._home_t < 600:
            return
        Spider._refreshing = True

        def work():
            try:
                text, _ = self._get("/", time.time() + 10)
                cards = self._cards(text)
                if cards:
                    Spider._home_cache = cards[:30]
                    Spider._home_t = time.time()
            except Exception:
                pass
            finally:
                Spider._refreshing = False

        try:
            threading.Thread(target=work, daemon=True).start()
        except Exception:
            Spider._refreshing = False

    # ---------- 分类 / 搜索 ----------
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        deadline = time.time() + 10
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        tid = str(tid or "25")
        if tid not in dict(CLASSES):
            tid = "25"
        ext = extend if isinstance(extend, dict) else {}
        by = str(ext.get("by") or "")
        if by in ("hits", "score", "time"):
            path = "/index.php/vod/show/by/%s/id/%s/page/%d.html" % (by, tid, pg)
        else:
            path = "/index.php/vod/type/id/%s/page/%d.html" % (tid, pg)
        try:
            text, _ = self._get(path, deadline)
            cards = self._cards(text)
            if not cards:
                cards = [self._fail("该分类本页无可显示内容(已过滤或站点改版)")]
            return {"page": pg, "pagecount": self._pagecount(text, pg),
                    "limit": len(cards), "total": 99999, "list": cards}
        except Exception as e:
            return {"page": pg, "pagecount": pg, "limit": 1, "total": 1,
                    "list": [self._fail(str(e))]}

    def searchContent(self, key, quick=False, pg="1"):
        deadline = time.time() + 10
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        key = str(key or "").strip()
        if not key or BAD.search(key):
            return {"page": pg, "pagecount": pg, "limit": 1, "total": 1,
                    "list": [self._fail("关键词为空或含已过滤内容")]}
        path = "/index.php/vod/search/wd/%s/page/%d.html" % (
            urllib.parse.quote(key), pg)
        try:
            text, _ = self._get(path, deadline)
            cards = self._cards(text)
            if not cards:
                cards = [self._fail("没搜到「%s」或结果已被过滤" % key)]
            return {"page": pg, "pagecount": self._pagecount(text, pg),
                    "limit": len(cards), "total": 99999, "list": cards}
        except Exception as e:
            return {"page": pg, "pagecount": pg, "limit": 1, "total": 1,
                    "list": [self._fail(str(e))]}

    # ---------- 详情 / 播放 ----------
    @staticmethod
    def _norm_id(ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ""
        m = re.search(r"(\d+)", str(ids or ""))
        return m.group(1) if m else ""

    def detailContent(self, ids):
        deadline = time.time() + 10
        vid = self._norm_id(ids)
        if not vid:
            return {"list": [dict(self._fail("无效ID"),
                                  vod_play_from="线路", vod_play_url="重试$err")]}
        try:
            text, _ = self._get("/index.php/vod/detail/id/%s.html" % vid, deadline)
        except Exception as e:
            return {"list": [dict(self._fail(str(e)), vod_id=vid,
                                  vod_play_from="线路",
                                  vod_play_url="重试$%s" % vid)]}
        clean = re.sub(r"<script.*?</script>", "", text, flags=re.S)
        tm = re.search(r"<title>([^<]+)</title>", text)
        title = _html.unescape(tm.group(1)).split("详情介绍")[0].strip() if tm else vid
        if BAD.search(title):
            return {"list": [dict(self._fail("该内容已被过滤"), vod_id=vid,
                                  vod_play_from="线路", vod_play_url="已过滤$err")]}
        pic = re.search(r'data-echo="([^"]+)"', clean)
        meta = {}
        for label, field in [("导演", "vod_director"), ("主演", "vod_actor"),
                             ("年代", "vod_year")]:
            m = re.search(label + r"[:：]\s*([^<\n]+)", clean)
            if m:
                meta[field] = _html.unescape(m.group(1)).strip()
        # 剧集: 同 id 的 play 链接, 按 sid 分线路
        lines = {}
        for m in re.finditer(
                r'href="[^"]*vod/play/id/%s/sid/(\d+)/nid/(\d+)\.html"[^>]*>'
                r'\s*([^<]{0,20})' % vid, clean):
            sid, nid, name = m.group(1), int(m.group(2)), m.group(3).strip()
            if not name or "播放" in name:
                name = "第%d集" % nid
            lines.setdefault(sid, {})[nid] = name
        if not lines:
            lines = {"1": {1: "正片"}}
        play_from, play_url = [], []
        for i, sid in enumerate(sorted(lines, key=int)):
            play_from.append("线路%d" % (i + 1))
            eps = ["%s$%s-%s-%d" % (lines[sid][nid], vid, sid, nid)
                   for nid in sorted(lines[sid])]
            play_url.append("#".join(eps))
        vod = {"vod_id": vid, "vod_name": title,
               "vod_pic": pic.group(1) if pic else "",
               "vod_remarks": "", "vod_content": "",
               "vod_play_from": "$$$".join(play_from),
               "vod_play_url": "$$$".join(play_url)}
        vod.update(meta)
        return {"list": [vod]}

    def playerContent(self, flag, ids, vipFlags=None):
        deadline = time.time() + 10
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        m = re.match(r"(\d+)(?:-(\d+)-(\d+))?$", str(raw or "").strip())
        if not m:
            return {"parse": 0, "jx": 0, "url": "",
                    "msg": "无效播放ID", "header": {}}
        vid, sid, nid = m.group(1), m.group(2) or "1", m.group(3) or "1"
        path = "/index.php/vod/play/id/%s/sid/%s/nid/%s.html" % (vid, sid, nid)
        try:
            text, host = self._get(path, deadline)
        except Exception as e:
            return {"parse": 0, "jx": 0, "url": "",
                    "msg": "加载失败: " + str(e), "header": {}}
        url = self._extract_play_url(text)
        if not url:
            return {"parse": 0, "jx": 0, "url": "",
                    "msg": "播放页未找到直链(站点改版或需解析)", "header": {}}
        return {"parse": 0, "jx": 0, "url": url,
                "format": "application/x-mpegURL" if ".m3u8" in url else "",
                "header": {"User-Agent": self.UA,
                           "Referer": host + self.PREFIX + "/"}}

    @staticmethod
    def _extract_play_url(text):
        m = re.search(r'player_(?:data|aaaa)\s*=\s*(\{.*?\})\s*(?:</script>|;)',
                      text, re.S)
        if m:
            try:
                data = json.loads(m.group(1))
                url = str(data.get("url") or "")
                enc = int(data.get("encrypt") or 0)
                if enc == 1:
                    url = urllib.parse.unquote(url)
                elif enc == 2:
                    url = urllib.parse.unquote(
                        base64.b64decode(url).decode("utf-8", "ignore"))
                if url.startswith("http"):
                    return url
            except Exception:
                pass
        text2 = text.replace("\\/", "/")
        m = re.search(r'https?://[^\s"\'<>]+\.(?:m3u8|mp4)(?:\?[^\s"\'<>]*)?',
                      text2)
        return m.group(0) if m else ""
