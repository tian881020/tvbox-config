import base64
import zlib
# -*- coding: utf-8 -*-
# RedTube (https://www.redtube.com) TVBox Python 源（通用壳）
#
# 站点结构（2026-12-15 实测，官方 API + 页面直链型）：
#   列表走官方公开 API（api.redtube.com）：
#     ?data=redtube.Videos.searchVideos&output=json
#       &search=<词>&category=<分类名>&page=<页>
#     返回 videos[].video：video_id/title/duration/views/rating/
#     default_thumb/publish_date/tags。分类表走
#     ?data=redtube.Categories.getCategoriesList&output=json 动态取，
#     type_id 用分类名小写连字符（纯字母，防壳子吞栏目）。
#   热门/最新 API 排序参数无效，改走页面 /mostviewed、/newest 解析；
#   API 不通时列表也自动改走 HTML 解析兜底。
#   播放：详情页 /<video_id> 内 mediaDefinitions 数组，videoUrl 是
#         /media/mp4?s=<签名> 明文 mp4 直链（相对路径补域名），
#         本源做 MP4 单线路（有多清晰度时按 quality 拆线），
#         签名直链缓存 10 分钟，拿不到时 parse:1 交壳子嗅探。
#   vod_id 只存数字 video_id，换域名收藏不失效。
# 自动换域名：www.redtube.com > redtube.com，API 域名固定
#   api.redtube.com；校验不过自动切，失败域名冷却 10 分钟。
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


