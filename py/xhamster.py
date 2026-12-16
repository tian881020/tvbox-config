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
import gzip as _gzip


SITE = 'https://xhamster.com'
DEFAULT_HOSTS = [
    'https://xhamster.com',
    'https://www.xhamster.com',
    'https://xhamster2.com',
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


BAD = re.compile(r'萝莉|幼女|未成年|少女|loli|preteen|underage|schoolgirl|\bteen\b', re.I)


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
        self._list_cache = {}
        self._play_cache = {}
        self._last_err = ''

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

    def _fetch_once(self, host, path, timeout=6):
        req = urllib.request.Request(host + path, headers={
            'User-Agent': self._ua,
            'Accept': 'text/html,application/xhtml+xml,*/*',
            'Accept-Language': 'en-US,en;q=0.8,zh-CN;q=0.6',
            'Referer': host + '/',
            'Accept-Encoding': 'gzip',
        })
        with urllib.request.urlopen(req, timeout=timeout) as r:
            final = r.geturl()
            data = r.read()
            charset = r.headers.get_content_charset() or 'utf-8'
            if (r.headers.get('Content-Encoding') or '').lower() == 'gzip':
                try:
                    data = _gzip.decompress(data)
                except Exception:
                    pass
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
        """GET 提速版：gzip+双域名错峰竞速取先到有效页+单请求7秒
        +总时限12秒。小页面/单请求卡死是随机事件，错峰竞速绕开；
        内容无效不拉黑(旧版串行两轮试含必回小页面的 xhamster2
        +sleep，是详情/播放慢的主因)，只有网络异常才冷却120秒。
        失败抛带原因的异常。"""
        import threading
        import queue as _queue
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
        # www/xhamster2 详情页必回小页面，第一轮同域名双请求错峰竞速绕随机小页/卡死，第二轮才试镜像
        pairs = [[order[0], order[0]], order[1:3]]
        deadline = now + 12
        reason = '无可用域名'
        for pair in pairs:
            pair = [h for h in pair if h]
            if not pair:
                continue
            remain = deadline - time.time()
            if remain < 1.5:
                reason = '超时(12秒内未拿到有效页面)'
                break
            q = _queue.Queue()

            def worker(host):
                try:
                    real_host, page = self._fetch_once(
                        host, path, timeout=min(7, max(2, deadline - time.time())))
                    if self._valid(page):
                        q.put(('ok', real_host, page))
                    else:
                        q.put(('bad', host, '页面无效(小页面/挑战页)'))
                except Exception as e:
                    q.put(('err', host, '%s: %s' % (type(e).__name__, e)))

            # 错峰竞速：先发一个，2.5秒没回来或回无效才发第二个，
            # 避免每次双请求触发站点限流
            launched = 0
            done = 0
            stagger_at = time.time() + 2.5
            while done < len(pair):
                if launched < len(pair) and (launched == 0 or done >= launched
                                             or time.time() >= stagger_at):
                    threading.Thread(target=worker, args=(pair[launched],),
                                     daemon=True).start()
                    launched += 1
                    stagger_at = time.time() + 2.5
                    continue
                remain = deadline - time.time()
                if remain <= 0:
                    reason = '超时(12秒内未拿到有效页面)'
                    break
                wait = remain
                if launched < len(pair):
                    wait = min(wait, max(0.05, stagger_at - time.time()))
                try:
                    kind, host, payload = q.get(timeout=wait)
                except Exception:
                    if time.time() >= deadline:
                        reason = '超时(12秒内未拿到有效页面)'
                        break
                    continue
                done += 1
                if kind == 'ok':
                    self.host = host
                    self.siteUrl = host
                    if host not in self.hosts:
                        self.hosts.insert(0, host)
                    self._bad_until.pop(host, None)
                    self._last_err = ''
                    return payload
                reason = payload
                if kind == 'err':
                    self._bad_until[host] = time.time() + 120
            if time.time() >= deadline:
                break
        self._last_err = reason
        raise RuntimeError(reason)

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

    @staticmethod
    def _fail_item(reason):
        return {'vod_id': 'err', 'vod_name': '加载失败: ' + str(reason)[:80],
                'vod_pic': '', 'vod_remarks': '点此重试/换分类'}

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
            if BAD.search(self._clean(it.get('title'))):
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
        ckey = (tid, pg)
        cached = self._list_cache.get(ckey)
        if cached and time.time() - cached[0] < 180:
            return {'list': list(cached[1]), 'page': pg, 'pagecount': 999,
                    'limit': 90, 'total': 999999}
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
            if not items:
                raise RuntimeError('列表为空')
            self._list_cache[ckey] = (time.time(), list(items))
            return {'list': items, 'page': pg, 'pagecount': 999,
                    'limit': 90, 'total': 999999}
        except Exception as e:
            return {'list': [self._fail_item(e)], 'page': pg, 'pagecount': 1, 'limit': 90, 'total': 0}

    # ------------------------------------------------------------ 详情
    def detailContent(self, ids):
        url = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        if str(url) == 'err':
            return {'list': [{'vod_id': 'err', 'vod_name': '加载失败，请返回重试', 'vod_pic': '', 'vod_remarks': '', 'vod_content': self._last_err, 'type_name': '', 'vod_actor': '', 'vod_play_from': LINES, 'vod_play_url': '播放$err'}]}
        url = self._abs(url)
        vod = {'vod_id': url, 'vod_name': '', 'vod_pic': '', 'vod_remarks': '',
               'vod_content': '', 'type_name': '', 'vod_actor': '',
               'vod_play_from': LINES,
               'vod_play_url': '播放$' + url}
        try:
            page = self._get(url)
            m3 = re.search(r'href="([^"]+\.m3u8[^"]*)"', page)
            if m3:
                self._play_cache[urllib.parse.urlparse(url).path] = (time.time(), self._abs(m3.group(1)))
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
        except Exception as e:
            vod['vod_name'] = vod['vod_name'] or ('加载失败: ' + str(e)[:80])
            vod['vod_content'] = (vod['vod_content'] + '\n加载失败: ' + str(e)[:120]).strip()
        return {'list': [vod]}

    # ------------------------------------------------------------ 搜索
    def searchContent(self, key, quick=False, pg='1'):
        pg = int(pg or 1)
        try:
            items = self._parse_list(self._get(self.host + self._search_path(key, pg)))
            if not items:
                raise RuntimeError('列表为空')
            return {'list': items, 'page': pg, 'pagecount': 999,
                    'limit': 90, 'total': 999999}
        except Exception as e:
            return {'list': [self._fail_item(e)]}

    # ------------------------------------------------------------ 播放
    def playerContent(self, flag, id, vipFlags=None):
        url = self._abs(id)
        header = {'User-Agent': self._ua, 'Referer': url}
        # 详情页已抓到 m3u8 并缓存时直接回，不再重抓整页(旧版详情丢弃
        # m3u8、播放再抓一遍且最多3轮，是播放20秒的主因)
        ckey = urllib.parse.urlparse(url).path
        cached = self._play_cache.get(ckey)
        if cached and time.time() - cached[0] < 600:
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': cached[1], 'header': header, 'format': 'application/x-mpegURL'}
        for _ in range(2):
            try:
                page = self._get(url)
            except Exception:
                break
            m = re.search(r'href="([^"]+\.m3u8[^"]*)"', page)
            if m:
                direct = self._abs(m.group(1))
                self._play_cache[ckey] = (time.time(), direct)
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': direct, 'header': header, 'format': 'application/x-mpegURL'}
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
_SNAP_B64 = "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"
_OrigSpider = Spider


class Spider(_OrigSpider):
    def homeContent(self, filter=None):
        # 不再后台预热：预热抓首页大页与用户点分类/播放抢带宽
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            classes = [c for c in snap.get("class", []) if not BAD.search(str(c.get("type_name") or ""))]
            lst = [v for v in snap.get("list", []) if not BAD.search(str(v.get("vod_name") or ""))]
            return {"class": classes, "filters": snap.get("filters", {}), "list": lst}
        except Exception:
            return super().homeContent(filter)
