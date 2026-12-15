import base64
import zlib
# -*- coding: utf-8 -*-
# Eporner (https://www.eporner.com) TVBox Python 源（通用壳）
#
# 站点结构（2026-12-15 实测，官方 API 型，与前几份都不同）：
#   列表走官方公开 API：
#     /api/v2/video/search/?query=<词|all>&per_page=30&page=<页>
#       &thumbsize=big&order=<排序>&gay=0&lq=0&format=json
#     order 可选 latest/most-popular/top-weekly/top-monthly/top-rated/
#     longest；返回 videos[]：id/title/keywords/views/rate/url/added/
#     length_min/default_thumb.src。栏目用排序榜单 + 搜索词分类。
#   播放直链不在详情页里，要两步：
#     1) GET /embed/<id>/ 取 EP.video.player.hash（32 位 hex）；
#     2) hash 按播放器 JS 规则变换：切 4 段 8 位 hex，各段
#        parseInt(16) 转 36 进制再拼接；
#     3) GET /xhr/video/<id>?hash=<变换后>&domain=www.eporner.com
#        &pixelRatio=1&playerWidth=1280&playerHeight=720
#        &fallback=false&embed=false&supportedFormats=hls,mp4&_=<毫秒>
#        返回 sources.mp4.<清晰度>.src 明文 mp4（1080p..240p）
#        与 sources.hls.auto.src m3u8。本源做 HLS + 各清晰度线路，
#        直链带签名缓存 10 分钟，拿不到时 parse:1 交壳子嗅探 embed 页。
#   vod_id 只存站内 id，换域名收藏不失效。
# 自动换域名：www.eporner.com > cn.eporner.com > eporner.com，
#   校验不过自动切，失败域名冷却 10 分钟。API 在部分地区/网络下
#   可能被年龄验证页或拦截挡住（列表为空），此时自动改走 HTML
#   列表页解析兜底（/cat/<词>/<页>/、首页 div.mb 块）。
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


