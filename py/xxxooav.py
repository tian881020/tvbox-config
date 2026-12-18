import zlib
# -*- coding: utf-8 -*-
# XXXOOAV（2026-12-18 本地修复版：新增敏感栏目/标题过滤，未上传）
# XXXOOAV (入口 https://hexi-bqal-xleq.xxxooav-108.com/xxoo) TVBox Python 源（通用壳）
# 2026-12-15 按新学技能包升级：卡片备注带品牌角标 TG-灵风，播放加真直链门禁
# （parse:0 前实测 m3u8 的 #EXTM3U / mp4 媒体头，验不过降级 parse:1 嗅探）。
#
# 站点结构（2026-12-15 实测）：
#   入口 /xxoo 为首页；栏目 = 首页专题区 14 个 + 导航分类 /t/<id>/ 共 60+ 个，
#         每次从首页动态取并集，站方增删栏目自动跟随；取不到时用内置兜底表。
#   分类：/t/<id>/ 每页 50 条，翻页 /t/<id>-<页>/；个别栏目走
#         /show/<id>/（翻页 /show/<id>/page/<页>/），本源自动兜底切换。
#   列表：section.item-box 内有 /voddetail/<id>/、标题、封面、时长。
#   详情：/voddetail/<id>/ —— h1 标题、日期、所属分类（/t/<id>/）、演员、
#         简介、海报、播放线路区（vod-episodes，可多条线路多集，
#         集链接 /v/<id>-<sid>-<nid>/）、相关推荐区（info-xg-box）。
#         本源详情字段与原站一一对应。
#   播放：/v/<id>-<sid>-<nid>/ 页 player_aaaa JSON 的 url 为 m3u8 直链
#         （encrypt 0 明文/1 base64/2 base64+unescape 均已处理）。
#   搜索：/s/?wd=<词>&page=<页>；标签搜索 /s/wd/<词>/。
#
# 相关跳转与返回栈（C -> B -> A）：
#   通用壳协议没有"详情页内再推一个详情页"的接口，所以相关推荐做成详情 B
#   下面的最后一条线路「相关推荐」，每集就是一条相关视频。点相关视频打开
#   播放页 C 压在详情 B 之上：C 返回 -> B，B 返回 -> 列表 A；
#   不会把 B 替换掉（那才会 C 直接回 A），也不会退出。
#   所属分类填在 type_name、演员填在 vod_actor，壳子点它们走搜索/分类
#   新页面，返回同样回详情 B。vod_id 只存站内数字 id，换域名后仍能打开。
#
# 自动更换域名（本站是轮换镜像域名）：
#   页面里带 data-domain 永久域名标记（实测 xxxooav01.com）。本源每次拿到
#   页面都更新永久域名；当前镜像失效时，依次访问永久域名/www/入口根域名的
#   /xxoo 入口跟随跳转发现新镜像，校验通过后自动切过去重试同一路径；
#   失败域名冷却 10 分钟。extend 可传 JSON：
#   {"host": "https://新镜像", "hosts": ["https://备用1", "https://备用2"]}
#   或直接传一个域名 URL 字符串，新镜像优先使用。
import sys
import re
import json
import time
import base64
import html as _html
import urllib.request
import urllib.error
import urllib.parse
import http.cookiejar

sys.path.append('..')
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

