import base64
import zlib
# -*- coding: utf-8 -*-
# XVideos (https://www.xvideos.com) TVBox Python 源（通用壳）
#
# 站点结构（2026-12-15 实测，与 XNXX 同系 html5player）：
#   热门：/best 跳转到 /best/<YYYY-MM>（上月热门第 1 页），
#         翻页 /best/<YYYY-MM>/<n>，n 从 1 起（第 2 页 n=1）。
#         月份从 /best 页的月份链接里取最新一个。
#   最新：/new/<页>，页码从 1 起直接拼。
#   分类：/c/<Name>-<id> 第 1 页，翻页 /c/<Name>-<id>/<n>，n 从 1 起
#         （第 2 页 n=1）。栏目每次从首页 /c/ 链接动态取（实测 38 个），
#         取不到时用内置搜索词兜底栏目。
#   搜索：/?k=<词> 第 1 页，/?k=<词>&p=<n> 翻页，n 从 1 起
#         （第 2 页 p=1）；多词用 + 连接。
#   列表：每页约 24-27 条，thumb-block 块内有 /video.<id>/<slug> 链接、
#         标题（热门页 div.title 的 title 属性；最新/分类/搜索页是
#         frame-block thumb-block + p.title 里 a 的 title 属性，两套版式）、
#         img data-src 封面（src 是 blank.gif 占位，别用）、
#         metadata 里的上传者/观看量/时长、video-hd-mark 清晰度。
#   详情/播放：详情页 JS 里 html5player.setVideoHLS('<m3u8>')、
#         setVideoUrlHigh('<mp4>')、setVideoUrlLow('<mp4>') 三条直链，
#         本源做成 HLS / 高清 / 标清三条线路，播放时带 Referer+UA；
#         标题/封面取 og 标签，上传者取 setUploaderName，标签取 /tags/ 链接。
#   vod_id 存完整详情 URL（id 是字母数字 slug，单存 id 拼不回 slug）。
# 自动更换域名：主域名回小页面/报错时自动切镜像重试同一路径，
# 候选 www.xvideos.com > xvideos.com > xvideos2.com > xvideos3.com
# （后两个 2026-12-15 实测会跳转回主站），失败域名冷却 10 分钟。
# extend 可传 JSON {"host": "https://新域名", "hosts": ["https://备用"]}
# 换镜像域名，或直接传域名 URL 字符串；extend 域名优先于内置候选。
import sys
import re
import json
import time
import html as _html
import urllib.request
import urllib.error
import urllib.parse


SITE = 'https://www.xvideos.com'
DEFAULT_HOSTS = [
    'https://www.xvideos.com',
    'https://xvideos.com',
    'https://xvideos2.com',
    'https://xvideos3.com',
]
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
# 首页栏目抓不到时的兜底：(type_id, 显示名)，best/new 走榜单，其余走搜索
FALLBACK_CATEGORIES = [
    ('best', '热门'),
    ('new', '最新'),
    ('search:asian', '亚洲'),
    ('search:japanese', '日本'),
    ('search:korean', '韩国'),
    ('search:chinese', '中国'),
    ('search:amateur', '素人'),
    ('search:massage', '按摩'),
    ('search:mature', '熟女'),
    ('search:cosplay', 'Cosplay'),
]
LINES = 'HLS$$$高清$$$标清'


try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object