SITE = 'https://www.eporner.com'
DEFAULT_HOSTS = [
    'https://www.eporner.com',
    'https://cn.eporner.com',
    'https://eporner.com',
]
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
# 栏目：排序榜单 + 搜索词分类（API 无分类接口，搜索词等效）
# type_id 用纯字母（部分壳子对冒号/连字符 id 处理异常会导致栏目不显示）
CATEGORIES = [
    ('best', '热门'),
    ('new', '最新'),
    ('popular', '最多观看'),
    ('toprated', '最高评分'),
    ('asian', '亚洲'),
    ('japanese', '日本'),
    ('korean', '韩国'),
    ('chinese', '中国'),
    ('amateur', '素人'),
    ('massage', '按摩'),
    ('mature', '熟女'),
    ('milf', 'MILF'),
    ('cosplay', 'Cosplay'),
    ('lesbian', '女同'),
    ('threesome', '3P'),
    ('hardcore', 'Hardcore'),
]
ORDER_IDS = {
    'best': 'top-weekly',
    'new': 'latest',
    'popular': 'most-popular',
    'toprated': 'top-rated',
}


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
        self._home_items = None
        self._meta_cache = {}
        self._play_cache = {}  # id -> (ts, [(label, url), ...])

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
        return 'Eporner'

    def _fetch_once(self, host, path):
        req = urllib.request.Request(host + path, headers={
            'User-Agent': self._ua,
            'Accept': 'application/json,text/html,*/*',
            'Accept-Language': 'en-US,en;q=0.8,zh-CN;q=0.6',
            'Referer': host + '/',
            'X-Requested-With': 'XMLHttpRequest',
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

    @staticmethod
    def _valid(page, path):
        if not page or len(page) < 500:
            return False
        if 'Just a moment' in page or 'cf_chl' in page:
            return False
        if '/api/' in path:
            return '"videos"' in page
        if '/xhr/video/' in path:
            return '"sources"' in page
        if '/embed/' in path:
            return 'EP.video.player.hash' in page
        if 'Age verification' in page or 'agegate' in page:
            return False
        return 'mbtit' in page or '/video-' in page

    def _get(self, url, referer=''):
        """带自动换域名的 GET。"""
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
                    if self._valid(page, path):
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

    # ------------------------------------------------------------ API 列表
    def _html_list(self, query, order, pg):
        """API 不通时的 HTML 兜底：div.mb 块解析。"""
        term = re.sub(r'[^a-z0-9]+', '-',
                      str(query or '').strip().lower()).strip('-')
        if term and term != 'all':
            paths = ['/cat/%s/%s' % (term, ('%d/' % pg) if pg > 1 else ''),
                     '/tag/%s/%s' % (term, ('%d/' % pg) if pg > 1 else '')]
        else:
            paths = ['/' if pg <= 1 else '/%d/' % pg]
        for path in paths:
            try:
                page = self._get(self.host + path)
            except Exception:
                continue
            items = []
            seen = set()
            for block in (page or '').split('<div class="mb"')[1:]:
                m = re.search(r'href="/video-([A-Za-z0-9]+)/', block)
                if not m or m.group(1) in seen:
                    continue
                vid = m.group(1)
                tm = re.search(r'class="mbtit"><a[^>]*>([^<]+)</a>', block)
                pm = re.search(r'<img[^>]+src="([^"]+)"', block)
                parts = []
                dm = re.search(r'class="mbtim"[^>]*>([^<]+)<', block)
                if dm:
                    parts.append(dm.group(1).strip())
                vm = re.search(r'class="mbvie"[^>]*>([^<]+)<', block)
                if vm:
                    parts.append(vm.group(1).strip() + ' views')
                seen.add(vid)
                item = {
                    'vod_id': vid,
                    'vod_name': self._clean(tm.group(1)) if tm else vid,
                    'vod_pic': pm.group(1) if pm else '',
                    'vod_remarks': ' · '.join(parts),
                    'vod_actor': '',
                }
                items.append(item)
                self._meta_cache[vid] = dict(item)
            if items:
                return items
        return []

    def _api_list(self, query, order, pg):
        try:
            items = self._api_list_api(query, order, pg)
        except Exception:
            items = []
        if items:
            return items
        return self._html_list(query, order, pg)

    def _api_list_api(self, query, order, pg):
        params = {
            'query': query or 'all',
            'per_page': 30,
            'page': pg,
            'thumbsize': 'big',
            'order': order or 'top-weekly',
            'gay': 0,
            'lq': 0,
            'format': 'json',
        }
        path = '/api/v2/video/search/?' + urllib.parse.urlencode(params)
        data = json.loads(self._get(self.host + path))
        items = []
        for v in data.get('videos') or []:
            if not isinstance(v, dict) or not v.get('id'):
                continue
            thumb = v.get('default_thumb') or {}
            parts = []
            if v.get('length_min'):
                parts.append(str(v['length_min']))
            if v.get('views'):
                parts.append('%s views' % v['views'])
            if v.get('rate'):
                parts.append('★' + str(v['rate']))
            item = {
                'vod_id': str(v['id']),
                'vod_name': self._clean(v.get('title')) or str(v['id']),
                'vod_pic': thumb.get('src') or '',
                'vod_remarks': ' · '.join(parts),
                'vod_actor': '',
            }
            items.append(item)
            meta = dict(item)
            meta['keywords'] = v.get('keywords') or ''
            meta['added'] = v.get('added') or ''
            self._meta_cache[item['vod_id']] = meta
        return items

    def homeContent(self, filter=None):
        result = {'class': [{'type_id': t, 'type_name': n}
                            for t, n in CATEGORIES]}
        # 部分壳子只认 homeContent 里带的 list，一并给上
        try:
            result['list'] = self.homeVideoContent().get('list') or []
        except Exception:
            result['list'] = []
        return result

    def homeVideoContent(self):
        try:
            if self._home_items is None:
                self._home_items = self._api_list('all', 'top-weekly', 1)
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
            if tid in ORDER_IDS:
                items = self._api_list('all', ORDER_IDS[tid], pg)
            elif tid.startswith('order:'):
                items = self._api_list('all', tid[6:], pg)
            elif tid.startswith('search:'):
                items = self._api_list(tid[7:], 'top-weekly', pg)
            elif tid:
                items = self._api_list(tid, 'top-weekly', pg)
            else:
                items = self._api_list('all', 'top-weekly', pg)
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
            items = self._api_list(str(key).strip(), 'top-weekly', pg)
        except Exception:
            items = []
        return {'list': items, 'page': pg, 'pagecount': 9999,
                'limit': len(items), 'total': 999999}

    # ------------------------------------------------------------ 详情/播放
    @staticmethod
    def _vid(vid):
        m = re.search(r'video-([A-Za-z0-9]+)', str(vid or ''))
        if m:
            return m.group(1)
        m = re.search(r'/embed/([A-Za-z0-9]+)', str(vid or ''))
        if m:
            return m.group(1)
        return str(vid or '').strip().strip('/')

    @staticmethod
    def _transform_hash(h):
        # 播放器 JS 规则：4 段 8 位 hex -> 各段 16 进制转 36 进制拼接
        digs = '0123456789abcdefghijklmnopqrstuvwxyz'
        out = ''
        for i in range(0, 32, 8):
            n = int(h[i:i + 8], 16)
            s = ''
            while n:
                n, r = divmod(n, 36)
                s = digs[r] + s
            out += s or '0'
        return out

    def _streams(self, vid):
        cached = self._play_cache.get(vid)
        if cached and time.time() - cached[0] < 600:
            return cached[1]
        streams = []
        for _ in range(2):
            try:
                page = self._get(self.host + '/embed/%s/' % vid)
                m = re.search(r"EP\.video\.player\.hash = '([0-9a-f]{32})'",
                              page)
                if not m:
                    continue
                params = {
                    'hash': self._transform_hash(m.group(1)),
                    'domain': urllib.parse.urlparse(self.host).netloc,
                    'pixelRatio': 1,
                    'playerWidth': 1280,
                    'playerHeight': 720,
                    'fallback': 'false',
                    'embed': 'false',
                    'supportedFormats': 'hls,mp4',
                    '_': int(time.time() * 1000),
                }
                path = '/xhr/video/%s?%s' % (
                    vid, urllib.parse.urlencode(params))
                data = json.loads(self._get(self.host + path))
                sources = data.get('sources') or {}
                hls = (sources.get('hls') or {}).get('auto') or {}
                if hls.get('src'):
                    streams.append(('HLS', hls['src']))
                mp4 = sources.get('mp4') or {}
                quals = []
                for label, info in mp4.items():
                    if isinstance(info, dict) and info.get('src'):
                        short = info.get('labelShort') or label
                        quals.append((str(short), info['src']))
                quals.sort(key=lambda x: -int(
                    re.search(r'\d+', x[0]).group(0))
                    if re.search(r'\d+', x[0]) else 0)
                streams.extend(quals)
                if streams:
                    break
            except Exception:
                continue
        if streams:
            self._play_cache[vid] = (time.time(), streams)
        return streams

    def detailContent(self, ids):
        vid = self._vid(ids[0] if ids else '')
        meta = self._meta_cache.get(vid) or {}
        title = meta.get('vod_name') or vid
        pic = meta.get('vod_pic') or ''
        content = ''
        if meta.get('keywords'):
            content = '标签：' + str(meta['keywords'])
        if meta.get('added'):
            content = (content + '\n上传：' + str(meta['added'])).strip()
        streams = []
        try:
            streams = self._streams(vid)
        except Exception:
            pass
        if not meta:
            # 收藏直达详情时列表缓存为空，从 embed 页补标题/封面
            try:
                page = self._get(self.host + '/embed/%s/' % vid)
                m = re.search(r'<title>([^<]+)</title>', page)
                if m:
                    title = self._clean(m.group(1)).replace(
                        ' - EPORNER', '') or title
                m = re.search(r"EP\.video\.player\.poster = '([^']+)'", page)
                if m:
                    pic = m.group(1)
            except Exception:
                pass
        if streams:
            lines = '$$$'.join(label for label, _ in streams)
            episodes = '$$$'.join('播放$' + vid for _ in streams)
        else:
            lines = 'HLS'
            episodes = '播放$' + vid
        vod = {
            'vod_id': vid,
            'vod_name': title,
            'vod_pic': pic,
            'type_name': '',
            'vod_year': '',
            'vod_area': '',
            'vod_remarks': meta.get('vod_remarks') or '',
            'vod_actor': '',
            'vod_director': '',
            'vod_content': content,
            'vod_play_from': lines,
            'vod_play_url': episodes,
        }
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        vid = self._vid(id)
        embed_url = self.host + '/embed/%s/' % vid
        header = {'User-Agent': self._ua, 'Referer': embed_url}
        streams = self._streams(vid)
        if streams:
            flag = str(flag or '')
            chosen = ''
            for label, url in streams:
                if label.lower() == flag.lower():
                    chosen = url
                    break
            if not chosen:
                chosen = streams[0][1]
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': chosen, 'header': header, 'format': 'application/x-mpegURL' if '.m3u8' in str(chosen) else 'video/mp4'}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': embed_url, 'header': header, 'format': 'application/x-mpegURL' if '.m3u8' in str(embed_url) else 'video/mp4'}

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
_SNAP_B64 = "eNpt0s1Kw0AQAOBXCXvuzZtXQRQUvIvINJma6CZZdjdICQFRKYo96MVKDdSDRYsWRXuQgG+Tn+YtTFEPOnvc2W92Z3Y2ZjYHpdiytR0z3RW46znNgrVRadayvkMB+LgIVifTevDIkpb1xwZ4SGiZHpXXr4SKUEQcpIkX98P5w3GVXpAkHQoJGh1TVv10M385Lc56JAuUBwFJybNhOXsjeB8EBKiQXjEYl+kz8QehRMPp9WhS3H4Sbbue8fD8Y2ri4DfdRvSRqtldnmWE+838YM9Qev+8vJoYuI4k1VVvVIzfqfZ4h9jN9Y1V2mSoBIcuwSs/8f+eo2qbJtRUUVz26SdwJaIKfVr50hbBLkjHDg1drv1uJDvNVsfjGuXi88dJ8gWJcxfe"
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
