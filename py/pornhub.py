import base64
import zlib
# -*- coding: utf-8 -*-
# Pornhub (https://www.pornhub.com) TVBox Python 源（通用壳）
#
# 站点结构（2026-12-15 实测，flashvars JSON 型）：
#   热门：/video?o=mv，最新：/video?o=cm，翻页加 &page=<页>（从 2 起）。
#   分类：/video?c=<id>，翻页 &page=<页>。栏目从 /categories 页
#         <a href="/video?c=<id>" alt="名"> 动态取（实测上百个），
#         取不到时用内置搜索词兜底栏目。
#   搜索：/video/search?search=<词>，翻页 &page=<页>；多词用 + 连接。
#   列表：li.pcVideoListItem 块，data-video-vkey 是视频 id，
#         标题在 view_video 链接 title 属性，封面 img src，
#         var.duration 时长、views 里 var 观看量、usernameWrap 上传者。
#   详情：og:title/og:image，categoriesWrapper 里分类链接进 type_name。
#   播放：详情页 var flashvars_<id> = {...} JSON，mediaDefinitions 数组
#         每项 format=hls、quality=1080/720/480/240、videoUrl 明文 m3u8，
#         本源按清晰度做多条线路（如 1080P$$$720P$$$480P$$$240P），
#         直链缓存 10 分钟，拿不到时 parse:1 交壳子嗅探。
#   vod_id 只存 viewkey，详情 URL 固定拼 /view_video.php?viewkey=<id>，
#   换域名收藏不失效。
# 自动换域名：候选 www.pornhub.com > cn.pornhub.com > pornhub.com >
#   www.pornhub.net，页面校验不过（小页面/被跳回首页）自动切下一个，
#   失败域名冷却 10 分钟。注意该站偶尔把列表页 302 跳回首页，
#   本源把「请求非首页却落在首页」判无效并重试/换域名。
# extend 可传 JSON {"host": "https://新域名", "hosts": ["https://备用"]}
# 或直接传域名 URL 字符串；extend 域名优先于内置候选。
import sys
import re
import json
import time
import html as _html
import urllib.request
import urllib.error
import urllib.parse


