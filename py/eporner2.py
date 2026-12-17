# -*- coding: utf-8 -*-
# Eporner (https://www.eporner.com) TVBox Python 源（升级版）
#
# 数据：官方 Webmasters V2 API（公开、免 key，2026-12-17 实测）
#   列表 /api/v2/video/search/?query=&per_page=36&page=&thumbsize=big
#        &order=<latest|longest|shortest|top-rated|most-popular|
#                top-weekly|top-monthly>&format=json
#        返回 count/start/per_page/page/total_count/total_pages/videos[]
#   详情 /api/v2/video/id/?id=&thumbsize=big&format=json
# 播放：GET /embed/<id>/ 取 EP.video.player.hash（32 位 hex），8 位一段
#   转 base36 拼接，GET /xhr/video/<id>?hash=&domain=&supportedFormats=
#   hls,dash,mp4，返回 sources.mp4{清晰度:src} + sources.hls{auto:m3u8}。
#   parse:0 前 _probe_media Range 探活（mp4 验 ftyp、m3u8 验 #EXTM3U，
#   含 gzip 解压），验不过换下一候选，全不过降 parse:1 嗅探详情页。
# 升级版骨架：移动 UA、单请求 5 秒/接口总时限 12 秒（重试与镜像轮试
#   均受 deadline 约束）、gzip、homeContent 快照带 list（16 条，联网
#   抓真实 API 生成，封面非空）+联网刷新、失败条目不空白、失败/空
#   结果不缓存、_meta/_src_cache 上限、extend host/hosts 注入镜像+
#   失败冷却 600 秒、filters 排序/分类筛选组、真实分页
#   （limit=per_page=36，total/pagecount 用 API total_count/total_pages）、
#   敏感标题/关键词过滤、localProxy 四项 404、manualVideoCheck=False、
#   detail 串行三请求受 deadline 约束（相关推荐剩余时间不足可省）。
# extend：{"host": "..."} / {"hosts": ["...", "..."]} / URL 字符串 /
#   逗号分隔多域名，注入域名排候选最前。只 GET 公开页，不下载落盘。
import sys
import re
import json
import time
import gzip
import base64
import zlib
import html as _html
import urllib.request
import urllib.error
import urllib.parse

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        try:
            from spider import Spider as _BaseSpider
        except Exception:
            _BaseSpider = object

UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
DEFAULT_HOSTS = ['https://www.eporner.com', 'https://eporner.com']
PER_PAGE = 36
REQ_TIMEOUT = 5
TOTAL_TIMEOUT = 12
COOLDOWN = 600
META_CAP = 300
SRC_CAP = 50
SRC_TTL = 600
HOME_TTL = 300

# (type_id, 显示名)；order: API 排序，search: API 关键词
CATEGORIES = [
    ('order:top-weekly', '本周热门'),
    ('order:most-popular', '最受欢迎'),
    ('order:latest', '最新'),
    ('order:top-rated', '高评分'),
    ('order:top-monthly', '本月热门'),
    ('order:longest', '最长'),
    ('order:shortest', '最短'),
    ('search:asian', '亚洲'),
    ('search:japanese', '日本'),
    ('search:korean', '韩国'),
    ('search:chinese', '中国'),
    ('search:amateur', '素人'),
    ('search:massage', '按摩'),
    ('search:mature', '熟女'),
    ('search:cosplay', 'Cosplay'),
    ('search:anime', '动漫'),
]
SORTS = [('top-weekly', '本周热门'), ('most-popular', '最受欢迎'),
         ('latest', '最新'), ('top-rated', '高评分'),
         ('top-monthly', '本月热门'), ('longest', '最长'),
         ('shortest', '最短')]
CATS = [('all', '全部'), ('asian', '亚洲'), ('japanese', '日本'),
        ('korean', '韩国'), ('chinese', '中国'), ('amateur', '素人'),
        ('massage', '按摩'), ('mature', '熟女'), ('cosplay', 'Cosplay'),
        ('anime', '动漫')]
BAD = re.compile(
    r'\b(child|children|underage|preteen|loli|lolita|schoolgirl|teen|'
    r'incest|rape|forced|bestiality|animal|scat|voyeur|hidden\s*cam|'
    r'leaked|sleeping|drunk)\b|萝莉|幼女|未成年|偷拍|流出|乱伦|强奸',
    re.I)
