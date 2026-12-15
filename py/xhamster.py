import base64
import zlib
# -*- coding: utf-8 -*-
# xHamster (https://xhamster.com) TVBox Python 源（通用壳）
#
# 站点结构（2026-12-15 实测，initials JSON 型，与前几份都不同）：
#   全站页面带 <script id="initials-script">window.initials={...}</script>，
#   列表数据在其中递归找 videoThumbProps 数组（首页在
#   layoutPage/videoListProps，搜索在 searchResult，分类在
#   pagesCategoryComponent/trendingVideoListProps，位置不固定，递归找最稳）。
#   每条含 id/title/pageURL/thumbURL/duration(秒)/views/created。
#   注意：偶尔返回约 35KB 的小页面（无列表数据），要重试，正常页 >300KB。
#         主域名在部分地区/网络下只回小页面导致列表为空，本源带自动换
#         域名：xhamster.com -> xhamster2.com（2026-12-15 实测可用镜像），
#         校验不过自动切下一个并冷却 10 分钟；initials 解析不到列表时
#         再用 HTML 链接解析兜底。
#   热门：/best/weekly，翻页 /best/weekly/<页>；最新：/newest/<页>；
#         首页翻页 /<页>。页码从 1 起直接拼。
#   分类：/categories/<slug>，翻页 /categories/<slug>/<页>。
#         栏目每次从首页 sidebarProps/items 动态取（实测 79 项），
#         取不到时用内置搜索词兜底栏目。
#   搜索：/search/<词> 第 1 页，翻页 /search/<词>?page=<页>；
#         多词用 + 连接（注意 /search/<词>/2 会被当成搜索词，别拼）。
#   详情：initials 里 videoModel（title/thumbURL/duration/views/author/
#         description）、videoTagsComponent/tags（isCategory 的进 type_name，
#         其余进简介标签行）；og 标签兜底。
#   播放：initials 里 xplayerSettings/sources 的 url 是加密串（播放器 JS
#         解密），不能直接用；但页面 head 有 preload 的明文多码率 .m3u8
#         （multi=144p/240p/480p/720p 一条含全部清晰度），本源用它做
#         HLS 单线路，拿不到时 parse:1 交壳子嗅探。播放带 Referer+UA。
#   vod_id 存完整详情 URL（pageURL 自带 slug）。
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