SITE = 'https://www.redtube.com'
API_HOST = 'https://api.redtube.com'
DEFAULT_HOSTS = [
    'https://www.redtube.com',
    'https://redtube.com',
]
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
FALLBACK_CATEGORIES = [
    ('best', '热门'),
    ('new', '最新'),
    ('asian', 'Asian'),
    ('japanese', 'Japanese'),
    ('amateur', 'Amateur'),
    ('milf', 'MILF'),
    ('massage', 'Massage'),
    ('lesbian', 'Lesbian'),
    ('anal', 'Anal'),
    ('blowjob', 'Blowjob'),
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
        return 'RedTube'

    def _fetch(self, url):
        req = urllib.request.Request(url, headers={
            'User-Agent': self._ua,
            'Accept': 'application/json,text/html,*/*',
            'Accept-Language': 'en-US,en;q=0.8,zh-CN;q=0.6',
            'Referer': self.host + '/',
        })
        with urllib.request.urlopen(req, timeout=25) as r:
            final = r.geturl()
            data = r.read()
            charset = r.headers.get_content_charset() or 'utf-8'
        return final, data.decode(charset, 'ignore')

    @staticmethod
    def _valid(page, path, final_path=''):
        if not page or len(page) < 500:
            return False
        if 'Just a moment' in page or 'cf_chl' in page:
            return False
        if 'api.redtube' in path or 'data=redtube' in path:
            return '"videos"' in page or '"categories"' in page \
                or '"video"' in page
        # 列表页偶尔被跳回首页，判无效重试
        req_path = path.split('?')[0]
        if req_path not in ('/', '') and final_path in ('/', ''):
            return False
        return len(page) > 50000 and ('mediaDefinitions' in page
                                      or 'href="/' in page)

    def _get(self, url, referer=''):
        """带自动换域名的 GET；API 域名不换，只重试。"""
        url = str(url)
        if 'api.redtube.com' in url:
            last = None
            for _ in range(3):
                try:
                    _, page = self._fetch(url)
                    if self._valid(page, url):
                        return page
                except Exception as e:
                    last = e
                time.sleep(1)
            if last:
                raise last
            return ''
        if url.startswith('http'):
            u = urllib.parse.urlparse(url)
            path = u.path + (('?' + u.query) if u.query else '')
        else:
            path = url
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
                    final, page = self._fetch(host + path)
                    last_page = page
                    final_path = urllib.parse.urlparse(final).path
                    if self._valid(page, path, final_path):
                        try:
                            u = urllib.parse.urlparse(final)
                            if u.netloc:
                                self.host = u.scheme + '://' + u.netloc
                                self.siteUrl = self.host
                                if self.host not in self.hosts:
                                    self.hosts.insert(0, self.host)
                        except Exception:
                            pass
                        self._bad_until.pop(host, None)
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
        url = _html.unescape(str(url or '')).replace('\\/', '/').strip()
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('/'):
            return self.host + url
        return url

    # ------------------------------------------------------------ API 列表
    def _api(self, params):
        url = API_HOST + '/?' + urllib.parse.urlencode(params)
        return json.loads(self._get(url))

    def _api_list(self, search='', category='', pg=1):
        params = {'data': 'redtube.Videos.searchVideos',
                  'output': 'json', 'page': pg}
        if search:
            params['search'] = search
        if category:
            params['category'] = category
        data = self._api(params)
        items = []
        for entry in data.get('videos') or []:
            v = entry.get('video') if isinstance(entry, dict) else None
            if not v or not v.get('video_id'):
                continue
            parts = []
            if v.get('duration'):
                parts.append(str(v['duration']))
            if v.get('views'):
                parts.append('%s views' % v['views'])
            if v.get('rating'):
                try:
                    parts.append('★%.0f%%' % float(v['rating']))
                except Exception:
                    pass
            item = {
                'vod_id': str(v['video_id']),
                'vod_name': self._clean(v.get('title')) or str(v['video_id']),
                'vod_pic': self._abs(v.get('default_thumb')
                                     or v.get('thumb') or ''),
                'vod_remarks': ' · '.join(parts),
                'vod_actor': '',
            }
            items.append(item)
            meta = dict(item)
            meta['tags'] = v.get('tags') or []
            meta['publish_date'] = v.get('publish_date') or ''
            self._meta_cache[item['vod_id']] = meta
        return items

    def _html_list(self, path):
        """页面列表兜底：/<数字id> 链接 + 附近标题/封面。"""
        page = self._get(self.host + path)
        items = []
        seen = set()
        for m in re.finditer(r'href="/(\d{6,})"[^>]*title="([^"]+)"', page):
            vid, title = m.group(1), self._clean(m.group(2))
            if vid in seen:
                continue
            chunk = page[m.start():m.start() + 1500]
            pm = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', chunk)
            dm = re.search(r'(\d{1,2}:\d{2}(?::\d{2})?)', chunk)
            seen.add(vid)
            item = {
                'vod_id': vid,
                'vod_name': title or vid,
                'vod_pic': self._abs(pm.group(1)) if pm else '',
                'vod_remarks': dm.group(1) if dm else '',
                'vod_actor': '',
            }
            items.append(item)
            self._meta_cache[vid] = dict(item)
        return items

    def _list(self, search='', category='', pg=1, html_path=''):
        items = []
        if html_path:
            try:
                items = self._html_list(html_path)
            except Exception:
                items = []
            if items:
                return items
        try:
            items = self._api_list(search, category, pg)
        except Exception:
            items = []
        if items:
            return items
        if html_path:
            return []
        try:
            return self._html_list('/mostviewed')
        except Exception:
            return []

    # ------------------------------------------------------------ 首页/分类
    def _load_classes(self):
        classes = [{'type_id': 'best', 'type_name': '热门'},
                   {'type_id': 'new', 'type_name': '最新'}]
        found = []
        seen = set()
        try:
            data = self._api({'data': 'redtube.Categories.getCategoriesList',
                              'output': 'json'})
            for c in data.get('categories') or []:
                name = self._clean(c.get('category')) if isinstance(c, dict) \
                    else ''
                if not name:
                    continue
                slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
                if not slug or slug in seen:
                    continue
                seen.add(slug)
                found.append({'type_id': slug, 'type_name': name})
        except Exception:
            found = []
        if len(found) >= 5:
            classes.extend(found)
        else:
            classes.extend({'type_id': t, 'type_name': n}
                           for t, n in FALLBACK_CATEGORIES[2:])
        self._classes = classes

    def homeContent(self, filter=None):
        try:
            if self._classes is None:
                self._load_classes()
        except Exception:
            self._classes = [{'type_id': t, 'type_name': n}
                             for t, n in FALLBACK_CATEGORIES]
        return {'class': self._classes, 'filters': {},
                'list': self.homeVideoContent().get('list') or []}

    def homeVideoContent(self):
        try:
            if self._home_items is None:
                self._home_items = self._list(pg=1)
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
                path = '/mostviewed' + ('' if pg <= 1 else '?page=%d' % pg)
                items = self._list(html_path=path, pg=pg)
            elif tid == 'new':
                items = self._list(pg=pg)
            elif tid:
                category = tid.replace('-', ' ')
                items = self._list(category=category, pg=pg)
            else:
                items = self._list(html_path='/mostviewed')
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
            items = self._list(search=str(key).strip(), pg=pg)
        except Exception:
            items = []
        return {'list': items, 'page': pg, 'pagecount': 9999,
                'limit': len(items), 'total': 999999}

    # ------------------------------------------------------------ 详情/播放
    @staticmethod
    def _vid(vid):
        m = re.search(r'(\d{6,})', str(vid or ''))
        return m.group(1) if m else str(vid or '').strip().strip('/')

    def _streams(self, vid):
        cached = self._play_cache.get(vid)
        if cached and time.time() - cached[0] < 600:
            return cached[1]
        streams = []
        for _ in range(2):
            try:
                page = self._get(self.host + '/' + vid)
            except Exception:
                break
            for m in re.finditer(
                    r'"format":"(mp4|hls)"[^}]*?"videoUrl":"([^"]+)"'
                    r'(?:[^}]*?"quality":"?(\d+)"?)?', page or ''):
                url = self._abs(m.group(2))
                label = (m.group(3) + 'p') if m.group(3) else \
                    m.group(1).upper()
                if url and (label, url) not in streams:
                    streams.append((label, url))
            if not streams:
                for m in re.finditer(r'"videoUrl":"([^"]+)"', page or ''):
                    streams.append(('MP4', self._abs(m.group(1))))
                    break
            if streams:
                break
        if streams:
            self._play_cache[vid] = (time.time(), streams)
        return streams

    def detailContent(self, ids):
        vid = self._vid(ids[0] if ids else '')
        meta = self._meta_cache.get(vid) or {}
        title = meta.get('vod_name') or vid
        pic = meta.get('vod_pic') or ''
        content = ''
        tags = meta.get('tags') or []
        tag_names = []
        for t in tags:
            if isinstance(t, dict) and t.get('tag_name'):
                tag_names.append(str(t['tag_name']))
            elif isinstance(t, str):
                tag_names.append(t)
        if tag_names:
            content = '标签：' + ' / '.join(tag_names)
        if meta.get('publish_date'):
            content = (content + '\n上传：' + str(meta['publish_date'])).strip()
        if not meta:
            try:
                data = self._api({'data': 'redtube.Videos.getVideoById',
                                  'output': 'json', 'video_id': vid})
                v = data.get('video') or {}
                title = self._clean(v.get('title')) or title
                pic = self._abs(v.get('default_thumb') or '')
            except Exception:
                pass
        streams = []
        try:
            streams = self._streams(vid)
        except Exception:
            pass
        if streams:
            lines = '$$$'.join(label for label, _ in streams)
            episodes = '$$$'.join('播放$' + vid for _ in streams)
        else:
            lines = 'MP4'
            episodes = '播放$' + vid
        vod = {
            'vod_id': vid,
            'vod_name': title,
            'vod_pic': pic,
            'type_name': tag_names[0] if tag_names else '',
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
        url = self.host + '/' + vid
        header = {'User-Agent': self._ua, 'Referer': url}
        streams = self._streams(vid)
        if streams:
            flag = str(flag or '')
            chosen = ''
            for label, u in streams:
                if label.lower() == flag.lower():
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
_SNAP_B64 = "eNp9WM1uKzUUfpVRFqw6Qvxt2CVpc1vU0qgprRBCyDPjJL7xjAfb095QVULiHWDDA7BB4qku4i049nhyw3wnLLro9312zvj8+By/TEotnJt8mX33MvH7Vv6gKvpnUkjnJ2dZDzWilgH8+5c///ntj8nrWfYfbSOfQfr+95/f//oXSAu1yb3yDvQztcnuAzFe4aVsUH4f0bFWS1co0YD6OuFgjTbPb02BxiR8rBeN0CCeBhCUtfCysyhOOOgdZ/fUcVa3XaFVCeJlD4/VZVe7rUFfzhM+1svCNHtQX0R0rN1Y07WgfRPRsXYrGy8UiC97eKymY+qsBPVND4/Va+mV24J60cNj9VvRikY63P2rgYD9RamExihcJBysV3qNtl9dLzBihVeNwIDtYThv0WwK+sMjH4jxCvdjpyzthUtWB2a8RjVeWhs/DVZdHXHoM0feKch00zCeOyKZPGwqyaVhgCGirRR1q1A/H4jxispQbsi8lY30lrfvPEqy5ZEEfEWHJS3zu9cDAZlqnjBNbx9AZ2W1laIC7V3Cx/oncpHYoCEPCYfqYgUWuWkAwRNW/KQ0V4tmBwYyGw2/PGdstr4TOicfaeX3jO2Rz+4SD1435FrNO29+xME6Cjwu/ucJBzvJk2slqzyVcMz6h6TIpoNivMfedM0mF02VG42H821gM2KzW10x2Vdxx3/Vw+CvAq/e2ewRI8zUovHMrXE3EEw2Oy7GbhKO52y94XyTcKipVjYlU7N7GL6TKgFnzSzhkHnKOc7ry4TjDSI9c39Iz2RIRyXCM6YMBJyM1LKwXMzPDwxUemlrJgre9DB6t9tsGdcGlOvAQsPHNWBTh7G87hqmH1hEFHq1rZXSmRoP5/7AQL/RWdNK5lsvBmK8wtgNGnQbQKyrfK05XWO0lkyUzRMOZ9ntdmLHhELCISopF9CaZUTRFtdqwcRMwsf6Z1mUogb5Yw9zUVCpcseGwXkgoJPwss3XVCuEQ6NWRGaLRGJu1YJuX3KbcDWTZIHNbnsWIsrsmeY/gGCf0SYPW6FxxGQ3gcFTcPJduJTYdbPE8ms9DUh5SRfAxlg8kMBmBxbuY61zGpr65YpZToKMBNlBwO0wbB+2+uTTzz7/gt1mUGUHFdxWEo84YHBa3Nh2vzp5qicPlJlRyh13U84TDhHVN1xMfV8cGFzD9wELxfcBW7qgudnwMuFwX3auZILopoeZSmAqthQEGPvIttPC5s/Kb/NnqqJYLZe9JHskSfYYJTg3OrfPaUbcsTdjYLPrxEJ2rbHPWC2wz3B1iEx2wl8Fip/xY+5SnGs+dyOD9ciq1kvBzHGrDxRkrfDUjTAlJeFwO1nDdU0XPYwxY6vSMHPr5UCwX8F/AGq3kq9vCWcrVEsBxVenyEBdiXXJNPgrIhakwOCriKLfd7HfbSXj+WkviC3vUjL+L6To/D5usBZuy7X4syiJWyySBKrIlgJMUv73pnjqJCs0Zn5Qxc3uexU3Y3r1JPPS0MTbeHbWDIJsngRY03R4q8idKZXker+ezz7KVkkBsVd1ZZxp6II6ZcbFB81JS2SY2b1QDRUFurKoNjCV5+JY9PG8F+E7SK107ycqYCRkC2oU9c4+iGAnY6q4T2kMW44WJIh7zJMA30Jqxb6E1JxaB1+eWHId3HhiHVV1Jv1vIso8g7r0TXU4RcFc7F+TJn3WQQN1WloXnU7DOE19XK1Oimw2KGAPSu6u9DRtP6nBrK4pzDsSY04sezXN3lEdDfzmoMY6ZKzPaU6mEvg/obkKsuwhyU5Gp/PUnHipNftIdUzCpK4N8y0PEYVaSAflNpTqEt9k74+41+/PQqugKRnCm/jL6+u/51inEQ=="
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