class Spider(_BaseSpider):
    def __init__(self):
        self.hosts = list(DEFAULT_HOSTS)
        self.host = self.hosts[0]
        self.siteUrl = self.host
        self._ua = UA
        self._bad_until = {}
        self._best_month = ''
        self._classes = None

    # ------------------------------------------------------------ 基础
    def init(self, extend=''):
        if isinstance(extend, dict):
            extend = json.dumps(extend)
        try:
            extra = []
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if isinstance(cfg, dict):
                        if cfg.get('host'):
                            extra.append(str(cfg['host']))
                        for h in cfg.get('hosts') or []:
                            extra.append(str(h))
                elif ext.startswith('http'):
                    extra.append(ext)
            extra = [h.rstrip('/') for h in extra if h.startswith('http')]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
                self.siteUrl = self.host
        except Exception:
            pass

    def getName(self):
        return 'XVideos'

    @staticmethod
    def _valid(page):
        # 正常页 80KB+ 且带列表/播放器标记；小页面/挑战页判无效，换域名重试
        if not page or len(page) < 30000:
            return False
        if 'Just a moment' in page or 'cf_chl' in page:
            return False
        return ('thumb-block' in page or 'html5player' in page
                or '/video.' in page)

    def _fetch_once(self, host, path):
        req = urllib.request.Request(host + path, headers={
            'User-Agent': self._ua,
            'Accept': 'text/html,application/xhtml+xml,*/*',
            'Accept-Language': 'en-US,en;q=0.8,zh-CN;q=0.6',
            'Referer': host + '/',
        })
        with urllib.request.urlopen(req, timeout=20) as r:
            final = r.geturl()
            data = r.read()
            charset = r.headers.get_content_charset() or 'utf-8'
        page = data.decode(charset, 'ignore')
        real_host = host
        try:
            u = urllib.parse.urlparse(final)
            if u.netloc:
                real_host = u.scheme + '://' + u.netloc
        except Exception:
            pass
        return real_host, page

    def _get(self, url, referer=''):
        """带自动换域名的 GET：当前域名回小页面/报错就切镜像重试同一路径。"""
        if str(url).startswith('http'):
            u = urllib.parse.urlparse(url)
            path = u.path + (('?' + u.query) if u.query else '')
        else:
            path = str(url)
        if not path.startswith('/'):
            path = '/' + path
        now = time.time()
        order = [self.host] + [h for h in self.hosts if h != self.host]
        order.sort(key=lambda h: 1 if self._bad_until.get(h, 0) > now else 0)
        last_err = None
        last_page = ''
        for _round in range(2):
            for host in order:
                try:
                    real_host, page = self._fetch_once(host, path)
                    last_page = page
                    if self._valid(page):
                        self.host = real_host
                        self.siteUrl = real_host
                        if real_host not in self.hosts:
                            self.hosts.insert(0, real_host)
                        self._bad_until.pop(real_host, None)
                        return page
                    self._bad_until[host] = time.time() + 600
                except Exception as e:
                    last_err = e
                    self._bad_until[host] = time.time() + 600
            time.sleep(1)
        if last_page:
            return last_page
        if last_err:
            raise last_err
        return ''

    @staticmethod
    def _clean(s):
        s = re.sub(r'<[^>]+>', ' ', s or '')
        s = _html.unescape(s)
        return re.sub(r'\s+', ' ', s).strip()

    def _abs(self, u):
        if not u:
            return ''
        u = _html.unescape(u.strip())
        if u.startswith('//'):
            return 'https:' + u
        return urllib.parse.urljoin(self.host + '/', u)

    # ------------------------------------------------------------ 列表解析
    def _parse_list(self, page_html):
        items = []
        seen = set()
        # 热门页 class="thumb-block video"，最新/分类/搜索页
        # class="frame-block thumb-block"，统一按 thumb-block 切块
        for chunk in re.split(r'thumb-block', page_html or '')[1:]:
            m = re.search(r'href="(/video\.([a-z0-9]+)/[^"]*)"', chunk)
            if not m:
                continue
            vid = m.group(2)
            if vid in seen:
                continue
            seen.add(vid)
            url = self._abs(m.group(1))
            title = ''
            tm = re.search(r'<div class="title" title="([^"]+)"', chunk)
            if not tm:
                tm = re.search(r'<p class="title">\s*<a[^>]+title="([^"]+)"', chunk)
            if tm:
                title = _html.unescape(tm.group(1)).strip()
            if not title:
                tm = re.search(r'class="title"[^>]*>\s*<a[^>]*>(.*?)</a>',
                               chunk, re.S)
                if tm:
                    title = self._clean(tm.group(1))
            pic = ''
            pm = re.search(r'<img[^>]+data-src="([^"]+)"', chunk)
            if pm:
                pic = self._abs(pm.group(1))
            parts = []
            dm = re.search(r'class="duration"[^>]*>(.*?)</span>', chunk, re.S)
            if dm:
                txt = self._clean(dm.group(1))
                if txt:
                    parts.append(txt)
            vm = re.search(r'class="views-count"[^>]*>(.*?)</span>', chunk, re.S)
            if vm:
                txt = self._clean(vm.group(1))
                if txt:
                    parts.append(txt)
            hm = re.search(r'class="video-hd-mark"[^>]*>(.*?)</span>', chunk, re.S)
            if hm:
                txt = self._clean(hm.group(1))
                if txt:
                    parts.append(txt)
            actor = ''
            am = re.search(r'<a class="name"[^>]*>(.*?)</a>', chunk, re.S)
            if not am:
                am = re.search(r'<span class="name">(.*?)</span>', chunk, re.S)
            if am:
                actor = self._clean(am.group(1))
            items.append({
                'vod_id': url,
                'vod_name': title or vid,
                'vod_pic': pic,
                'vod_remarks': ' · '.join(parts),
                'vod_actor': actor,
            })
        return items

    def _search_path(self, key, pg):
        term = '+'.join(str(key).strip().split())
        term = urllib.parse.quote(term, safe='+')
        path = '/?k=' + term
        if pg > 1:
            path += '&p=%d' % (pg - 1)
        return path

    def _best_path(self, pg):
        if pg <= 1:
            return '/best'
        if not self._best_month:
            try:
                page = self._get(self.host + '/best')
                months = sorted(set(re.findall(r'href="/best/(\d{4}-\d{2})"', page)),
                                reverse=True)
                if months:
                    self._best_month = months[0]
            except Exception:
                pass
        if self._best_month:
            return '/best/%s/%d' % (self._best_month, pg - 1)
        return '/best'

    # ------------------------------------------------------------ 首页/分类
    def _load_classes(self):
        classes = [{'type_id': 'best', 'type_name': '热门'},
                   {'type_id': 'new', 'type_name': '最新'}]
        try:
            page = self._get(self.host + '/')
            seen = set()
            found = []
            for m in re.finditer(r'href="(/c/[^"]+)"[^>]*>(.*?)</a>', page, re.S):
                path, name = m.group(1), self._clean(m.group(2))
                if name and path not in seen:
                    seen.add(path)
                    found.append({'type_id': 'c:' + path, 'type_name': name})
            if len(found) >= 10:
                classes += found
                self._classes = classes
                return
        except Exception:
            pass
        self._classes = [{'type_id': t, 'type_name': n}
                         for t, n in FALLBACK_CATEGORIES]

    def homeContent(self, filter=None):
        if self._classes is None:
            self._load_classes()
        return {'class': self._classes, 'filters': {}}

    def homeVideoContent(self):
        try:
            return {'list': self._parse_list(self._get(self.host + '/best'))}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = int(pg or 1)
        tid = str(tid or '')
        try:
            if tid == 'best' or not tid:
                path = self._best_path(pg)
            elif tid == 'new':
                path = '/new/%d' % pg
            elif tid.startswith('c:'):
                path = tid[2:] if pg <= 1 else '%s/%d' % (tid[2:], pg - 1)
            elif tid.startswith('search:'):
                path = self._search_path(tid[7:], pg)
            else:
                path = self._search_path(tid, pg)
            items = self._parse_list(self._get(self.host + path))
            return {'list': items, 'page': pg, 'pagecount': 999,
                    'limit': 90, 'total': 999999}
        except Exception:
            return {'list': [], 'page': pg, 'pagecount': 1, 'limit': 90, 'total': 0}

    # ------------------------------------------------------------ 详情
    def detailContent(self, ids):
        url = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        url = self._abs(url)
        vod = {'vod_id': url, 'vod_name': '', 'vod_pic': '', 'vod_remarks': '',
               'vod_content': '', 'type_name': '', 'vod_actor': '',
               'vod_play_from': LINES,
               'vod_play_url': '播放$%s$$$播放$%s$$$播放$%s' % (url, url, url)}
        try:
            page = self._get(url)
            m = re.search(r'property="og:title"\s+content="([^"]+)"', page)
            if not m:
                m = re.search(r'html5player\.setVideoTitle\(\'([^\']+)\'\)', page)
            if m:
                vod['vod_name'] = _html.unescape(m.group(1)).strip()
            m = re.search(r'property="og:image"\s+content="([^"]+)"', page)
            if not m:
                m = re.search(r'html5player\.setThumbUrl\(\'([^\']+)\'\)', page)
            if m:
                vod['vod_pic'] = self._abs(m.group(1))
            m = re.search(r'html5player\.setUploaderName\(\'([^\']+)\'\)', page)
            if m:
                vod['vod_actor'] = _html.unescape(m.group(1)).strip()
            m = re.search(r'name="description"\s+content="([^"]+)"', page)
            if m:
                vod['vod_content'] = _html.unescape(m.group(1)).strip()
            tags = []
            for t in re.findall(r'href="/tags/[^"]*"[^>]*>([^<]{1,30})</a>', page):
                name = self._clean(t)
                if name and name not in tags:
                    tags.append(name)
            if tags:
                vod['vod_content'] = (vod['vod_content'] +
                                      '\n标签：' + ' / '.join(tags[:12])).strip()
        except Exception:
            pass
        return {'list': [vod]}

    # ------------------------------------------------------------ 搜索
    def searchContent(self, key, quick=False, pg='1'):
        pg = int(pg or 1)
        try:
            items = self._parse_list(self._get(self.host + self._search_path(key, pg)))
            return {'list': items, 'page': pg, 'pagecount': 999,
                    'limit': 90, 'total': 999999}
        except Exception:
            return {'list': []}

    # ------------------------------------------------------------ 播放
    def playerContent(self, flag, id, vipFlags=None):
        url = self._abs(id)
        header = {'User-Agent': self._ua, 'Referer': url}
        flag = str(flag or '')
        # 个别返回的页面版式不带 html5player 直链，重抓几次
        for _ in range(3):
            try:
                page = self._get(url)
            except Exception:
                break

            def pick(fn):
                m = re.search(r'html5player\.%s\(\'([^\']+)\'\)' % fn, page)
                return self._abs(m.group(1)) if m else ''

            hls = pick('setVideoHLS')
            high = pick('setVideoUrlHigh')
            low = pick('setVideoUrlLow')
            if '标清' in flag or 'low' in flag.lower():
                order = [low, high, hls]
            elif '高清' in flag or 'mp4' in flag.lower():
                order = [high, hls, low]
            else:  # HLS 线及未知 flag：优先 m3u8，壳子兼容性最好
                order = [hls, high, low]
            for src in order:
                if src:
                    return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': src, 'header': header, 'format': 'application/x-mpegURL' if '.m3u8' in str(src) else 'video/mp4'}
        # 没拿到直链时把详情页交给壳子嗅探
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': 'application/x-mpegURL' if '.m3u8' in str(url) else 'video/mp4'}

    def isVideoFormat(self, url):
        u = (url or '').lower().split('?')[0]
        return u.endswith(('.mp4', '.m3u8', '.mov', '.mkv'))

    def manualVideoCheck(self):
        return True

    def getDependence(self):
        return []

    def action(self, action):
        return {}

    def destroy(self):
        return None

    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]