SITE = 'https://xhamster.com'
DEFAULT_HOSTS = [
    'https://xhamster.com',
    'https://xhamster2.com',
    'https://www.xhamster.com',
]
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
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
LINES = 'HLS'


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
        self._classes = None
        self._home_items = None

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
        return 'xHamster'

    @staticmethod
    def _valid(page):
        # 正常页 >300KB 且带 initials 数据；小页面/挑战页判无效，换域名重试
        if not page or len(page) < 100000:
            return False
        if 'Just a moment' in page or 'cf_chl' in page:
            return False
        return ('videoThumbProps' in page or 'videoModel' in page
                or '.m3u8' in page)

    def _fetch_once(self, host, path):
        req = urllib.request.Request(host + path, headers={
            'User-Agent': self._ua,
            'Accept': 'text/html,application/xhtml+xml,*/*',
            'Accept-Language': 'en-US,en;q=0.8,zh-CN;q=0.6',
            'Referer': host + '/',
        })
        with urllib.request.urlopen(req, timeout=25) as r:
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
        # url 可能是完整详情 URL（域名已失效也要能换），只取路径部分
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
        # 两轮：第一轮逐个域名试，第二轮给偶发小页面一次机会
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
    def _initials(page):
        i = (page or '').find('window.initials=')
        if i < 0:
            return {}
        try:
            obj, _ = json.JSONDecoder().raw_decode(page[page.find('{', i):])
            return obj if isinstance(obj, dict) else {}
        except Exception:
            return {}

    @classmethod
    def _find_items(cls, obj):
        """递归找第一个非空 videoThumbProps 数组（各页型位置不同）。"""
        if isinstance(obj, dict):
            v = obj.get('videoThumbProps')
            if isinstance(v, list) and v:
                return v
            for x in obj.values():
                r = cls._find_items(x)
                if r:
                    return r
        elif isinstance(obj, list):
            for x in obj:
                r = cls._find_items(x)
                if r:
                    return r
        return []

    @staticmethod
    def _clean(s):
        s = re.sub(r'<[^>]+>', ' ', str(s or ''))
        return re.sub(r'\s+', ' ', _html.unescape(s)).strip()

    def _abs(self, u):
        if not u:
            return ''
        u = _html.unescape(str(u).strip())
        if u.startswith('//'):
            return 'https:' + u
        return urllib.parse.urljoin(self.host + '/', u)

    @staticmethod
    def _fmt_duration(sec):
        try:
            sec = int(sec)
        except Exception:
            return ''
        if sec <= 0:
            return ''
        h, rem = divmod(sec, 3600)
        m, s = divmod(rem, 60)
        return '%d:%02d:%02d' % (h, m, s) if h else '%d:%02d' % (m, s)

    @staticmethod
    def _fmt_views(n):
        try:
            n = int(n)
        except Exception:
            return ''
        if n >= 1000000:
            return '%.1fM' % (n / 1000000.0)
        if n >= 1000:
            return '%.1fK' % (n / 1000.0)
        return str(n)

    # ------------------------------------------------------------ 列表解析
    def _parse_list(self, page):
        items = []
        seen = set()
        for it in self._find_items(self._initials(page)):
            if not isinstance(it, dict):
                continue
            url = self._abs(it.get('pageURL') or '')
            vid = str(it.get('id') or url)
            if not url or vid in seen:
                continue
            seen.add(vid)
            parts = []
            dur = self._fmt_duration(it.get('duration'))
            if dur:
                parts.append(dur)
            views = self._fmt_views(it.get('views'))
            if views:
                parts.append(views)
            items.append({
                'vod_id': url,
                'vod_name': self._clean(it.get('title')) or vid,
                'vod_pic': self._abs(it.get('thumbURL') or it.get('imageURL') or ''),
                'vod_remarks': ' · '.join(parts),
            })
        if items:
            return items
        # initials 里没列表时用 HTML 链接兜底（版式变化/地区版差异）
        for m in re.finditer(r'href="((?:https?://[^"/]+)?/videos/[^"]+)"', page or ''):
            url = self._abs(m.group(1))
            if url in seen:
                continue
            seen.add(url)
            chunk = page[m.start():m.start() + 1200]
            title = ''
            tm = re.search(r'title="([^"]+)"', chunk)
            if not tm:
                tm = re.search(r'alt="([^"]+)"', chunk)
            if tm:
                title = _html.unescape(tm.group(1)).strip()
            pic = ''
            pm = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', chunk)
            if pm:
                pic = self._abs(pm.group(1))
            items.append({'vod_id': url, 'vod_name': title or url,
                          'vod_pic': pic, 'vod_remarks': ''})
        return items

    def _search_path(self, key, pg):
        term = '+'.join(str(key).strip().split())
        term = urllib.parse.quote(term, safe='+')
        path = '/search/' + term
        if pg > 1:
            path += '?page=%d' % pg
        return path

    # ------------------------------------------------------------ 首页/分类
    def _load_home(self):
        page = self._get(self.host + '/')
        self._home_items = self._parse_list(page)
        classes = [{'type_id': 'best', 'type_name': '热门'},
                   {'type_id': 'new', 'type_name': '最新'}]
        found = []
        seen = set()
        try:
            lp = self._initials(page).get('layoutPage') or {}
            sb = lp.get('sidebarProps') or {} if isinstance(lp, dict) else {}
            for x in sb.get('items') or []:
                if not isinstance(x, dict):
                    continue
                name = self._clean(x.get('name'))
                url = str(x.get('url') or '')
                if not name or not url or url in seen:
                    continue
                seen.add(url)
                path = urllib.parse.urlparse(url).path
                query = urllib.parse.urlparse(url).query
                tid = 'path:' + path + (('?' + query) if query else '')
                found.append({'type_id': tid, 'type_name': name})
        except Exception:
            found = []
        if len(found) >= 10:
            self._classes = classes + found
        else:
            self._classes = [{'type_id': t, 'type_name': n}
                             for t, n in FALLBACK_CATEGORIES]
        return page

    def homeContent(self, filter=None):
        try:
            if self._classes is None:
                self._load_home()
        except Exception:
            if self._classes is None:
                self._classes = [{'type_id': t, 'type_name': n}
                                 for t, n in FALLBACK_CATEGORIES]
        return {'class': self._classes, 'filters': {}}

    def homeVideoContent(self):
        try:
            if self._home_items is None:
                self._load_home()
            return {'list': self._home_items or []}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = int(pg or 1)
        tid = str(tid or '')
        try:
            if tid == 'best' or not tid:
                path = '/best/weekly' if pg <= 1 else '/best/weekly/%d' % pg
            elif tid == 'new':
                path = '/newest' if pg <= 1 else '/newest/%d' % pg
            elif tid.startswith('path:'):
                base = tid[5:]
                if pg <= 1:
                    path = base
                elif '?' in base:
                    p, q = base.split('?', 1)
                    path = '%s/%d?%s' % (p, pg, q)
                else:
                    path = '%s/%d' % (base, pg)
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
               'vod_play_url': '播放$' + url}
        try:
            page = self._get(url)
            d = self._initials(page)
            vm = d.get('videoModel') or {}
            if isinstance(vm, dict) and vm:
                vod['vod_name'] = self._clean(vm.get('title'))
                vod['vod_pic'] = self._abs(vm.get('thumbURL') or '')
                parts = []
                dur = self._fmt_duration(vm.get('duration'))
                if dur:
                    parts.append(dur)
                views = self._fmt_views(vm.get('views'))
                if views:
                    parts.append(views)
                vod['vod_remarks'] = ' · '.join(parts)
                author = vm.get('author') or {}
                if isinstance(author, dict):
                    vod['vod_actor'] = self._clean(author.get('name'))
                desc = self._clean(vm.get('description'))
                if desc and desc != vod['vod_name']:
                    vod['vod_content'] = desc
            tags = []
            cats = []
            tc = d.get('videoTagsComponent') or {}
            if isinstance(tc, dict):
                for t in tc.get('tags') or []:
                    if not isinstance(t, dict):
                        continue
                    name = self._clean(t.get('name'))
                    if not name:
                        continue
                    if t.get('isCategory'):
                        if name not in cats:
                            cats.append(name)
                    elif name not in tags:
                        tags.append(name)
            if cats:
                vod['type_name'] = ' '.join(cats[:3])
            if tags:
                vod['vod_content'] = (vod['vod_content'] +
                                      '\n标签：' + ' / '.join(tags[:12])).strip()
            if not vod['vod_name']:
                m = re.search(r'property="og:title"\s+content="([^"]+)"', page)
                if m:
                    vod['vod_name'] = _html.unescape(m.group(1)).strip()
            if not vod['vod_pic']:
                m = re.search(r'property="og:image"\s+content="([^"]+)"', page)
                if m:
                    vod['vod_pic'] = self._abs(m.group(1))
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
        # xplayerSettings/sources 里的 url 是加密串，不能直接播；
        # 页面 head preload 的明文多码率 .m3u8 才是直链。
        # 个别返回的页面版式不带 preload，重抓几次。
        for _ in range(3):
            try:
                page = self._get(url)
            except Exception:
                break
            m = re.search(r'href="([^"]+\.m3u8[^"]*)"', page)
            if m:
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': self._abs(m.group(1)), 'header': header, 'format': 'application/x-mpegURL' if '.m3u8' in str(self._abs(m.group(1))) else 'video/mp4'}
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
_SNAP_B64 = "eNqNmNFu2zYUhl+F8HWFIkAvigLFsNhNnDVugzhoUQzDcCQdS2wkUiCpuV4QoMDeYb3pA+xmwJ6qw95iFCWnLnjcw7vk/8//gRLFQ9J3s6IBa2fPxM93M7fr8FdZ+n9mOVo3eyRGSUGLg/jvH3//9+mv2f0j8U2twm1U+uXzxy9//hOVduDqZ48LcFhpI9E+9uVGFqAiwI97g0Y8uf1ho00L7szo31E9P4kAT16KK22O5euSyy8X4o0sUdsjhN8MR3hz/b0RHLwEV2NWgyp3EeKmRrEMDgs5eZrtEEymmzLCnDwV77wnXnuPn5LNkRnZfG9CvplT/3dviCkddR6goInTg8hHDeRxdBD5qJXUUwc1IWyJqOWDOeQYJU8HMSGqqgZKtLUkCF89HpQXMeB0nhLcEsG3CcHStnFysV4lRGWVUW/7VFYi7Y17QKGLW5IwH4wkhALXG2gyJx09mFdjgbgZCpKQR1GpCIsfemLpnO4NHtEA9WKCmhDWqiQ+5lFOiW/f65zKB50HmN75CfHPGjOCJdbeYjEFGKd13Anmk84DsMHcSBe38/mDw0NqBCdVFTP2RgJCKrRIEEadBzTaYtZ3MWFv8Ajd6DanGuv8wUmAtJ1s/FNTs3LgJYD6CgzBCHJKvGuQig8yHzcIfrAEYG/wiL64pTb4+aQnANpMqqzVvasJSiukEqtgJqHsFhq/PMnv1MPWX+0UnK21ozhBZwElYpe52miIIQvviZvR40HSuF3m+0XcCReDJW4Gi8foqtpl1u2IT2YxeGIdvARQnzeYdajQGXoVLEKJuDooYbFjG8m63tq4U70IprgKJovaYAt+hC1Yv+Xl9BDPQo1YHdakgEvdUqxBZuOVPwUNp6QIcL43aEQFOyKySzzOV+ivBfELOB9lPi6bTRy+uDxLiBpQihj6KCfEfScj98/zwUnbPmuQJh7CMqgJYVVSZ4DlpCcATFlogwRhMngEKgfxiXo5ynxct/5LJ85By73BIqQqqR3zYpRT4tpv8EcQeysB49AYKCRxorw48FjQe+iAPIj8tDdYxLDBK4gAl6PMx9GSZ5DLSWcBvrNZqOInWE16AsB3PSofZD6OH8g7+WrSeQDVVFZJTaUlGvAqpfuqnlgFr/qUFaBNBcQN8fUos/EObqV1oOJVfPXg0BAHlY8PbT5KJvX+IZpttMm2frXTEOFt8TbYLM747VxHlOug8mG/eVNf/fWkswC7ia/367OE673161ra+IC5nnQaYOtwRIh/BPPbl63QXyLNtAP/4ks2svE9aPjl8u7+/n8iaAiy"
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