SITE = 'https://www.pornhub.com'
DEFAULT_HOSTS = [
    'https://www.pornhub.com',
    'https://cn.pornhub.com',
    'https://pornhub.com',
    'https://www.pornhub.net',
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
        self._play_cache = {}  # viewkey -> (ts, [(quality, url), ...])
        self._meta_cache = {}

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
        return 'Pornhub'

    @staticmethod
    def _valid(page, path, final_path):
        if not page or len(page) < 100000:
            return False
        if 'Just a moment' in page or 'cf_chl' in page:
            return False
        # 列表/详情页偶尔被 302 跳回首页，判无效重试
        if path not in ('/', '') and final_path in ('/', ''):
            return False
        return ('pcVideoListItem' in page or 'flashvars' in page
                or 'viewkey=' in page)

    def _fetch_once(self, host, path):
        req = urllib.request.Request(host + path, headers={
            'User-Agent': self._ua,
            'Accept': 'text/html,application/xhtml+xml,*/*',
            'Accept-Language': 'en-US,en;q=0.8,zh-CN;q=0.6',
            'Referer': host + '/',
            'Cookie': 'age_verified=1; platform=pc',
        })
        with urllib.request.urlopen(req, timeout=25) as r:
            final = r.geturl()
            data = r.read()
            charset = r.headers.get_content_charset() or 'utf-8'
        page = data.decode(charset, 'ignore')
        real_host, final_path = host, ''
        try:
            u = urllib.parse.urlparse(final)
            if u.netloc:
                real_host = u.scheme + '://' + u.netloc
            final_path = u.path
        except Exception:
            pass
        return real_host, final_path, page

    def _get(self, url, referer=''):
        """带自动换域名的 GET：当前域名无效就切镜像重试同一路径。"""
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
                    real_host, final_path, page = self._fetch_once(host, path)
                    last_page = page
                    if self._valid(page, path, final_path):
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

    def _abs(self, url):
        url = _html.unescape(str(url or '')).strip()
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('/'):
            return self.host + url
        return url

    # ------------------------------------------------------------ 列表解析
    def _parse_list(self, page):
        items = []
        seen = set()
        for block in (page or '').split('pcVideoListItem')[1:]:
            m = re.search(r'data-video-vkey="([A-Za-z0-9]+)"', block)
            if not m:
                m = re.search(r'viewkey=([A-Za-z0-9]+)', block)
            if not m:
                continue
            vkey = m.group(1)
            if vkey in seen:
                continue
            tm = re.search(r'href="/view_video\.php\?viewkey=%s"[^>]*title="([^"]*)"' % vkey, block)
            if not tm:
                tm = re.search(r'<span class="title">\s*<a[^>]*title="([^"]*)"', block)
            title = self._clean(tm.group(1)) if tm else ''
            pm = re.search(r'<img[^>]+src="([^"]+)"', block)
            pic = self._abs(pm.group(1)) if pm else ''
            parts = []
            dm = re.search(r'class="[^"]*duration[^"]*"[^>]*>([^<]+)<', block)
            if dm:
                parts.append(dm.group(1).strip())
            vm = re.search(r'class="views"[^>]*>(.*?)</span>', block, re.S)
            if vm:
                vn = re.search(r'([0-9][0-9.,]*[KM]?)', self._clean(vm.group(1)))
                if vn:
                    parts.append(vn.group(1) + ' views')
            am = re.search(r'class="usernameWrap"[^>]*>.*?<a[^>]*>([^<]+)<',
                           block, re.S)
            actor = self._clean(am.group(1)) if am else ''
            seen.add(vkey)
            item = {
                'vod_id': vkey,
                'vod_name': title or vkey,
                'vod_pic': pic,
                'vod_remarks': ' · '.join(parts),
                'vod_actor': actor,
            }
            items.append(item)
            self._meta_cache[vkey] = item
        return items

    def _search_path(self, key, pg):
        term = '+'.join(str(key).strip().split())
        path = '/video/search?search=' + urllib.parse.quote(term, safe='+')
        if pg > 1:
            path += '&page=%d' % pg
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
            cat_page = self._get(self.host + '/categories')
        except Exception:
            cat_page = page
        for m in re.finditer(r'href="/video\?c=(\d+)" alt="([^"]+)"',
                             cat_page or ''):
            cid, name = m.group(1), self._clean(m.group(2))
            if cid in seen or not name:
                continue
            seen.add(cid)
            found.append({'type_id': 'cat:' + cid, 'type_name': name})
        if len(found) >= 5:
            classes.extend(found)
        else:
            classes.extend({'type_id': t, 'type_name': n}
                           for t, n in FALLBACK_CATEGORIES[2:])
        self._classes = classes

    def homeContent(self, filter=None):
        try:
            if self._classes is None:
                self._load_home()
        except Exception:
            self._classes = [{'type_id': t, 'type_name': n}
                             for t, n in FALLBACK_CATEGORIES]
            self._home_items = self._home_items or []
        return {'class': self._classes, 'filters': {}, 'list': self.homeVideoContent().get('list') or []}

    def homeVideoContent(self):
        try:
            if self._home_items is None:
                self._load_home()
            return {'list': self._home_items or []}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        tid = str(tid or '')
        try:
            if tid == 'best':
                path = '/video?o=mv'
            elif tid == 'new':
                path = '/video?o=cm'
            elif tid.startswith('cat:'):
                path = '/video?c=' + tid[4:]
            elif tid.startswith('search:'):
                return self.searchContent(tid[7:], False, pg)
            else:
                path = '/video'
            if pg > 1:
                path += '&page=%d' % pg
            items = self._parse_list(self._get(self.host + path))
        except Exception:
            items = []
        return {'list': items, 'page': pg, 'pagecount': 9999,
                'limit': len(items), 'total': 999999}

    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        try:
            items = self._parse_list(
                self._get(self.host + self._search_path(key, pg)))
        except Exception:
            items = []
        return {'list': items, 'page': pg, 'pagecount': 9999,
                'limit': len(items), 'total': 999999}

    # ------------------------------------------------------------ 详情/播放
    def _detail_url(self, vid):
        vid = str(vid or '').strip()
        if vid.startswith('http'):
            return vid
        m = re.search(r'viewkey=([A-Za-z0-9]+)', vid)
        if m:
            vid = m.group(1)
        return self.host + '/view_video.php?viewkey=' + vid

    @staticmethod
    def _viewkey(vid):
        m = re.search(r'viewkey=([A-Za-z0-9]+)', str(vid or ''))
        if m:
            return m.group(1)
        return str(vid or '').strip().strip('/')

    def _streams(self, page):
        """flashvars mediaDefinitions -> [(quality, url)] 清晰度降序。"""
        m = re.search(r'var flashvars_\d+ = (\{.*?\});\s*\n', page or '', re.S)
        if not m:
            m = re.search(r'flashvars_\d+ = (\{.*?\});', page or '', re.S)
        out = []
        if m:
            try:
                fv = json.loads(m.group(1))
                for d in fv.get('mediaDefinitions') or []:
                    if not isinstance(d, dict):
                        continue
                    url = d.get('videoUrl') or ''
                    if not url:
                        continue
                    q = str(d.get('quality') or '')
                    out.append((q, url))
            except Exception:
                pass
        if not out:
            for url in re.findall(r'https?://[^"\']+\.m3u8[^"\']*', page or ''):
                out.append(('', _html.unescape(url)))
                break

        def qnum(q):
            n = re.search(r'\d+', q or '')
            return int(n.group(0)) if n else 0

        # 无清晰度的 get_media 中转项在有明确清晰度时丢弃
        if any(q for q, _ in out):
            out = [(q, u) for q, u in out if q]
        out.sort(key=lambda x: -qnum(x[0]))
        # 同清晰度只留一条
        dedup, seen = [], set()
        for q, url in out:
            if q in seen:
                continue
            seen.add(q)
            dedup.append((q, url))
        return dedup

    def _fetch_streams(self, vkey):
        cached = self._play_cache.get(vkey)
        if cached and time.time() - cached[0] < 600:
            return cached[1]
        streams = []
        for _ in range(3):
            try:
                page = self._get(self._detail_url(vkey))
            except Exception:
                break
            streams = self._streams(page)
            if streams:
                break
        if streams:
            self._play_cache[vkey] = (time.time(), streams)
        return streams

    def detailContent(self, ids):
        vid = ids[0] if ids else ''
        vkey = self._viewkey(vid)
        url = self._detail_url(vid)
        meta = self._meta_cache.get(vkey) or {}
        title = meta.get('vod_name') or vkey
        pic = meta.get('vod_pic') or ''
        actor = meta.get('vod_actor') or ''
        type_name = ''
        content = ''
        streams = []
        try:
            page = self._get(url)
            m = re.search(r'property="og:title" content="([^"]+)"', page)
            if m:
                title = self._clean(m.group(1)) or title
            m = re.search(r'property="og:image" content="([^"]+)"', page)
            if m:
                pic = self._abs(m.group(1))
            m = re.search(r'property="og:description" content="([^"]+)"', page)
            if m:
                content = self._clean(m.group(1))
            ci = page.find('categoriesWrapper')
            if ci >= 0:
                cats = [self._clean(x) for x in re.findall(
                    r'<a[^>]+href="(?:/video\?c=\d+|/categories/[^"]+)"[^>]*>([^<]+)</a>',
                    page[ci:ci + 4000])]
                cats = [c for c in cats if c]
                if cats:
                    type_name = cats[0]
                    if len(cats) > 1:
                        content = (content + '\n分类：' + ' / '.join(cats)).strip()
            streams = self._streams(page)
            if streams:
                self._play_cache[vkey] = (time.time(), streams)
        except Exception:
            pass
        if streams:
            lines = '$$$'.join((q + 'P') if q else 'HLS' for q, _ in streams)
            episodes = '$$$'.join('播放$' + vkey for _ in streams)
        else:
            lines = 'HLS'
            episodes = '播放$' + vkey
        vod = {
            'vod_id': vkey,
            'vod_name': title,
            'vod_pic': pic,
            'type_name': type_name,
            'vod_year': '',
            'vod_area': '',
            'vod_remarks': meta.get('vod_remarks') or '',
            'vod_actor': actor,
            'vod_director': '',
            'vod_content': content,
            'vod_play_from': lines,
            'vod_play_url': episodes,
        }
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        vkey = self._viewkey(id)
        url = self._detail_url(id)
        header = {'User-Agent': self._ua, 'Referer': url}
        streams = self._fetch_streams(vkey)
        if streams:
            want = re.search(r'\d+', str(flag or ''))
            chosen = ''
            if want:
                for q, u in streams:
                    if q == want.group(0):
                        chosen = u
                        break
            if not chosen:
                chosen = streams[0][1]
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': chosen, 'header': header, 'format': 'application/x-mpegURL' if '.m3u8' in str(chosen) else 'video/mp4'}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': 'application/x-mpegURL' if '.m3u8' in str(url) else 'video/mp4'}

    # ------------------------------------------------------------ 壳子杂项
    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4)(\?|$)', str(url or '')))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def action(self, action):
        return {}

    def destroy(self):
        return None

    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]