UA = ('Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36')
ENTRY_HOST = 'https://hexi-bqal-xleq.xxxooav-108.com'
PORTAL_DOMAINS = ['xxxooav.com', 'xxxooav01.com', 'xxxooav-108.com']
# 首页取不到时的兜底栏目表（id, 名称）：专题区在前，其余分类随后
FALLBACK_TYPES = [
    (247, 'AI短剧'), (2, '国产传媒'), (163, '国产视频'), (232, '网曝黑料'),
    (236, '主播大秀'), (235, '国产自/偷拍'), (233, 'AV解说'), (86, '女优'),
    (141, '日本番號'), (1, '日本有码'), (5, '日本无码'), (30, '欧美'),
    (164, '成人动漫'), (85, '伦理电影'), (48, '国产自拍'), (231, '抖阴视频'),
    (239, '鲸鱼传媒'), (96, '相澤南'), (17, '国产精品'), (18, '国产剧情'),
    (227, '综合传媒'), (38, '麻豆合集'), (111, '天美传媒'), (112, '果冻传媒'),
    (114, '精东影业'), (128, '糖心VLOG'), (130, '星空传媒'), (168, 'MIDE'),
    (45, '国模私拍'), (67, '空姐模特'), (69, '国产学生'), (70, '人妻熟女'),
    (74, '国产 OL'), (75, '国产名人'), (36, '丝袜美腿'), (53, '绝美少女'),
    (58, '日本口爆'), (234, '萝莉少女'), (6, '强奸乱伦'), (7, '日本巨乳'),
    (9, '制服诱惑'), (10, '人妻熟女'), (11, '日本调教'), (12, '日本出轨'),
    (13, '中文字幕'), (16, '日本素人'), (32, '巨乳无码'), (35, '制服无码'),
    (89, '波多野结衣'), (87, '三上悠亚'), (88, '高桥圣子'), (90, '葵司'),
    (93, '桃乃木香奈'), (103, '松本一香'), (205, '篠田優'), (215, '川上奈奈美'),
    (225, '综合番号'), (142, '200GANA'), (146, '259LUXU'), (143, '300MIUM'),
    (149, '300MAAN'), (190, 'MIAA'), (191, 'SSIS'), (186, 'STARS'),
    (29, '成人动漫'),
]

# 敏感过滤（2026-12-18 复测新增）：幼态/师生/偷拍/流出/强奸类栏目与标题一律剔除。
# 注意：关键词过滤只能降低风险，不能保证站内其余内容干净，归类与否由用户验收决定。
BAD = re.compile(r'萝莉|幼女|未成年|少女|学生|师生|偷拍|流出|强奸|网曝|黑料|'
                 r'loli|lolita|teen|underage|schoolgirl|preteen|child', re.I)
BLOCK_TIDS = {'235', '69', '53', '234', '6', '232'}  # 偷拍/学生/少女/萝莉/强奸/网曝栏目 id

def _is_bad(s):
    return bool(BAD.search(str(s or '')))


