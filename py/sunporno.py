import base64
import zlib
# -*- coding: utf-8 -*-
# SunPorno (https://www.sunporno.com) TVBox Python 源（通用壳）
#
# 站点结构（2026-12-15 实测，KVS 引擎变体）：
#   热门 /trending/、最新 /recent/、高分 /top-rated/，
#   分类走标签页 /tags/<slug>/，搜索 /s/<词>/（会跳到对应标签页），
#   翻页统一加 <页>/。栏目用精选标签表（type_id 纯字母 slug）。
#   列表：a.item 块，href=/v/<id>/<slug>/，img src 封面、
#         duration 时长、video-title 标题、video-views 观看量。
#   详情必须带 slug，vod_id 存站内路径，换域名收藏不失效。
#   播放：详情页 flashvars video_url 是 get_file 明文 mp4 直链
#         （480p 免费，720p 等高清线路指向登录页，本源自动过滤
#         登录跳转，只留能播的线路），直链缓存 10 分钟，
#         拿不到时 parse:1 交壳子嗅探。video_tags 进简介。
# 自动换域名：www.sunporno.com > sunporno.com，校验不过自动切，
#   失败域名冷却 10 分钟。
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


SITE = 'https://www.sunporno.com'
DEFAULT_HOSTS = [
    'https://www.sunporno.com',
    'https://sunporno.com',
]
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
ORDER_IDS = {
    'best': '/trending/',
    'new': '/recent/',
    'toprated': '/top-rated/',
}
FALLBACK_CATEGORIES = [
    ('best', '热门'),
    ('new', '最新'),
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
        self._meta_cache = {}
        self._play_cache = {}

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
        return 'SunPorno'

    @staticmethod
    def _valid(page):
        if not page or len(page) < 50000:
            return False
        if 'Just a moment' in page or 'cf_chl' in page:
            return False
        return ('video-title' in page or 'video_url' in page
                or '/tags/' in page)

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
        for block in (page or '').split('class="item')[1:]:
            m = re.search(r'href="(?:https?://[^"/]+)?(/v/\d+/[^"]+)"',
                          block)
            if not m:
                continue
            path = m.group(1)
            if path in seen:
                continue
            tm = re.search(r'class="video-title">([^<]+)<', block)
            if not tm:
                tm = re.search(r'<img[^>]+alt="([^"]+)"', block)
            pm = re.search(r'<img[^>]+src="([^"]+)"', block)
            parts = []
            dm = re.search(r'class="duration">([^<]+)<', block)
            if dm:
                parts.append(dm.group(1).strip())
            vm = re.search(r'class="video-views">([^<]+)<', block)
            if vm:
                parts.append(vm.group(1).strip() + ' views')
            seen.add(path)
            item = {
                'vod_id': path,
                'vod_name': self._clean(tm.group(1)) if tm else path,
                'vod_pic': self._abs(pm.group(1)) if pm else '',
                'vod_remarks': ' · '.join(parts),
                'vod_actor': '',
            }
            items.append(item)
            self._meta_cache[path] = item
            if len(items) >= 30:
                break
        return items

    def _load_home(self):
        page = self._get(self.host + '/')
        self._home_items = self._parse_list(page)
        classes = [{'type_id': t, 'type_name': n}
                   for t, n in FALLBACK_CATEGORIES[:3]]
        classes.extend({'type_id': t, 'type_name': n}
                       for t, n in FALLBACK_CATEGORIES[3:])
        self._classes = classes

    def homeContent(self, filter=None):
        # 栏目写死，列表一并带上（部分壳子只认 homeContent 的 list）
        if self._classes is None:
            self._classes = [{'type_id': t, 'type_name': n}
                             for t, n in FALLBACK_CATEGORIES]
        if self._home_items is None:
            try:
                self._home_items = self._parse_list(
                    self._get(self.host + '/trending/'))
            except Exception:
                self._home_items = []
        return {'class': self._classes, 'filters': {}, 'list': self._home_items or []}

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
            if tid in ORDER_IDS:
                path = ORDER_IDS[tid]
            elif tid:
                path = '/tags/%s/' % tid
            else:
                path = '/trending/'
            if pg > 1:
                path += '%d/' % pg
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
            term = urllib.parse.quote(
                '-'.join(str(key).strip().split()), safe='-')
            path = '/s/%s/' % term
            if pg > 1:
                path += '%d/' % pg
            items = self._parse_list(self._get(self.host + path))
        except Exception:
            items = []
        return {'list': items, 'page': pg, 'pagecount': 9999,
                'limit': len(items), 'total': 999999}

    # ------------------------------------------------------------ 详情/播放
    def _detail_path(self, vid):
        vid = str(vid or '').strip()
        if vid.startswith('http'):
            return urllib.parse.urlparse(vid).path
        if not vid.startswith('/'):
            vid = '/' + vid
        return vid

    @staticmethod
    def _streams(page):
        fields = dict(re.findall(r"(video\w*):\s*'([^']*)'", page or ''))
        out = []
        for key in ('video_url', 'video_alt_url', 'video_alt_url2',
                    'video_alt_url3'):
            url = fields.get(key) or ''
            if not url or 'login' in url:
                continue
            label = fields.get(key + '_text') or 'MP4'
            out.append((label.strip(), url))

        def qnum(label):
            n = re.search(r'\d+', label or '')
            return int(n.group(0)) if n else 0

        out.sort(key=lambda x: -qnum(x[0]))
        return out

    def _fetch_streams(self, path):
        cached = self._play_cache.get(path)
        if cached and time.time() - cached[0] < 600:
            return cached[1]
        streams = []
        for _ in range(2):
            try:
                page = self._get(self.host + path)
            except Exception:
                break
            streams = self._streams(page)
            if streams:
                break
        if streams:
            self._play_cache[path] = (time.time(), streams)
        return streams

    def detailContent(self, ids):
        path = self._detail_path(ids[0] if ids else '')
        meta = self._meta_cache.get(path) or {}
        title = meta.get('vod_name') or path
        pic = meta.get('vod_pic') or ''
        type_name = ''
        content = ''
        streams = []
        try:
            page = self._get(self.host + path)
            m = re.search(r'property="og:title" content="([^"]+)"', page)
            if m:
                title = self._clean(m.group(1)) or title
            m = re.search(r'property="og:image" content="([^"]+)"', page)
            if m:
                pic = self._abs(m.group(1))
            m = re.search(r'property="og:description" content="([^"]+)"',
                          page)
            if m:
                content = self._clean(m.group(1))
            m = re.search(r"video_tags:\s*'([^']*)'", page)
            if m and m.group(1).strip():
                cats = [c.strip() for c in m.group(1).split(',') if c.strip()]
                if cats:
                    type_name = cats[0]
                    content = (content + '\n标签：' + ' / '.join(cats)).strip()
            streams = self._streams(page)
            if streams:
                self._play_cache[path] = (time.time(), streams)
        except Exception:
            pass
        if not streams:
            try:
                streams = self._fetch_streams(path)
            except Exception:
                streams = []
        if streams:
            lines = '$$$'.join(label for label, _ in streams)
            episodes = '$$$'.join('播放$' + path for _ in streams)
        else:
            lines = 'MP4'
            episodes = '播放$' + path
        vod = {
            'vod_id': path,
            'vod_name': title,
            'vod_pic': pic,
            'type_name': type_name,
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
        path = self._detail_path(id)
        url = self.host + path
        header = {'User-Agent': self._ua, 'Referer': url}
        streams = self._fetch_streams(path)
        if streams:
            flag = str(flag or '')
            chosen = ''
            for label, u in streams:
                if label.lower() == flag.lower():
                    chosen = u
                    break
            if not chosen:
                chosen = streams[0][1]
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': self._abs(chosen), 'header': header, 'format': 'application/x-mpegURL' if '.m3u8' in str(self._abs(chosen)) else 'video/mp4'}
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
_SNAP_B64 = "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"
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
            return {"class": snap.get("class", []), "filters": snap.get("filters", {}), "list": snap.get("list", [])}
        except Exception:
            return super().homeContent(filter)