# 首页快照：2026-12-17 联网抓 API top-weekly 真实列表（16 条，封面非空）
_SNAP_B64 = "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"


class Spider(_BaseSpider):
    def __init__(self):
        self.hosts = list(DEFAULT_HOSTS)
        self.host = self.hosts[0]
        self.siteUrl = self.host
        self._ua = UA
        self._meta = {}        # id -> 列表元数据，供详情兜底（上限 META_CAP）
        self._src_cache = {}   # id -> (ts, {线路: 直链})（上限 SRC_CAP）
        self._bad_until = {}   # host -> 冷却截止时间戳
        self._home_cache = None  # (ts, list)，只缓存非空成功结果

    # ------------------------------------------------------------ 契约
    def getDependence(self):
        return []

    def getName(self):
        return 'Eporner'

    def action(self, action=''):
        return {}

    def destroy(self):
        self._meta.clear()
        self._src_cache.clear()
        self._home_cache = None
        return None

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url=''):
        u = str(url or '').lower().split('?')[0]
        return u.endswith(('.mp4', '.m3u8', '.mov', '.mkv', '.webm'))

    def localProxy(self, param=None):
        # 本源无代理需求：四项 404，不假成功
        return [404, 'text/plain; charset=utf-8', b'not found',
                {'Content-Type': 'text/plain; charset=utf-8'}]

    # ------------------------------------------------------------ init
    @staticmethod
    def _norm_host(h):
        h = str(h or '').strip().rstrip('/')
        if not h:
            return ''
        if not h.startswith('http'):
            h = 'https://' + h
        p = urllib.parse.urlparse(h)
        if not p.netloc:
            return ''
        return '%s://%s' % (p.scheme or 'https', p.netloc)

    def init(self, extend=''):
        hosts = []
        try:
            cfg = extend
            if isinstance(cfg, str) and cfg.strip():
                s = cfg.strip()
                if s.startswith(('{', '[')):
                    cfg = json.loads(s)
                else:
                    hosts = [x for x in re.split(r'[,\s]+', s) if x]
                    cfg = None
            if isinstance(cfg, dict):
                if cfg.get('host'):
                    hosts.append(cfg['host'])
                if isinstance(cfg.get('hosts'), (list, tuple)):
                    hosts.extend(cfg['hosts'])
                elif cfg.get('hosts'):
                    hosts.append(cfg['hosts'])
            elif isinstance(cfg, (list, tuple)):
                hosts.extend(cfg)
        except Exception:
            hosts = []
        merged = []
        for h in list(hosts) + DEFAULT_HOSTS:
            nh = self._norm_host(h)
            if nh and nh not in merged:
                merged.append(nh)
        self.hosts = merged or list(DEFAULT_HOSTS)
        self.host = self.hosts[0]
        self.siteUrl = self.host
        self._bad_until = {}
        return None

    # ------------------------------------------------------------ 请求
    @staticmethod
    def _deadline():
        return time.time() + TOTAL_TIMEOUT

    def _ordered_hosts(self):
        now = time.time()
        ok = [h for h in self.hosts if self._bad_until.get(h, 0) <= now]
        cooling = [h for h in self.hosts if self._bad_until.get(h, 0) > now]
        # 当前成功 host 优先，其余按候选序，冷却中的排最后
        if self.host in ok:
            ok.remove(self.host)
            ok.insert(0, self.host)
        return ok + cooling

    def _get(self, path, deadline=None, referer_path='/'):
        """GET 站内 path，镜像依次轮试；单请求 5 秒、总受 deadline 约束。
        失败 host 冷却 600 秒。全部失败抛最后一个异常。"""
        if deadline is None:
            deadline = self._deadline()
        last = None
        for host in self._ordered_hosts():
            remain = deadline - time.time()
            if remain <= 0.3:
                break
            try:
                req = urllib.request.Request(host + path, headers={
                    'User-Agent': self._ua,
                    'Accept': 'application/json,text/html,*/*',
                    'Accept-Language': 'en-US,en;q=0.8,zh-CN;q=0.6',
                    'Accept-Encoding': 'gzip',
                    'Referer': host + referer_path,
                })
                with urllib.request.urlopen(
                        req, timeout=min(REQ_TIMEOUT, remain)) as r:
                    data = r.read(4 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    charset = r.headers.get_content_charset() or 'utf-8'
                if enc == 'gzip' or data[:2] == b'\x1f\x8b':
                    data = gzip.decompress(data)
                text = data.decode(charset, 'ignore')
                if 'Just a moment' in text[:2000] or 'cf_chl' in text[:2000]:
                    raise RuntimeError('Cloudflare 挑战页')
                self.host = host
                self.siteUrl = host
                self._bad_until.pop(host, None)
                return text
            except Exception as e:
                last = e
                self._bad_until[host] = time.time() + COOLDOWN
        raise last or TimeoutError('请求超时（总时限 %s 秒）' % TOTAL_TIMEOUT)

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
    def _vid_of(raw):
        s = str(raw or '').strip()
        m = re.search(r'(?:video-|embed/)([A-Za-z0-9]+)', s)
        if m:
            return m.group(1)
        return s.strip('/').split('/')[-1].split('?')[0]

    @staticmethod
    def _fail_item(msg):
        return {'vod_id': '__fail__', 'vod_name': '加载失败: %s' % msg,
                'vod_pic': '', 'vod_remarks': '请稍后重试'}

    @staticmethod
    def _err(e):
        s = str(e) or e.__class__.__name__
        return s[:80]

    # ------------------------------------------------------------ 缓存
    def _meta_put(self, vid, meta):
        if vid in self._meta:
            del self._meta[vid]
        self._meta[vid] = meta
        while len(self._meta) > META_CAP:
            self._meta.pop(next(iter(self._meta)))

    def _src_put(self, vid, sources):
        if not sources:  # 空结果不缓存
            return
        if vid in self._src_cache:
            del self._src_cache[vid]
        self._src_cache[vid] = (time.time(), sources)
        while len(self._src_cache) > SRC_CAP:
            self._src_cache.pop(next(iter(self._src_cache)))

    # ------------------------------------------------------------ API 列表
    def _api_search(self, query, order, pg, deadline):
        params = {'query': query or 'all', 'per_page': PER_PAGE,
                  'page': max(1, int(pg or 1)), 'thumbsize': 'big',
                  'order': order or 'top-weekly', 'format': 'json'}
        path = '/api/v2/video/search/?' + urllib.parse.urlencode(params)
        data = json.loads(self._get(path, deadline))
        if not isinstance(data, dict) or not isinstance(
                data.get('videos'), list):
            raise RuntimeError('API 返回异常')
        return data

    def _to_items(self, videos):
        items, seen = [], set()
        for v in videos:
            if not isinstance(v, dict):
                continue
            vid = str(v.get('id') or '')
            if not vid or vid in seen:
                continue
            if BAD.search('%s %s' % (v.get('title') or '',
                                     v.get('keywords') or '')):
                continue
            seen.add(vid)
            thumb = v.get('default_thumb') or {}
            pic = self._abs(thumb.get('src') or '') \
                if isinstance(thumb, dict) else ''
            remarks = ' · '.join(x for x in [
                str(v.get('length_min') or ''),
                ('%s views' % v['views']) if v.get('views') else '',
                ('★%s' % v['rate']) if v.get('rate') else '',
            ] if x)[:40]
            item = {'vod_id': vid,
                    'vod_name': self._clean(v.get('title')) or vid,
                    'vod_pic': pic, 'vod_remarks': remarks}
            items.append(item)
            self._meta_put(vid, dict(
                item, keywords=str(v.get('keywords') or ''),
                url=str(v.get('url') or '')))
        return items

    def _list_result(self, query, order, pg, deadline):
        pg = max(1, int(pg or 1))
        data = self._api_search(query, order, pg, deadline)
        items = self._to_items(data['videos'])
        total = int(data.get('total_count') or len(items))
        pagecount = int(data.get('total_pages') or
                        max(1, (total + PER_PAGE - 1) // PER_PAGE))
        return {'list': items, 'page': pg, 'pagecount': pagecount,
                'limit': int(data.get('per_page') or PER_PAGE),
                'total': total}

    def _fail_result(self, pg, e):
        pg = max(1, int(pg or 1))
        return {'list': [self._fail_item(self._err(e))], 'page': pg,
                'pagecount': pg, 'limit': PER_PAGE, 'total': 0}

    # ------------------------------------------------------------ 首页/分类
    def _snapshot(self):
        try:
            items = json.loads(zlib.decompress(
                base64.b64decode(_SNAP_B64)).decode('utf-8'))
            out = []
            for it in items:
                if it.get('vod_id') and it.get('vod_pic') and not BAD.search(
                        '%s %s' % (it.get('vod_name') or '',
                                   it.get('keywords') or '')):
                    out.append({k: it.get(k, '') for k in
                                ('vod_id', 'vod_name', 'vod_pic',
                                 'vod_remarks')})
                    self._meta_put(it['vod_id'], dict(it))
            return out
        except Exception:
            return []

    def _filters(self):
        groups = [
            {'key': 'sort', 'name': '排序',
             'value': [{'n': n, 'v': v} for v, n in SORTS]},
            {'key': 'cat', 'name': '分类',
             'value': [{'n': n, 'v': v} for v, n in CATS]},
        ]
        return {tid: groups for tid, _ in CATEGORIES}

    def homeContent(self, filter=None):
        classes = [{'type_id': tid, 'type_name': name}
                   for tid, name in CATEGORIES]
        lst = []
        now = time.time()
        if self._home_cache and now - self._home_cache[0] < HOME_TTL:
            lst = list(self._home_cache[1])
        else:
            try:
                lst = self._list_result(
                    'all', 'top-weekly', 1, self._deadline())['list'][:18]
            except Exception:
                lst = []
            if lst:
                self._home_cache = (now, list(lst))
            else:  # 联网失败/空结果不缓存，退快照不空白
                self._home_cache = None
                lst = self._snapshot()
        return {'class': classes, 'filters': self._filters(), 'list': lst}

    def homeVideoContent(self):
        now = time.time()
        if self._home_cache and now - self._home_cache[0] < HOME_TTL \
                and self._home_cache[1]:
            return {'list': list(self._home_cache[1])}
        try:
            lst = self._list_result(
                'all', 'top-weekly', 1, self._deadline())['list'][:18]
        except Exception:
            lst = []
        if lst:
            self._home_cache = (now, list(lst))
            return {'list': lst}
        self._home_cache = None
        return {'list': self._snapshot()}

    @staticmethod
    def _parse_extend(extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip().startswith('{'):
            try:
                d = json.loads(extend)
                return d if isinstance(d, dict) else {}
            except Exception:
                return {}
        return {}

    def categoryContent(self, tid='', pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        tid = str(tid or '')
        if tid.startswith('order:'):
            query, order = 'all', tid[6:] or 'top-weekly'
        elif tid.startswith('search:'):
            query, order = tid[7:] or 'all', 'top-weekly'
        else:
            query, order = 'all', 'top-weekly'
        ext = self._parse_extend(extend)
        if ext.get('sort') in dict(SORTS):
            order = ext['sort']
        if ext.get('cat') in dict(CATS):
            query = ext['cat']
        if BAD.search(query):
            return {'list': [], 'page': pg, 'pagecount': pg,
                    'limit': PER_PAGE, 'total': 0}
        try:
            return self._list_result(query, order, pg, self._deadline())
        except Exception as e:
            return self._fail_result(pg, e)

    def searchContent(self, key='', quick=False, pg='1'):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        key = str(key or '').strip()
        if not key or BAD.search(key):
            return {'list': [], 'page': pg, 'pagecount': pg,
                    'limit': PER_PAGE, 'total': 0}
        try:
            return self._list_result(key, 'latest', pg, self._deadline())
        except Exception as e:
            return self._fail_result(pg, e)

    # ------------------------------------------------------------ 直链
    @staticmethod
    def _b36(n):
        digits = '0123456789abcdefghijklmnopqrstuvwxyz'
        s = ''
        while n:
            n, r = divmod(n, 36)
            s = digits[r] + s
        return s or '0'

    def _sources(self, vid, deadline):
        """{线路名: 直链} 清晰度高→低、HLS 最后；成功才缓存 600 秒。"""
        hit = self._src_cache.get(vid)
        if hit and time.time() - hit[0] < SRC_TTL and hit[1]:
            return dict(hit[1])
        result = {}
        page = self._get('/embed/%s/' % vid, deadline)
        m = re.search(r"player\.hash\s*=\s*'([0-9a-fA-F]{32})'", page)
        if not m:
            return {}
        h = m.group(1)
        conv = ''.join(self._b36(int(h[i:i + 8], 16))
                       for i in range(0, 32, 8))
        params = {'hash': conv,
                  'domain': urllib.parse.urlparse(self.host).hostname
                  or 'www.eporner.com',
                  'pixelRatio': 1, 'playerWidth': 1280, 'playerHeight': 720,
                  'fallback': 'false', 'embed': 'true',
                  'supportedFormats': 'hls,dash,mp4'}
        path = '/xhr/video/%s?%s' % (vid, urllib.parse.urlencode(params))
        data = json.loads(self._get(path, deadline,
                                    referer_path='/embed/%s/' % vid))
        sources = data.get('sources') or {}

        def height(label):
            mm = re.search(r'(\d+)', str(label))
            return int(mm.group(1)) if mm else 0

        mp4 = sources.get('mp4') or {}
        if isinstance(mp4, dict):
            for label in sorted(mp4, key=height, reverse=True):
                src = mp4[label]
                if isinstance(src, dict):
                    src = src.get('src') or src.get('url') or ''
                if src and not re.search(r'ad|preview|trailer',
                                         str(src), re.I):
                    result[self._clean(label)] = self._abs(src)
        hls = sources.get('hls') or {}
        if isinstance(hls, dict):
            for src in hls.values():
                if isinstance(src, dict):
                    src = src.get('src') or src.get('url') or ''
                if src:
                    result['HLS'] = self._abs(src)
                    break
        self._src_put(vid, result)
        return result

    def _probe_media(self, url, referer, deadline):
        """真直链门禁：Range 探活，m3u8 验 #EXTM3U、mp4 验 ftyp。"""
        remain = deadline - time.time()
        if remain <= 0.3 or not url:
            return False
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': self._ua, 'Referer': referer,
                'Accept-Encoding': 'gzip', 'Range': 'bytes=0-2047'})
            with urllib.request.urlopen(
                    req, timeout=min(REQ_TIMEOUT, remain)) as r:
                if r.status not in (200, 206):
                    return False
                ctype = (r.headers.get('Content-Type') or '').lower()
                data = r.read(8192)
                enc = (r.headers.get('Content-Encoding') or '').lower()
            if enc == 'gzip' or data[:2] == b'\x1f\x8b':
                try:
                    data = gzip.decompress(data)
                except Exception:
                    pass
            if '.m3u8' in url.lower().split('?')[0] or \
                    'mpegurl' in ctype:
                return b'#EXTM3U' in data[:512]
            if data[4:8] == b'ftyp':
                return True
            return ctype.startswith('video/') and \
                b'<html' not in data[:512].lower()
        except Exception:
            return False

    # ------------------------------------------------------------ 详情
    @staticmethod
    def _ep_name(name):
        return re.sub(r'[$#]', ' ', str(name or '')).strip()[:30] or '正片'

    def detailContent(self, ids=None):
        deadline = self._deadline()
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        vid = self._vid_of(raw)
        if not vid or vid == '__fail__':
            vod = dict(self._fail_item('无效 id'), vod_content='',
                       type_name='', vod_year='', vod_area='',
                       vod_actor='', vod_director='',
                       vod_play_from='播放', vod_play_url='播放$__fail__')
            return {'list': [vod]}
        meta = self._meta.get(vid) or {}
        vod = {'vod_id': vid, 'vod_name': meta.get('vod_name', ''),
               'vod_pic': meta.get('vod_pic', ''),
               'vod_remarks': meta.get('vod_remarks', ''),
               'vod_content': '', 'type_name': '', 'vod_year': '',
               'vod_area': '', 'vod_actor': '', 'vod_director': '',
               'vod_play_from': '播放', 'vod_play_url': '播放$%s' % vid}
        keywords = meta.get('keywords', '')
        api_ok = False
        # 串行请求 1/3：API 详情（受 deadline 约束）
        try:
            path = '/api/v2/video/id/?' + urllib.parse.urlencode(
                {'id': vid, 'thumbsize': 'big', 'format': 'json'})
            v = json.loads(self._get(path, deadline))
            if isinstance(v, dict) and v.get('id'):
                api_ok = True
                vod['vod_name'] = self._clean(v.get('title')) \
                    or vod['vod_name']
                thumb = v.get('default_thumb') or {}
                if isinstance(thumb, dict) and thumb.get('src'):
                    vod['vod_pic'] = self._abs(thumb['src'])
                keywords = str(v.get('keywords') or keywords)
                vod['vod_remarks'] = ' · '.join(x for x in [
                    str(v.get('length_min') or ''),
                    ('%s views' % v['views']) if v.get('views') else '',
                    ('★%s' % v['rate']) if v.get('rate') else '',
                ] if x)[:40] or vod['vod_remarks']
                if v.get('added'):
                    vod['vod_year'] = str(v['added'])[:4]
        except Exception:
            pass
        tags = [t.strip() for t in keywords.split(',')
                if t.strip() and not BAD.search(t)]
        if tags:
            vod['vod_content'] = '标签：' + ' / '.join(tags[:12])
            vod['type_name'] = tags[0]
        if not vod['vod_name']:
            vod['vod_name'] = vid if api_ok else '加载失败: 详情获取失败'
        # 串行请求 2/3：直链线路（embed + xhr，同一 deadline）
        lines, urls = [], []
        try:
            for label in self._sources(vid, deadline):
                lines.append(label)
                urls.append('播放$%s' % vid)
        except Exception:
            pass
        if not lines:
            lines, urls = ['播放'], ['播放$%s' % vid]
        # 串行请求 3/3：相关推荐，剩余时间不足直接省
        try:
            if tags and deadline - time.time() > 3:
                data = self._api_search(' '.join(tags[:2]),
                                        'top-weekly', 1, deadline)
                rel = [it for it in self._to_items(data['videos'])
                       if it['vod_id'] != vid][:12]
                if rel:
                    lines.append('相关推荐')
                    urls.append('#'.join(
                        '%s$%s' % (self._ep_name(it['vod_name']),
                                   it['vod_id']) for it in rel))
        except Exception:
            pass
        vod['vod_play_from'] = '$$$'.join(lines)
        vod['vod_play_url'] = '$$$'.join(urls)
        return {'list': [vod]}

    # ------------------------------------------------------------ 播放
    def playerContent(self, flag='', id='', vipFlags=None):
        deadline = self._deadline()
        vid = self._vid_of(id)
        page_url = '%s/video-%s/' % (self.host, vid)
        header = {'User-Agent': self._ua, 'Referer': page_url}
        fallback = {'parse': 1, 'jx': 0, 'playUrl': '', 'url': page_url,
                    'header': header, 'format': 'text/html'}
        if not vid or vid == '__fail__':
            return fallback
        try:
            sources = self._sources(vid, deadline)
        except Exception:
            sources = {}
        if not sources:
            return fallback
        flag = str(flag or '').strip()
        ordered = []
        if flag in sources:
            ordered.append((flag, sources[flag]))
        else:  # 720p 对 720p HD 等归一匹配
            norm = re.sub(r'\s*HD$', '', flag, flags=re.I).lower()
            for label, src in sources.items():
                if re.sub(r'\s*HD$', '', label, flags=re.I).lower() == norm \
                        and norm:
                    ordered.append((label, src))
                    break
        for label, src in sources.items():
            if (label, src) not in ordered:
                ordered.append((label, src))
        # 探活门禁：最多试 3 个候选，验过才 parse:0
        for label, src in ordered[:3]:
            if self._probe_media(src, page_url, deadline):
                fmt = 'application/x-mpegURL' if (
                    label == 'HLS' or '.m3u8' in src.lower().split('?')[0]
                ) else 'video/mp4'
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': src,
                        'header': header, 'format': fmt}
        return fallback