class Spider(_BaseSpider):
    def __init__(self):
        self.hosts = ['https://xxxooav.com', ENTRY_HOST, 'https://xxxooav01.com']
        self.host = ENTRY_HOST
        self.siteUrl = self.host
        self._ua = UA
        self._portal = list(PORTAL_DOMAINS)
        self._bad_until = {}
        self._classes = None
        self._home_items = None
        self._meta = {}
        self._play_cache = {}
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    # ------------------------------------------------------------ 基础/域名
    def init(self, extend=''):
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
            # extend 里可能带 /xxoo 入口路径，只保留域名部分
            extra = ['%s://%s' % (urllib.parse.urlparse(h).scheme,
                                  urllib.parse.urlparse(h).netloc) for h in extra]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
                self.siteUrl = self.host
        except Exception:
            pass

    @staticmethod
    def _brand_mark(remarks):
        r = (remarks or '').strip()
        if r.startswith('TG-灵风'):
            return r
        return 'TG-灵风 · ' + r if r else 'TG-灵风'

    def getName(self):
        return 'XXXOOAV'

    @staticmethod
    def _valid(page):
        if not page or len(page) < 2000:
            return False
        if 'Just a moment' in page or 'cf_chl' in page:
            return False
        return ('/voddetail/' in page) or ('player_aaaa' in page)

    def _fetch_once(self, host, path):
        req = urllib.request.Request(host + path, headers={
            'User-Agent': self._ua,
            'Accept': 'text/html,application/xhtml+xml,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': host + '/xxoo',
        })
        with self._opener.open(req, timeout=5) as r:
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

    def _adopt(self, host, page):
        self.host = host
        self.siteUrl = host
        if host not in self.hosts:
            self.hosts.insert(0, host)
        self._bad_until.pop(host, None)
        # 更新永久域名标记，下次镜像失效时靠它发现新镜像
        m = re.search(r'data-domain="([\w.-]+)"', page or '')
        if m and m.group(1) not in self._portal:
            self._portal.insert(0, m.group(1))

    def _discover(self):
        """当前镜像失效时，经永久域名入口发现新镜像，返回新 host 或 ''。"""
        candidates = []
        for domain in self._portal:
            candidates.append('https://' + domain)
            candidates.append('https://www.' + domain)
        for host in candidates:
            if self._bad_until.get(host, 0) > time.time():
                continue
            try:
                real_host, page = self._fetch_once(host, '/xxoo')
                if self._valid(page):
                    self._adopt(real_host, page)
                    return real_host
                self._bad_until[host] = time.time() + 600
            except Exception:
                self._bad_until[host] = time.time() + 600
        return ''

    def _get(self, path):
        """带自动换域名的 GET：当前镜像 -> 备用镜像 -> 永久域名发现新镜像。"""
        now = time.time()
        order = [self.host] + [h for h in self.hosts if h != self.host]
        order.sort(key=lambda h: 1 if self._bad_until.get(h, 0) > now else 0)
        last_err = None
        for host in order:
            try:
                real_host, page = self._fetch_once(host, path)
                if self._valid(page):
                    self._adopt(real_host, page)
                    return page
                self._bad_until[host] = time.time() + 600
            except Exception as e:
                last_err = e
                self._bad_until[host] = time.time() + 600
        # 已知镜像全失效：经永久域名入口找新镜像，再重试同一路径
        new_host = self._discover()
        if new_host:
            real_host, page = self._fetch_once(new_host, path)
            if self._valid(page):
                self._adopt(real_host, page)
                return page
        if last_err:
            raise last_err
        return ''

    @staticmethod
    def _clean(s):
        s = re.sub(r'<[^>]+>', ' ', s or '')
        return re.sub(r'\s+', ' ', _html.unescape(s)).strip()

    def _abs(self, u):
        if not u:
            return ''
        u = _html.unescape(u.strip())
        if u.startswith('//'):
            return 'https:' + u
        return urllib.parse.urljoin(self.host + '/', u)

    @staticmethod
    def _vid_of(raw):
        m = re.search(r'/voddetail/(\d+)', str(raw or ''))
        if m:
            return m.group(1)
        m = re.search(r'^(\d+)(?:-\d+-\d+)?$', str(raw or '').strip())
        return m.group(1) if m else ''

    # ------------------------------------------------------------ 列表解析
    def _parse_list(self, page):
        items = []
        seen = set()
        for chunk in re.split(r'class="item-box"', page or '')[1:]:
            m = re.search(r'href="/voddetail/(\d+)/"', chunk)
            if not m:
                continue
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            title = ''
            tm = re.search(r'<h2[^>]*>\s*<a[^>]+title="([^"]+)"', chunk)
            if not tm:
                tm = re.search(r'<a[^>]+href="/voddetail/\d+/"[^>]*title="([^"]+)"', chunk)
            if tm:
                title = _html.unescape(tm.group(1)).strip()
            if not title:
                hm = re.search(r'<h2[^>]*>(.*?)</h2>', chunk, re.S)
                title = self._clean(hm.group(1)) if hm else vid
            if _is_bad(title):
                continue
            pic = ''
            pm = re.search(r'<img[^>]+(?:data-src|data-original|src)="([^"]+)"', chunk)
            if pm:
                pic = self._abs(pm.group(1))
            remarks = ''
            am = re.search(r'class="item-auxiliary">(.*?)</span>', chunk, re.S)
            if am:
                remarks = self._clean(re.sub(r'<!--.*?-->', '', am.group(1),
                                             flags=re.S))
            remarks = self._brand_mark(remarks)
            self._meta[vid] = {'pic': pic, 'name': title, 'remarks': remarks}
            items.append({'vod_id': vid, 'vod_name': title, 'vod_pic': pic,
                          'vod_remarks': remarks})
        return items

    @staticmethod
    def _pagecount(page, pg):
        nums = [int(x) for x in re.findall(r'/page/(\d+)/', page or '')]
        nums += [int(x) for x in re.findall(r'/t/\d+-(\d+)/', page or '')]
        return max(nums) if nums else pg

    # ------------------------------------------------------------ 首页/栏目
    def _load_home(self):
        page = self._get('/xxoo')
        # 专题区：section 标题（f-180）与紧随的 /show/<id>/ 更多链接配对
        heads = [self._clean(x) for x in
                 re.findall(r'class="[^"]*f-180[^"]*"[^>]*>(.*?)</', page, re.S)]
        shows = re.findall(r'href="/show/(\d+)/"', page)
        ordered = []
        names = {}
        for sid, head in zip(shows, heads):
            if sid not in ordered:
                ordered.append(sid)
            if head:
                names.setdefault(sid, head)
        # 导航分类 /t/<id>/
        for m in re.finditer(r'href="/t/(\d+)/"[^>]*>(.*?)</a>', page, re.S):
            tid, txt = m.group(1), self._clean(m.group(2))
            if tid not in ordered:
                ordered.append(tid)
            if txt and len(txt) <= 10 and tid not in names:
                names[tid] = txt
        if len(ordered) >= 20:
            self._classes = [{'type_id': 't:' + tid,
                              'type_name': names.get(tid, '栏目' + tid)}
                             for tid in ordered
                             if tid not in BLOCK_TIDS
                             and not _is_bad(names.get(tid, ''))]
        else:
            self._classes = [{'type_id': 't:%d' % i, 'type_name': n}
                             for i, n in FALLBACK_TYPES
                             if str(i) not in BLOCK_TIDS and not _is_bad(n)]
        self._home_items = self._parse_list(page)[:60]
        return page

    def homeContent(self, filter):
        try:
            if self._classes is None:
                self._load_home()
        except Exception:
            if self._classes is None:
                self._classes = [{'type_id': 't:%d' % i, 'type_name': n}
                                 for i, n in FALLBACK_TYPES]
        return {'class': self._classes, 'filters': {}}

    def homeVideoContent(self):
        try:
            if self._home_items is None:
                self._load_home()
            return {'list': self._home_items or []}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        tid = str(tid or '')
        cid = tid[2:] if tid.startswith('t:') else tid
        if cid in BLOCK_TIDS:
            return {'list': [], 'page': pg, 'pagecount': 1, 'limit': 90, 'total': 0}
        if not cid.isdigit():
            cid = '163'
        try:
            path = '/t/%s/' % cid if pg <= 1 else '/t/%s-%d/' % (cid, pg)
            page = self._get(path)
            items = self._parse_list(page)
            if not items:
                # 个别栏目只在 /show/ 下有列表
                path = ('/show/%s/' % cid if pg <= 1
                        else '/show/%s/page/%d/' % (cid, pg))
                page = self._get(path)
                items = self._parse_list(page)
            return {'list': items, 'page': pg,
                    'pagecount': self._pagecount(page, pg),
                    'limit': 90, 'total': 999999}
        except Exception:
            return {'list': [], 'page': pg, 'pagecount': 1, 'limit': 90, 'total': 0}

    # ------------------------------------------------------------ 详情
    @staticmethod
    def _ep_name(title):
        name = re.sub(r'[$#]+', ' ', title or '').strip()
        return name[:30] or '相关视频'

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        vid = self._vid_of(raw)
        vod = {'vod_id': vid, 'vod_name': '', 'vod_pic': '', 'vod_remarks': '',
               'vod_content': '', 'type_name': '', 'vod_year': '', 'vod_area': '',
               'vod_actor': '', 'vod_director': '',
               'vod_play_from': '播放', 'vod_play_url': '正片$' + vid}
        if not vid:
            return {'list': [vod]}
        try:
            page = self._get('/voddetail/%s/' % vid)
        except Exception:
            meta = self._meta.get(vid) or {}
            vod['vod_name'] = meta.get('name', '')
            vod['vod_pic'] = meta.get('pic', '')
            vod['vod_remarks'] = meta.get('remarks', '')
            return {'list': [vod]}

        m = re.search(r'<h1[^>]*>(.*?)</h1>', page, re.S)
        vod['vod_name'] = self._clean(m.group(1)) if m else ''
        m = re.search(r'<h6[^>]*>(.*?)</h6>', page, re.S)
        date = self._clean(m.group(1)) if m else ''
        vod['vod_remarks'] = self._brand_mark(date)
        if re.match(r'^\d{4}', date):
            vod['vod_year'] = date[:4]
        # 所属分类（面包屑/分类块的 /t/<id>/ title）
        tm = re.search(r'class="detail-info-type".*?href="/t/\d+/" title="([^"]+)"',
                       page, re.S)
        if not tm:
            tm = re.search(r'class="place[^"]*">.*?href="/t/\d+/" title="([^"]+)"',
                           page, re.S)
        if tm:
            vod['type_name'] = _html.unescape(tm.group(1)).strip()
        # 演员（mdym 标签盒）
        am = re.search(r'id="mdym"[^>]*>(.*?)</li>', page, re.S)
        if am:
            actor = self._clean(am.group(1))
            if actor and actor != '未知':
                vod['vod_actor'] = actor
        # 简介
        dm = re.search(r'class="tx-text[^"]*">\s*<p>(.*?)</p>', page, re.S)
        desc = self._clean(dm.group(1)) if dm else ''
        parts = []
        if desc and desc != vod['vod_name']:
            parts.append(desc)
        if vod['type_name']:
            parts.append('分类：' + vod['type_name'])
        if date:
            parts.append('日期：' + date)
        vod['vod_content'] = '\n'.join(parts)
        # 海报
        pm = re.search(r'detail-image-wrapper.*?<img[^>]+src="([^"]+)"', page, re.S)
        vod['vod_pic'] = self._abs(pm.group(1)) if pm else \
            (self._meta.get(vid) or {}).get('pic', '')
        if not vod['vod_name']:
            vod['vod_name'] = (self._meta.get(vid) or {}).get('name', '')

        if _is_bad(vod['vod_name']) or _is_bad(vod['type_name']):
            vod['vod_name'] = '该内容已过滤'
            vod['vod_pic'] = ''
            vod['vod_content'] = ''
            vod['vod_play_from'] = '播放'
            vod['vod_play_url'] = ''
            return {'list': [vod]}
        # 播放线路区：每条线路一个 vod-episodes section
        lines = []
        episodes = []
        for sec in re.finditer(r'class="vod-episodes"[^>]*>(.*?)</section>',
                               page, re.S):
            body = sec.group(1)
            sm = re.search(r'vod-episodes-source">(.*?)</p>', body, re.S)
            source = self._clean(sm.group(1)) if sm else ''
            source = re.sub(r'^播放[線线]路[:：]\s*', '', source) or '播放'
            eps = []
            for lm in re.finditer(
                    r'class="vod-episode-link[^"]*" href="/v/(\d+-\d+-\d+)/"'
                    r'(?:[^>]*title="([^"]*)")?[^>]*>(.*?)</a>', body, re.S):
                ep_id = lm.group(1)
                ep_name = self._clean(lm.group(3)) or '播放'
                if ep_name in ('播放影片', '播放'):
                    ep_name = '正片'
                eps.append('%s$%s' % (self._ep_name(ep_name), ep_id))
            if eps:
                lines.append(source)
                episodes.append('#'.join(eps))
        if not lines:
            lines, episodes = ['播放'], ['正片$' + vid]

        # 相关推荐（info-xg-box）-> 最后一条线路，返回栈 C->B->A
        related = []
        rm = re.search(r'class="info-xg-box"(.*)', page, re.S)
        if rm:
            for item in self._parse_list(rm.group(1)):
                if item['vod_id'] != vid:
                    related.append(item)
        if related:
            lines.append('相关推荐')
            episodes.append('#'.join('%s$%s' % (self._ep_name(i['vod_name']),
                                                i['vod_id'])
                                     for i in related))
        vod['vod_play_from'] = '$$$'.join(lines)
        vod['vod_play_url'] = '$$$'.join(episodes)
        return {'list': [vod]}

    # ------------------------------------------------------------ 搜索
    def searchContent(self, key, quick, pg=1):
        pg = int(pg or 1)
        key = str(key or '').strip()
        try:
            path = '/s/?wd=%s&page=%d' % (urllib.parse.quote(key), pg)
            page = self._get(path)
            items = self._parse_list(page)
            if not items and pg == 1:
                page = self._get('/s/wd/%s/' % urllib.parse.quote(key, safe=''))
                items = self._parse_list(page)
            return {'list': items, 'page': pg,
                    'pagecount': self._pagecount(page, pg),
                    'limit': 90, 'total': 999999}
        except Exception:
            return {'list': []}

    # ------------------------------------------------------------ 播放
    @staticmethod
    def _extract_play_url(page):
        m = re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*</script>', page or '', re.S)
        if not m:
            m = re.search(r'var player_aaaa\s*=\s*(\{.*?\});', page or '', re.S)
        if not m:
            return ''
        try:
            data = json.loads(m.group(1))
        except Exception:
            return ''
        url = str(data.get('url') or '')
        encrypt = str(data.get('encrypt') or '0')
        try:
            if encrypt == '1' and url:
                url = base64.b64decode(url).decode('utf-8', 'ignore')
            elif encrypt == '2' and url:
                url = urllib.parse.unquote(
                    base64.b64decode(url).decode('utf-8', 'ignore'))
        except Exception:
            pass
        return url

    def _resolve_episode(self, raw_id):
        """集 id 可能是 '<id>-<sid>-<nid>'，也可能是相关推荐的纯 '<id>'。"""
        raw = str(raw_id or '').strip()
        m = re.search(r'(\d+-\d+-\d+)', raw)
        if m:
            return m.group(1)
        vid = self._vid_of(raw)
        if not vid:
            return ''
        # 相关推荐点进来：取它详情页的第一集
        page = self._get('/voddetail/%s/' % vid)
        lm = re.search(r'class="vod-episode-link[^"]*" href="/v/(\d+-\d+-\d+)/"',
                       page)
        return lm.group(1) if lm else vid + '-1-1'

    def _probe_media(self, url, header):
        """真直链门禁：实测媒体头，验不过返回 False，网络异常返回 True 不误杀。"""
        try:
            req = urllib.request.Request(url, headers=dict(
                header, Range='bytes=0-4095'))
            with self._opener.open(req, timeout=10) as r:
                head = r.read(4096)
                ctype = (r.headers.get_content_type() or '').lower()
            if b'#EXTM3U' in head:
                return True
            if ctype.startswith('video/') or b'ftyp' in head[:16]:
                return True
            return False
        except Exception:
            return True

    def playerContent(self, flag, id, vipFlags):
        try:
            ep = self._resolve_episode(id)
        except Exception:
            ep = ''
        referer = '%s/v/%s/' % (self.host, ep) if ep else self.host + '/xxoo'
        header = {'User-Agent': self._ua, 'Referer': referer}
        cached = self._play_cache.get(ep)
        if cached and time.time() - cached[1] < 600:
            return {'parse': 0, 'playUrl': '', 'url': cached[0], 'header': header}
        url = ''
        if ep:
            try:
                page = self._get('/v/%s/' % ep)
                url = self._extract_play_url(page)
            except Exception:
                url = ''
        if url and self._probe_media(url, header):
            self._play_cache[ep] = (url, time.time())
            return {'parse': 0, 'playUrl': '', 'url': url, 'header': header}
        return {'parse': 1, 'playUrl': '', 'url': referer, 'header': header}

    def isVideoFormat(self, url):
        u = (url or '').lower().split('?')[0]
        return u.endswith(('.mp4', '.m3u8', '.mov', '.mkv'))

    def manualVideoCheck(self):
        return True

    def localProxy(self, param):
        return [200, 'video/mp2t', '', '']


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
            cls = [c for c in snap.get("class", [])
                   if str(c.get("type_id", "")).replace("t:", "") not in BLOCK_TIDS
                   and not _is_bad(c.get("type_name", ""))]
            lst = [v for v in snap.get("list", []) if not _is_bad(v.get("vod_name", ""))]
            return {"class": cls, "filters": snap.get("filters", {}), "list": lst}
        except Exception:
            return super().homeContent(filter)
