# -*- coding: utf-8 -*-
# Porntrex (https://www.porntrex.com) TVBox Python 源（2026-12-18 本地修复版，未上传）
# 修复说明：线上 -G 版为旧简版（requests+gzip、详情无兜底抛异常、失败空列表），
# 本版以用户已验收原版为底：继承 base.spider、urllib 无 gzip 头、单请求 6 秒双域名、
# 敏感标题/栏目过滤、分类/搜索失败条目、栏目快照带首页 list（碎光只读 homeContent.list）。
# 播放 get_file 直链与抓页 IP 绑定，我方出口代理轮换 IP 探活 403/410 属测不准，
# 用户壳单 IP 下原版已验收可用，故不加探活门禁降级。
#
# 站点结构（2026-12-15 实测，KVS 引擎型）：
#   热门 /most-popular/、最新 /latest-updates/、高分 /top-rated/，
#   分类 /categories/<slug>/，搜索 /search/<词>/，翻页统一加 <页>/。
#   栏目从 /categories/ 页动态取（链接文本即分类名），取不到用兜底表。
#   type_id 用纯字母/连字符 slug（部分壳子对冒号 id 处理异常）。
#   列表：div.video-item 块，data-item-id、img data-src 封面 alt 标题、
#         durations 时长、viewsthumb 观看量、quality 清晰度。
#   详情必须带 slug：/video/<id>/<slug>（只拼 id 会 404），
#   vod_id 存站内路径，换域名收藏不失效。
#   播放：详情页 flashvars 里 video_url/video_alt_url/video_alt_url2
#         是 get_file 明文 mp4 直链，配套 *_text 是清晰度名
#         （480p/720p HD/1080p FHD），本源按清晰度做多条线路，
#         直链缓存 10 分钟，拿不到时 parse:1 交壳子嗅探。
#         video_categories 字段进 type_name/简介。
# 自动换域名：www.porntrex.com > porntrex.com，校验不过自动切，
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
import base64
import zlib
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        class _BaseSpider(object):
            pass


SITE = 'https://www.porntrex.com'
DEFAULT_HOSTS = [
    'https://www.porntrex.com',
    'https://porntrex.com',
]
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
ORDER_IDS = {
    'best': '/most-popular/',
    'new': '/latest-updates/',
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


BAD = re.compile(r'萝莉|幼女|未成年|少女|学生|师生|偷拍|流出|强奸|'
                 r'loli|lolita|teen|underage|schoolgirl|preteen|child|jailbait', re.I)

def _is_bad(s):
    return bool(BAD.search(str(s or '')))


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
        return 'Porntrex'

    @staticmethod
    def _valid(page):
        if not page or len(page) < 50000:
            return False
        if 'Just a moment' in page or 'cf_chl' in page:
            return False
        return ('video-item' in page or 'video_url' in page
                or '/categories/' in page)

    def _fetch_once(self, host, path):
        req = urllib.request.Request(host + path, headers={
            'User-Agent': self._ua,
            'Accept': 'text/html,application/xhtml+xml,*/*',
            'Accept-Language': 'en-US,en;q=0.8,zh-CN;q=0.6',
            'Referer': host + '/',
        })
        with urllib.request.urlopen(req, timeout=6) as r:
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
        for block in (page or '').split('video-preview-screen video-item')[1:]:
            m = re.search(r'href="(?:https?://[^"/]+)?(/video/\d+/[^"]+)"',
                          block)
            if not m:
                continue
            path = m.group(1)
            if path in seen:
                continue
            tm = re.search(r'class="inf"><a[^>]+title="([^"]+)"', block)
            if not tm:
                tm = re.search(r'<img[^>]+alt="([^"]+)"', block)
            pm = re.search(r'<img[^>]+data-src="([^"]+)"', block)
            parts = []
            dm = re.search(r'class="durations">.*?</i>\s*([^<]+)<', block, re.S)
            if dm:
                parts.append(dm.group(1).strip())
            vm = re.search(r'class="viewsthumb">([^<]+)<', block)
            if vm:
                parts.append(vm.group(1).strip())
            qm = re.search(r'class="quality">([^<]+)<', block)
            if qm:
                parts.append(qm.group(1).strip())
            if _is_bad(tm.group(1) if tm else '') or _is_bad(path):
                continue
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
        return items

    def _load_home(self):
        page = self._get(self.host + '/')
        self._home_items = self._parse_list(page)
        classes = [{'type_id': t, 'type_name': n}
                   for t, n in FALLBACK_CATEGORIES[:3]]
        found = []
        seen = set()
        try:
            cat_page = self._get(self.host + '/categories/')
        except Exception:
            cat_page = ''
        for m in re.finditer(
                r'href="(?:https?://[^"/]+)?/categories/([a-z0-9-]+)/"[^>]*>([^<]{1,40})<',
                cat_page or ''):
            slug, name = m.group(1), self._clean(m.group(2))
            if slug in seen or not name or slug in ORDER_IDS or _is_bad(slug) or _is_bad(name):
                continue
            seen.add(slug)
            found.append({'type_id': slug, 'type_name': name})
        if len(found) >= 5:
            classes.extend(found)
        else:
            classes.extend({'type_id': t, 'type_name': n}
                           for t, n in FALLBACK_CATEGORIES[3:])
        self._classes = classes

    def homeContent(self, filter=None):
        try:
            if self._classes is None:
                self._load_home()
        except Exception:
            self._classes = [{'type_id': t, 'type_name': n}
                             for t, n in FALLBACK_CATEGORIES]
            self._home_items = self._home_items or []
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
                path = '/categories/%s/' % tid
            else:
                path = '/most-popular/'
            if pg > 1:
                path += '%d/' % pg
            items = self._parse_list(self._get(self.host + path))
        except Exception as e:
            items = [{'vod_id': '', 'vod_name': '加载失败: %s' % type(e).__name__,
                      'vod_pic': '', 'vod_remarks': '下拉重试'}] if pg == 1 else []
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
            path = '/search/%s/' % term
            if pg > 1:
                path += '%d/' % pg
            items = self._parse_list(self._get(self.host + path))
        except Exception as e:
            items = [{'vod_id': '', 'vod_name': '加载失败: %s' % type(e).__name__,
                      'vod_pic': '', 'vod_remarks': '下拉重试'}] if pg == 1 else []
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
            if not url:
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
            m = re.search(r"video_categories:\s*'([^']*)'", page)
            if m and m.group(1).strip():
                cats = [c.strip() for c in m.group(1).split(',') if c.strip()]
                if cats:
                    type_name = cats[0]
                    content = (content + '\n分类：' + ' / '.join(cats)).strip()
            streams = self._streams(page)
            if streams:
                self._play_cache[path] = (time.time(), streams)
        except Exception:
            pass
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