# ---- 首屏快照：栏目秒出，后台预热首页列表 ----
_SNAP_B64 = "eNp9WEuO20YQvQqhVQIbiCiJ+ng3kq3xJCOMIAozCILAaJJlqaMmm+lPPPJggAC5Q7LJAbIJkFM5yC3SA3tj1CsvtBD1il2fV6+q9TCojfJ+8CL74WEQzj290U36MqjIh8Hz7OOjTrX09PDf3/7+74+/Bo/Ps8+wHb1j0A9//vrh938YtFbhxWjO0BsVoiOMXnD01fUaYvMZw76qbHeG4HHBwBedMvjF85yBb0zzzfc2dofsq3z+7GvsPHfomnylVQfhU+7S/uiIvG1xcvKc+/Wt6lVHHhvw1C/1Idvr4LH/E4bfxsroGr98ytAr5YK1ONp8yJ2xXaMOQqw8OStHqu21ECp//aXqDlX6QPwMpualrk84NSPAYp9oXKmghYinnMvlz1G7gNHcoeUdRE4W3JnSGputqVVGog7P56v72kSvfxE6kRtcdYGcU7UW+qYAASePjMy4fMhPmQ7X2xL3MG/hVgWKDqIXnP0XTlXYDw71UtvOeZRLVZ29Dik7X1CHfMJPWdJRd022P1JW1pT6GBcccvXCY/QMMEl7uo/KZBuJHyAmk7pTINMYod/9ZIXkDjlfl06910ZK8QKE4HTQ/iiQG8BjR6kgQiU4Pp5O6iTkZgiEzgctKEvOo12RoSoFgEfTbAwsjPXUZCvVP8kLLnTBNWxlk0AaWZJGgIMr63ujzgIeuBbrkzUNjh3MhNj6ow0CM0Bq31ONyzzjvry0aT5Rtk2tE5wcdgHELzqLq83JvSbC/heA2R9FOLtxB+VbYb0ARiK5C6D268Q9ciIBF8BA5uuCd8PaUScUAXB1HTth6ZqDRepStaInvEyX5FpBJEacO69V10gqNMoB3DW1FTbRfJiDAdiIksWb8SooUeHyIafZd8kVKVbeV9eJ7p3CjYJWbu+lVasAirWJvo5GuWxDQgAgn8lI2BX5Aak/BMkBed8qZxsML8YILSjtCEyKrfZeIuR8AfC2qZP640EN4De3wgwF2Oj9ObtOO6jkEDDaUWKZEC9Q712aKq9JYfkG7bqzT/oqzYcC7MU7mzo2CESYzgA+Ho5ZSfe4r7iY7VKaxOWMU7+sj9aaLyxmoMhla8UaSNu3uFtNJlxhy0B9tk55Ul7ILKhdmWZcn93gyMdjhNd9ICXcDospP2KvQrrBJY7cpUuooEX8oL09C/v9mNfjNk2utzod8Wl5F3be+Ui2XNnYG5KOXMiGG9uQEQ7kYd3qVB9BNKecNHdU1SqN/B/TD2+1SbeBpz9aHh4f/wdLFXH8"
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