# ---- 首屏快照：栏目秒出，后台预热首页列表 ----
_SNAP_B64 = "eNp1ls1q20AQgF9F6JzFleS/5hYH0hpqWuKEHEoRK2ntbC3tutIKNwRDoe/QXvoAvRT6VCl9i85mbUOZmUMO2W8+zezs7uDHuKxl18Xn0fvH2D1sVa4r+CcuVOfisygsGdkov/jn66+/33/G+7Pov1ijdij06ceXp2+/UWh5PigHF3ORZi+RcjFnwhvpVN+K8QgrATGekbVIUizBOmO0shDJiCgNAKN0Wpr8zjbSiIzI5TFjLhfXIk2JZAC4ZJ1IhkSSjo4vip0YJSh+Nruj42c6X6rPPbRtjLcy05y0zn1h6ZBQ1hFbnPcubbkRGS16xps32kHKjDQ9Y8xalpvjab3AssecaU2lREpJnrDW7qP1d4rSPGK8tjfKOchHiAdGm5eyyd/Z1ojRFJnAIs8Ys1Wy2WolhniPR8aYfbmxdQXHMcFmYIPX1u30iv1A091bJxKi5oBo70o1lW0gL+5SQIymO6fNWiTERDkwRoTNqCq/3eZXstH1g5jixxViotttFGLoL72SZl3Anxjj939knLlVMAXGE8IDQktzU8EcElOcLBDOcqptZalhIKQTQj1h2n8joZUSakVqIIylusIXmxJaQIwHx6ZauL9TPBWOjDYX0vWtEhm+fYEwlq5XIsEd9eu08VbXCl4JHq3PgHauVXWvZCUyfNMOiPaWtra5NFW+kB3soYCGW5h5uDU+kPnEp163zw9lhI/iBBnXwfQGCjMad/UEafdGKSMSXKlfj/cfYHmla7h6/kfL437/Dwmqu/M="
_OrigSpider = Spider


class Spider(_OrigSpider):
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            return {"class": snap.get("class", []), "filters": snap.get("filters", {}), "list": []}
        except Exception:
            return super().homeContent(filter)
