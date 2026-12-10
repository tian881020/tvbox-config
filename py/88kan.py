# coding=utf-8
# !/usr/bin/python
"""
88影视[优] —— TVBox Python 爬虫（基类 Spider 版本）
源规则：88kan.js
"""
import sys
import re
import json
import time
import urllib.parse
import urllib.request

sys.path.append('..')
from base.spider import Spider

try:
    import requests
except Exception:
    requests = None


class Spider(Spider):

    # ---------------------------------------------------------------- 基础信息
    HOST = 'https://www.88kan.org'
    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36')
    TIMEOUT = 20
    PAGE_SIZE = 36

    SITE_NAME = {
        'qq': '腾讯', 'qiyi': '爱奇艺', 'youku': '优酷', 'mgtv': '芒果',
        'bilibili': '哔哩', 'le': '乐视', 'sohu': '搜狐', 'pptv': 'PPTV',
        '_1905': '1905', 'imgo': '奇艺', 'xigua': '西瓜',
    }

    NAME2ID = {
        '电影': '1', '电影片': '1', 'movie': '1',
        '电视剧': '2', '连续剧': '2', '剧集': '2', 'tv': '2',
        '综艺': '3', 'variety': '3',
        '动漫': '4', '动画': '4', 'anime': '4',
    }

    def getName(self):
        return '88影视[优]'

    def init(self, extend=''):
        self.host = self.HOST
        self.timeout = self.TIMEOUT
        self.headers = {
            'User-Agent': self.UA,
            'X-Requested-With': 'XMLHttpRequest',
        }
        self.session = requests.Session() if requests else None
        if self.session:
            self.session.headers.update(self.headers)
        return

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|ts)([?#]|$)', url or '', re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        try:
            if self.session:
                self.session.close()
        except Exception:
            pass

    # ---------------------------------------------------------------- HTTP 工具
    def _http(self, url, method='GET', body=None, extra_headers=None):
        headers = dict(self.headers)
        if extra_headers:
            headers.update(extra_headers)
        if method == 'POST':
            headers['Content-Type'] = 'application/json'
            headers['X-Player-Request'] = '1'
        if not url.lower().startswith('http'):
            url = self.host + url

        if requests:
            try:
                if method == 'POST':
                    r = requests.post(url, data=json.dumps(body),
                                      headers=headers, timeout=self.timeout)
                else:
                    r = requests.get(url, headers=headers, timeout=self.timeout)
                r.encoding = 'utf-8'
                return r.text or ''
            except Exception:
                return ''
        else:
            try:
                data = None
                if method == 'POST':
                    data = json.dumps(body).encode('utf-8')
                req = urllib.request.Request(url, headers=headers, method=method)
                with urllib.request.urlopen(req, data=data, timeout=self.timeout) as resp:
                    return resp.read().decode('utf-8', 'ignore')
            except Exception:
                return ''

    def _json(self, url, method='GET', body=None, retry=3):
        for _ in range(max(1, retry)):
            raw = self._http(url, method, body)
            raw = (raw or '').lstrip('\ufeff').strip()
            if not raw:
                continue
            try:
                return json.loads(raw)
            except Exception:
                continue
        return None

    # ---------------------------------------------------------------- 小工具
    def _pic(self, u):
        u = str(u or '').strip()
        if not u:
            return ''
        return 'https:' + u if u.startswith('//') else u

    def _abs(self, u):
        return self._pic(u)

    @staticmethod
    def _arr(v):
        if not v:
            return ''
        if isinstance(v, (list, tuple)):
            return '/'.join([str(x) for x in v])
        return str(v)

    @staticmethod
    def _strip(s):
        return re.sub(r'\s+', ' ', re.sub(r'<[^>]*>', '', str(s or ''))).strip()

    def _site(self, s):
        return self.SITE_NAME.get(s) or str(s).upper()

    def _ep_name(self, ep, idx):
        n = ep.get('playlink_name') or ep.get('name') or ''
        if n:
            return re.sub(r'\s+', ' ', str(n)).strip()
        num = ep.get('playlink_num') or (idx + 1)
        num = str(num)
        return '第' + ('0' + num if len(num) < 2 else num) + '集'

    def _site_of(self, u):
        if re.search(r'v\.qq\.com', u, re.I):
            return 'qq'
        if re.search(r'iqiyi\.com', u, re.I):
            return 'qiyi'
        if re.search(r'youku\.com', u, re.I):
            return 'youku'
        if re.search(r'mgtv\.com', u, re.I):
            return 'mgtv'
        if re.search(r'bilibili\.com', u, re.I):
            return 'bilibili'
        if re.search(r'sohu\.com', u, re.I):
            return 'sohu'
        if re.search(r'le\.com', u, re.I):
            return 'le'
        if re.search(r'pptv\.com', u, re.I):
            return 'pptv'
        if re.search(r'1905\.com', u, re.I):
            return '1905'
        if re.search(r'ixigua\.com', u, re.I):
            return 'xigua'
        return ''

    def _norm_cate(self, v):
        v = str(v if v is not None else '').strip()
        if not v:
            return ''
        m = re.search(r'catId=(\d+)', v, re.I)
        if m:
            return m.group(1)
        m = re.search(r'/category/([a-zA-Z]+)', v)
        if m and m.group(1).lower() in self.NAME2ID:
            return self.NAME2ID[m.group(1).lower()]
        if v in self.NAME2ID:
            return self.NAME2ID[v]
        if v.lower() in self.NAME2ID:
            return self.NAME2ID[v.lower()]
        if re.match(r'^\d+$', v):
            n = int(v)
            if 1 <= n <= 4:
                return str(n)
            return '1' if n == 0 else ''
        m = re.search(r'(\d+)(?:\.html)?/?$', v)
        if m:
            k = int(m.group(1))
            if 1 <= k <= 4:
                return str(k)
        return ''

    # ---------------------------------------------------------------- 首页
    def homeContent(self, filter):
        result = {
            'class': [
                {'type_id': '1', 'type_name': '电影'},
                {'type_id': '2', 'type_name': '电视剧'},
                {'type_id': '3', 'type_name': '综艺'},
                {'type_id': '4', 'type_name': '动漫'},
            ],
            'filters': {},
        }
        return result

    def homeVideoContent(self):
        try:
            return self.categoryContent('1', '1', False, {})
        except Exception:
            return {'list': []}

    # ---------------------------------------------------------------- 一级分类
    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1

        size = self.PAGE_SIZE
        cat = self._norm_cate(tid)
        cands = [cat] if cat else ['1']

        data = None
        used = ''
        for c in cands:
            jc = self._json('/api/filter?page=%d&size=%d&catId=%s' % (page, size, c))
            if self._usable(jc):
                used, data = c, jc
                break

        if data is None:
            for n in ('1', '2', '3', '4'):
                jn = self._json('/api/filter?page=%d&size=%d&catId=%s' % (page, size, n))
                if self._usable(jn):
                    used, data = n, jn
                    break

        if not used:
            used = cands[0]

        items = (data or {}).get('movies') or []
        videos = []
        seen = set()
        for it in items:
            if not isinstance(it, dict) or not it.get('id'):
                continue
            vid = '/detail/%s/%s' % (used, it.get('id'))
            if vid in seen:
                continue
            seen.add(vid)
            total = str(it.get('total') or '')
            videos.append({
                'vod_id': vid,
                'vod_name': it.get('title') or '',
                'vod_pic': self._pic(it.get('cover') or it.get('cdncover')),
                'vod_remarks': ('全' + total + '集') if total else str(it.get('pubdate') or ''),
                'vod_content': it.get('description') or '',
                'vod_year': str(it.get('pubdate') or '')[:4],
            })

        total = 0
        try:
            total = int((data or {}).get('total') or 0)
        except Exception:
            total = 0
        pagecount = (total + size - 1) // size if total > 0 else page
        if pagecount < 1:
            pagecount = 1

        if not videos:
            videos.append({
                'vod_id': '/detail/%s/0' % used,
                'vod_name': '接口暂无数据，请返回重试',
                'vod_pic': '',
                'vod_remarks': '88影视',
                'vod_content': '',
            })
            pagecount = page

        return {
            'list': videos,
            'page': page,
            'pagecount': pagecount,
            'limit': size,
            'total': total if total > 0 else len(videos),
        }

    @staticmethod
    def _usable(j):
        if not j:
            return False
        movies = j.get('movies') or []
        try:
            total = int(j.get('total') or 0)
        except Exception:
            total = 0
        return bool(movies) or total > 0

    # ---------------------------------------------------------------- 二级详情
    def detailContent(self, ids):
        full = ''
        if isinstance(ids, (list, tuple)) and ids:
            full = str(ids[0] or '')
        else:
            full = str(ids or '')
        full = re.sub(r'^https?://[^/]+', '', full).strip()

        # ---- 外站（bf 源）回查 ----
        if re.match(r'^/?bf[/@]', full):
            return self._bf_detail(full)

        m = re.search(r'/detail/(\d+)/([^/?#]+)', full)
        cat = m.group(1) if m else '1'
        en_id = m.group(2) if m else re.sub(r'^/+', '', full)

        jd = self._json('/api/detail?cat=%s&id=%s' % (cat, urllib.parse.quote(en_id)))
        dd = (jd or {}).get('data') if isinstance(jd, dict) else None
        if not dd:
            return {'list': [{
                'vod_id': full,
                'vod_name': en_id,
                'vod_play_from': '提示',
                'vod_play_url': '详情获取失败（接口偶发跳转挑战），请重试$%s/detail/%s/%s'
                                % (self.host, cat, en_id),
            }]}

        sites = dd.get('playlink_sites') or []
        if not sites:
            pld = dd.get('playlinksdetail') or dd.get('playlinks') or {}
            sites = list(pld.keys())

        upinfo = dd.get('allupinfo') or {}
        allepi = dd.get('allepidetail') or {}

        froms, urls, used = [], [], {}

        for site in sites:
            eps = allepi.get(site) or []
            try:
                need = int(upinfo.get(site) or dd.get('total') or 0)
            except Exception:
                need = 0

            if need > 0 and len(eps) < need:
                j2 = self._json('/api/detail?cat=%s&id=%s&site=%s&start=1&end=%d'
                                % (cat, urllib.parse.quote(en_id),
                                   urllib.parse.quote(str(site)), need))
                d2 = (j2 or {}).get('data') or {}
                e2 = ((d2.get('allepidetail') or {}).get(site)) or []
                if e2:
                    eps = e2

            lst = []
            for i, ep in enumerate(eps):
                if not isinstance(ep, dict):
                    continue
                pu = self._abs(ep.get('url') or ep.get('playlink_url') or '')
                if not pu:
                    continue
                lst.append(self._ep_name(ep, i) + '$' + pu)

            if not lst:
                one = ''
                if dd.get('playlinks'):
                    one = dd['playlinks'].get(site) or ''
                if not one:
                    pld2 = dd.get('playlinksdetail') or {}
                    if pld2.get(site):
                        one = pld2[site].get('default_url') or ''
                one = self._abs(one)
                if one:
                    lst.append('正片$' + one)

            if not lst:
                continue

            name = self._site(site)
            if name in used:
                used[name] += 1
                name = name + str(used[name])
            else:
                used[name] = 1

            froms.append(name)
            urls.append('#'.join(lst))

        if not froms:
            return {'list': [{
                'vod_id': full,
                'vod_name': dd.get('title') or en_id,
                'vod_pic': self._pic(dd.get('cdncover')),
                'vod_play_from': '提示',
                'vod_play_url': '该片暂无可用线路（可能已下架），请返回重试$%s/detail/%s/%s'
                                % (self.host, cat, en_id),
            }]}

        vod = {
            'vod_id': full,
            'vod_name': dd.get('title') or '',
            'vod_pic': self._pic(dd.get('cdncover')),
            'vod_year': str(dd.get('pubdate') or '')[:4],
            'vod_area': self._arr(dd.get('area')),
            'vod_actor': self._arr(dd.get('actor')),
            'vod_director': self._arr(dd.get('director')),
            'vod_remarks': ('全' + str(dd.get('total')) + '集') if dd.get('total') else '',
            'vod_content': dd.get('description') or '',
            'vod_play_from': '$$$'.join(froms),
            'vod_play_url': '$$$'.join(urls),
        }
        return {'list': [vod]}

    def _bf_detail(self, full):
        parts = full.split('@@')
        bf_name = (parts[1] if len(parts) > 1 else '').strip()
        m = re.search(r'(\d+)', parts[0] or '')
        bf_id = m.group(1) if m else ''

        found = None
        for p in range(1, 4):
            if found:
                break
            jj = self._json('/api/search?q=%s&source=bf&page=%d'
                            % (urllib.parse.quote(bf_name), p))
            rr = (jj or {}).get('results') or []
            for r in rr:
                if not isinstance(r, dict):
                    continue
                if bf_id and str(r.get('vod_id')) == bf_id:
                    found = r
                    break
                if (bf_name and
                        re.sub(r'\s+', '', str(r.get('vod_name') or '')) ==
                        re.sub(r'\s+', '', bf_name)):
                    found = r

        if found and found.get('vod_play_url'):
            vod = {
                'vod_id': full,
                'vod_name': found.get('vod_name') or bf_name,
                'vod_pic': self._pic(found.get('vod_pic')),
                'vod_year': found.get('vod_year') or '',
                'vod_area': found.get('vod_area') or '',
                'vod_remarks': found.get('vod_remarks') or '',
                'vod_content': found.get('type_name') or '',
                'vod_play_from': found.get('vod_play_from') or 'bfzym3u8',
                'vod_play_url': found.get('vod_play_url'),
            }
        else:
            vod = {
                'vod_id': full,
                'vod_name': bf_name,
                'vod_play_from': '提示',
                'vod_play_url': '外站线路回查失败，请返回重试$%s/search?q=%s'
                                % (self.host, urllib.parse.quote(bf_name)),
            }
        return {'list': [vod]}

    # ---------------------------------------------------------------- 搜索
    def searchContent(self, key, quick, pg='1'):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1

        q = str(key or '').strip()
        if not q:
            return {'list': [], 'page': page, 'pagecount': 1,
                    'limit': 20, 'total': 0}

        url = '/api/search?q=%s&page=%d' % (urllib.parse.quote(q), page)
        if page > 1:
            url += '&source=bf'
        j = self._json(url)

        if page == 1 and not ((j or {}).get('results')):
            jbf = self._json('/api/search?q=%s&page=1&source=bf'
                             % urllib.parse.quote(q))
            if jbf and jbf.get('results'):
                j = jbf

        videos = []
        seen = set()
        for it in ((j or {}).get('results') or []):
            if not isinstance(it, dict):
                continue
            if it.get('en_id') and it.get('cat_id'):
                ci = (it.get('coverInfo') or {}).get('txt') or ''
                v1 = '/detail/%s/%s' % (it.get('cat_id'), it.get('en_id'))
                if v1 in seen:
                    continue
                seen.add(v1)
                videos.append({
                    'vod_id': v1,
                    'vod_name': self._strip(it.get('titleTxt') or it.get('title')),
                    'vod_pic': self._pic(it.get('cover')),
                    'vod_remarks': ci or str(it.get('year') or ''),
                    'vod_content': it.get('description') or '',
                    'vod_year': str(it.get('year') or '')[:4],
                })
            elif it.get('vod_play_url'):
                name = self._strip(it.get('vod_name'))
                v2 = 'bf/%s@@%s' % (it.get('vod_id'), name)
                if v2 in seen:
                    continue
                seen.add(v2)
                videos.append({
                    'vod_id': v2,
                    'vod_name': name,
                    'vod_pic': self._pic(it.get('vod_pic')),
                    'vod_remarks': it.get('vod_remarks') or it.get('vod_year') or '',
                    'vod_content': it.get('type_name') or '',
                    'vod_year': str(it.get('vod_year') or '')[:4],
                })

        return {
            'list': videos,
            'page': page,
            'pagecount': page if videos else page,
            'limit': 20,
            'total': len(videos),
        }

    # ---------------------------------------------------------------- 播放
    def playerContent(self, flag, id, vipFlags):
        url = str(id or '').strip()

        # 直链 / 磁力 / push
        if (re.match(r'^https?://[^\s"\']+\.(m3u8|mp4|flv|ts)([?#][^\s"\']*)?$', url, re.I)
                or re.match(r'^magnet:', url, re.I)
                or url.lower().startswith('push://')):
            return {'parse': 0, 'url': url, 'jx': 0,
                    'header': {'User-Agent': self.UA}}

        out = {'parse': 1, 'url': url, 'jx': 1,
               'header': {'User-Agent': self.UA}}

        j = self._json('/api/player/resolve', 'POST', {
            'playUrl': url,
            'statSource': self._site_of(url),
        })
        if not (j and j.get('success')):
            return out

        direct = j.get('url') or ''
        if direct and j.get('encrypted'):
            k = self._json('/api/player/decrypt', 'POST', {
                'encrypted': j.get('encrypted'),
                'nonce': j.get('nonce') or '',
            })
            if k and k.get('url'):
                direct = k['url']

        is_media = bool(direct) and re.match(r'^https?://', direct, re.I) \
            and re.search(r'\.(m3u8|mp4|flv|ts)([?#]|$)', direct, re.I)

        if is_media and j.get('useProxy'):
            direct = self.host + '/api/player/proxy?url=' + urllib.parse.quote(direct, safe='')

        if is_media:
            out = {'parse': 0, 'url': direct, 'jx': 0,
                   'header': {'User-Agent': self.UA}}

        return out