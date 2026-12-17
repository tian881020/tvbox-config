# -*- coding: utf-8 -*-
# MissAV TVBox Python 源 missav2（优化版，2026-12-17 联网实测）
#
# 站点形态：JAV 聚合站，中文版路径 /cn/；视频页 /cn/<番号小写>（个别带
#   -chinese-subtitle 等后缀），分类 /cn/<slug>?page=N，
#   类型 /cn/genres/<类型>?page=N，女优 /cn/actresses/<名>，
#   搜索 /cn/search/<词>?page=N。每页 12 条，分页链接含末页（如 new 末页
#   2000），pagecount 取链接最大值、total 按末页*每页算，不伪造 99999。
# 列表项：标题锚点 a.text-secondary[href=/cn/<id>]，封面 img.lozad
#   data-src=.../<id>/cover-t.jpg（src 是 base64 占位图），时长在封面角标。
# 播放直链：详情页 eval(Dean Edwards packer) 混淆 m3u8（source=playlist、
#   source842、source1280；实测无 1080 时 source1280 也指向 720p，故线路
#   按 URL 路径 /1080p/、/720p/ 标注并按 URL 去重）。本源实现 packer
#   解包重构（兼容单/双引号、m3u8 查询串 ?token= 保留），不执行 JS。
# 域名轮换：2026-12-17 实测 missav.media/.fans 可达（首页约 2.3~2.6 秒），
#   missav.ws/.ai/.live 返回 403、missav123.com 断连；候选域名轮试 +
#   页面有效性校验（MissAV 标记、无挑战页）+ 失败冷却 600 秒，
#   重定向到的新域名记为当前域名。extend 可传 {"host":...} / {"hosts":[...]}
#   / 域名 URL / 逗号分隔串指定首选域名（只改实例级 hosts，不改全局表）。
# 升级版骨架：继承 base.spider 三级导入、移动 UA、单请求 5 秒/接口总时限
#   12 秒、gzip、失败条目带原因、失败/空结果不缓存、缓存上限（页面 32 /
#   直链 64 / meta 256）、栏目快照带 homeContent.list（2026-12-17 首页
#   真实抓取 16 条，封面非空）、类型栏目动态抓 /cn/genres 兜底写死表、
#   敏感过滤（删无码流出栏目、标题词表）、真直链门禁 _probe_media
#   （parse:0 前验 #EXTM3U，验不过降 parse:1）、header dict + format + jx、
#   localProxy 四项、getDependence/action/destroy/filters 齐全、参数默认值。
# 相关推荐：同女优列表做最后一条线路保返回栈，只在详情 deadline 剩余
#   充足时抓，抓不到不拖慢详情。只 GET 公开页，不下载落盘。
import sys
import re
import json
import time
import gzip
import zlib
import html as _html
import threading
import urllib.request
import urllib.error
import urllib.parse
from collections import OrderedDict

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object

UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
# 全局候选表只读：init/换域名只改实例级 self.hosts，永不改这里
DEFAULT_HOSTS = ('https://missav.media', 'https://missav.fans',
                 'https://missav.ws', 'https://missav.ai',
                 'https://missav.live', 'https://missav123.com')
# 主栏目（已删 uncensored-leak 无码流出）
CATEGORIES = [
    ('new', '最近更新'), ('release', '新作上架'),
    ('today-hot', '今日热门'), ('weekly-hot', '本周热门'),
    ('monthly-hot', '本月热门'), ('chinese-subtitle', '中文字幕'),
    ('fc2', 'FC2'),
]
# 类型兜底表（2026-12-17 /cn/genres 实测前列，动态抓取失败时用）
FALLBACK_GENRES = ['高清', '独家', '单体作品', '巨乳', '人妻', '熟女',
                   '素人', '美少女', '口交', '多人运动', '骑乘', '痴女',
                   '薄格', '4小时以上', '苗条', '乳交', '合集', '美乳',
                   'NTR', '恋物癖', '企划', '4K', '颜射', '搭讪',
                   '逆搭讪', '中出', 'VR', '自拍']
RESERVED = {c[0] for c in CATEGORIES} | {
    'genres', 'actresses', 'makers', 'directors', 'labels', 'search',
    'vip', 'saved', 'ranking', 'login', 'register', 'playlists',
    'history', 'uncensored-leak'}
# 敏感标题/类型词表：流出/偷拍/未成年类一律不入壳
BAD = re.compile(
    r'萝莉|幼女|未成年|女高中生|女子高生|女学生|高中生|中学生|小学生|校服|'
    r'偷拍|偷窥|流出|泄露|泄漏|'
    r'强奸|强暴|乱伦|loli|preteen|underage|schoolgirl|leaked|voyeur|'
    r'\bteen\b', re.I)
BAD_GENRES = {'女高中生', '乱伦', '无码流出'}
PAGE_SIZE = 12

# 栏目快照：2026-12-17 联网抓 https://missav.fans/cn 首页真实列表注入
# 16 条（经敏感过滤、封面/时长非空），碎光壳首页只读 homeContent.list，
# 首屏秒出不依赖网络；homeVideoContent 再联网刷新。
SNAPSHOT = [
    {'vod_id': 'start-679', 'vod_name': 'START-679 一场毫无保留的街头人气调查！如果我找到一个认识我的男人，我会立刻勾搭他，并和他发生性关系。我会用我惊人的放荡技巧让他高潮迭起！ ——星野莉子 - 星乃莉子', 'vod_pic': 'https://d-surrit.mrstcdn.store/start-679/cover-t.jpg', 'vod_remarks': '2:31:38'},
    {'vod_id': 'sods-103', 'vod_name': 'SODS-103 制作部一年级应届毕业生鹤崎胡桃，19岁。她还没有勇气露面，但这是她第一次出演AV。 - 鹤崎くるみ', 'vod_pic': 'https://d-surrit.mrstcdn.store/sods-103/cover-t.jpg', 'vod_remarks': '4:05:23'},
    {'vod_id': 'sdnm-574', 'vod_name': 'SDNM-574 拥有4万名社群媒体粉丝的37岁公务员妻子长尾茜，在她最后一次拍摄成人影片时，对她的粉丝和丈夫做出了终极背叛。 “请最后一次观看我被射在里面，这是从来没有人对我做过的事。” - 永尾あかね', 'vod_pic': 'https://d-surrit.mrstcdn.store/sdnm-574/cover-t.jpg', 'vod_remarks': '2:17:36'},
    {'vod_id': 'start-690', 'vod_name': 'START-690 她竭力安抚我，但当我的阴茎进入她体内后，她的视线便变得模糊，因为她能感受到一切。她一边安抚我，一边增强我的自信。事实上，她才是那个渴望性爱的人，而且她非常爱我。宫岛芽衣', 'vod_pic': 'https://d-surrit.mrstcdn.store/start-690/cover-t.jpg', 'vod_remarks': '2:28:00'},
    {'vod_id': 'start-648', 'vod_name': 'START-648 她喝了掺有利尿剂的水，膀胱达到极限，却不被允许去厕所，于是她被抚摸、玩弄性玩具，并被猛烈地性交，最终达到高潮，喷出大量的精液！ ！真寻唯 - 唯井真寻', 'vod_pic': 'https://d-surrit.mrstcdn.store/start-648/cover-t.jpg', 'vod_remarks': '2:01:53'},
    {'vod_id': 'sdnm-575', 'vod_name': 'SDNM-575 住在大阪的单亲妈妈。涩谷月，31岁。她渴望真枪实弹的快感，最后的请求是：请把我传给其他人，即使是生的也行。已确认怀有二胎。这位单亲妈妈的阴道里被灌满了10份精液。 - 渋谷月季', 'vod_pic': 'https://d-surrit.mrstcdn.store/sdnm-575/cover-t.jpg', 'vod_remarks': '2:12:22'},
    {'vod_id': 'spsc-062', 'vod_name': 'SPSC-062 续：背叛女司令超战队盾五 - 白石环奈', 'vod_pic': 'https://d-surrit.mrstcdn.store/spsc-062/cover-t.jpg', 'vod_remarks': '1:43:37'},
    {'vod_id': 'spsc-046', 'vod_name': 'SPSC-046 美丽的处女蒙面奥罗拉·安妮·梅亚·阿玛米 - 天美めあ', 'vod_pic': 'https://d-surrit.mrstcdn.store/spsc-046/cover-t.jpg', 'vod_remarks': '1:43:23'},
    {'vod_id': 'spsc-063', 'vod_name': 'SPSC-063 沉迷于享乐的女主角温莉丝小姐佐仓美咲 - 岬樱', 'vod_pic': 'https://d-surrit.mrstcdn.store/spsc-063/cover-t.jpg', 'vod_remarks': '1:13:07'},
    {'vod_id': 'spsc-065', 'vod_name': 'SPSC-065 紧身裤危机 2 - 精彩的紧身裤！ ~ 水木梅 - 深月めい', 'vod_pic': 'https://d-surrit.mrstcdn.store/spsc-065/cover-t.jpg', 'vod_remarks': '1:43:35'},
    {'vod_id': 'spsc-060', 'vod_name': 'SPSC-060 Super Lady Targeted S软体播种地狱前野奈奈 - 前乃菜菜', 'vod_pic': 'https://d-surrit.mrstcdn.store/spsc-060/cover-t.jpg', 'vod_remarks': '1:49:59'},
    {'vod_id': 'drop-144', 'vod_name': 'DROP-144 如果这个业馀女孩因为被玩弄勃起的乳头而感到兴奋，我们是否可以对她做各种各样的其他事情？ ！', 'vod_pic': 'https://d-surrit.mrstcdn.store/drop-144/cover-t.jpg', 'vod_remarks': '4:04:24'},
    {'vod_id': 'ksbj-457', 'vod_name': 'KSBJ-457 一位同事的贤慧妻子与一位年轻男子有染，并与其有经济往来。她贿赂了该男子，并在一次蒙眼游戏中与他互换身份，体验了一次高潮迭起的NTR（被NTR）经历。 ——笹原由里 - 纱纱原百合', 'vod_pic': 'https://d-surrit.mrstcdn.store/ksbj-457/cover-t.jpg', 'vod_remarks': '1:58:15'},
    {'vod_id': 'fc2-ppv-5023564', 'vod_name': 'FC2-PPV-5023564 超高规格巨乳女神！ SS级美女呻吟扭动，性感撩人！', 'vod_pic': 'https://d-surrit.mrstcdn.store/fc2-ppv-5023564/cover-t.jpg', 'vod_remarks': '1:35:41'},
    {'vod_id': 'akdl-376', 'vod_name': 'AKDL-376 MSZ', 'vod_pic': 'https://d-surrit.mrstcdn.store/akdl-376/cover-t.jpg', 'vod_remarks': '2:01:44'},
    {'vod_id': 'ksbj-458', 'vod_name': 'KSBJ-458 岳母守寡后的第三个晚上，我忍不住拥抱了身著丧服、孤零零的岳母。 ——间宫由衣 - 真宫ゆい', 'vod_pic': 'https://d-surrit.mrstcdn.store/ksbj-458/cover-t.jpg', 'vod_remarks': '1:44:34'},
]

# 模块级缓存（壳子每次新建实例也不重踩坏域名/重复抓），全部带上限+TTL，
# 只缓存成功结果，失败/空结果永不入缓存。
_LOCK = threading.Lock()
_PAGE_CACHE = OrderedDict()    # path -> (过期, text)，上限 32，TTL 120 秒
_SRC_CACHE = OrderedDict()     # vid -> (过期, [(label,url)...])，上限 64，TTL 600 秒
_META_CACHE = OrderedDict()    # vid -> {vod_name,vod_pic,vod_remarks}，上限 256
_GENRE_CACHE = [0, None]       # [过期, [类型名...]]，TTL 3600 秒
_WORKING_HOST = [DEFAULT_HOSTS[0]]


def _cache_put(cache, key, value, cap):
    with _LOCK:
        cache[key] = value
        cache.move_to_end(key)
        while len(cache) > cap:
            cache.popitem(last=False)


def _cache_get(cache, key):
    with _LOCK:
        hit = cache.get(key)
        if hit is not None:
            cache.move_to_end(key)
        return hit


class Spider(_BaseSpider):
    def __init__(self):
        # 实例级 hosts：上次通的镜像排最前，全局 DEFAULT_HOSTS 不动
        self.hosts = [_WORKING_HOST[0]] + \
            [h for h in DEFAULT_HOSTS if h != _WORKING_HOST[0]]
        self.host = self.hosts[0]
        self.siteUrl = self.host
        self._bad_until = {}
        self._last_error = ''
        for it in SNAPSHOT:
            _cache_put(_META_CACHE, it['vod_id'], dict(it), 256)

    # ---------- 契约补齐 ----------
    def getDependence(self):
        return []

    def getName(self):
        return 'MissAV'

    def action(self, action=None):
        return {}

    def destroy(self):
        return None

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url=''):
        return bool(re.search(r'\.(m3u8|mp4)(\?|#|$)', url or '', re.I))

    def init(self, extend=''):
        """extend 兼容 dict/list/JSON 串/URL/逗号串，解析 host/hosts 顶到
        实例级候选最前；只接受像域名的串，带路径只留 scheme+netloc。"""
        try:
            hosts = []
            if isinstance(extend, dict):
                hosts = ([extend['host']] if extend.get('host') else []) + \
                    list(extend.get('hosts') or [])
            elif isinstance(extend, (list, tuple)):
                hosts = list(extend)
            elif extend:
                text = str(extend).strip()
                try:
                    data = json.loads(text)
                    if isinstance(data, dict):
                        hosts = ([data['host']] if data.get('host')
                                 else []) + list(data.get('hosts') or [])
                    elif isinstance(data, list):
                        hosts = data
                    else:
                        hosts = [text]
                except Exception:
                    hosts = [h.strip() for h in
                             re.split(r'[,;，\s]+', text) if h.strip()]
            clean = []
            for h in hosts:
                h = str(h).strip().rstrip('/')
                if not h:
                    continue
                if not h.startswith('http'):
                    h = 'https://' + h
                parts = urllib.parse.urlparse(h)
                if parts.scheme in ('http', 'https') and re.fullmatch(
                        r'[a-z0-9\-]+(\.[a-z0-9\-]+)+(:\d+)?',
                        parts.netloc, re.I):
                    url = '%s://%s' % (parts.scheme, parts.netloc)
                    if url not in clean:
                        clean.append(url)
            if clean:
                self.hosts = clean + [h for h in self.hosts
                                       if h not in clean]
                self.host = self.hosts[0]
                self.siteUrl = self.host
        except Exception:
            pass

    # ---------- 基础工具 ----------
    @staticmethod
    def _clean(s):
        s = re.sub(r'<[^>]+>', ' ', s or '')
        return re.sub(r'\s+', ' ', _html.unescape(s)).strip()

    def _abs(self, u):
        u = _html.unescape((u or '').strip())
        if not u or u.startswith('data:'):
            return ''
        if u.startswith('//'):
            return 'https:' + u
        return urllib.parse.urljoin(self.host + '/', u)

    @staticmethod
    def _fail(why='网络超时'):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or '无内容'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}

    @staticmethod
    def _page_no(pg):
        try:
            return max(1, int(pg or 1))
        except Exception:
            return 1

    # ---------- 网络：候选域名轮试 + 有效性校验 + 冷却 + deadline ----------
    @staticmethod
    def _valid(text):
        return bool(text) and len(text) > 2000 \
            and 'Just a moment' not in text and 'cf_chl' not in text \
            and ('MissAV' in text or 'text-secondary' in text)

    def _fetch(self, host, path, deadline):
        timeout = min(5.0, deadline - time.time())
        if timeout < 0.5:
            raise TimeoutError('总时限已到')
        req = urllib.request.Request(host + path, headers={
            'User-Agent': UA, 'Referer': host + '/cn',
            'Accept-Encoding': 'gzip',
            'Accept-Language': 'zh-CN,zh;q=0.9'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(3_000_001)[:3_000_000]
            enc = (r.headers.get('Content-Encoding') or '').lower()
            final = r.geturl()
        if 'gzip' in enc or raw[:2] == b'\x1f\x8b':
            try:
                raw = gzip.decompress(raw)
            except Exception:
                pass
        elif 'deflate' in enc:
            try:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
            except Exception:
                pass
        return raw.decode('utf-8', 'ignore'), final

    def _get(self, path, deadline=None):
        """成功返回页面文本；失败返回 '' 并把原因记进 self._last_error。
        只缓存成功页面，失败不缓存，下次调用重试。"""
        deadline = deadline or (time.time() + 12)
        hit = _cache_get(_PAGE_CACHE, path)
        if hit and hit[0] > time.time():
            return hit[1]
        now = time.time()
        order = [self.host] + [h for h in self.hosts if h != self.host]
        # 冷却中的排后，但全冷却时仍按原序试（deadline 兜底），不直接空白
        order.sort(key=lambda h: self._bad_until.get(h, 0) > now)
        errors = []
        for host in order:
            if time.time() >= deadline:
                errors.append('总时限12秒已到')
                break
            try:
                text, final = self._fetch(host, path, deadline)
            except urllib.error.HTTPError as e:
                errors.append('HTTP %s' % e.code)
                text = ''
            except Exception as e:
                errors.append('超时' if 'timed out' in str(e).lower()
                              or isinstance(e, TimeoutError)
                              else '连接失败')
                text = ''
            if self._valid(text):
                # 跟随重定向记新域名（实例级，不改全局表）
                parts = urllib.parse.urlparse(final or '')
                if parts.scheme in ('http', 'https') and parts.netloc:
                    host = '%s://%s' % (parts.scheme, parts.netloc)
                    if host not in self.hosts:
                        self.hosts.insert(0, host)
                        del self.hosts[12:]
                self.host = host
                self.siteUrl = host
                _WORKING_HOST[0] = host
                self._last_error = ''
                _cache_put(_PAGE_CACHE, path, (time.time() + 120, text), 32)
                return text
            if text:
                errors.append('挑战页/无效页')
            self._bad_until[host] = time.time() + 600
        # 原因优先报 HTTP 状态，其次超时/连接
        self._last_error = next(
            (e for e in errors if e.startswith('HTTP')),
            errors[0] if errors else '无内容')
        return ''

    # ---------- 列表解析 ----------
    @staticmethod
    def _attrs(tag):
        attrs = {}
        for m in re.finditer(r'([:\w-]+)\s*=\s*(["\'])(.*?)\2', tag, re.S):
            attrs[m.group(1).lower()] = _html.unescape(m.group(3))
        return attrs

    def _covers(self, text):
        """封面懒加载全查：data-src/data-original/data-lazy-src/data-thumb/
        thumb/srcset(取最大宽)/src，跳过 data: 占位图与 preview 视频。"""
        covers = {}
        for m in re.finditer(r'<img\b[^>]*>', text, re.I):
            attrs = self._attrs(m.group(0))
            cand = ''
            for key in ('data-src', 'data-original', 'data-lazy-src',
                        'data-thumb', 'thumb'):
                if attrs.get(key) and not attrs[key].startswith('data:'):
                    cand = attrs[key]
                    break
            if not cand and attrs.get('srcset'):
                best, best_w = '', -1
                for part in attrs['srcset'].split(','):
                    bits = part.strip().split()
                    if not bits:
                        continue
                    w = 0
                    if len(bits) > 1:
                        wm = re.match(r'(\d+)w', bits[1])
                        w = int(wm.group(1)) if wm else 0
                    if w >= best_w:
                        best, best_w = bits[0], w
                cand = best
            if not cand and attrs.get('src') \
                    and not attrs['src'].startswith('data:'):
                cand = attrs['src']
            if not cand or 'preview' in cand:
                continue
            vm = re.search(r'/([a-z0-9][a-z0-9-]*)/cover-[a-z]\.jpg', cand)
            if vm:
                covers.setdefault(vm.group(1), self._abs(cand))
        return covers

    def _parse_list(self, text):
        if not text:
            return []
        covers = self._covers(text)
        durs = {}
        for m in re.finditer(
                r'href=(["\'])[^"\']*/cn/([a-z0-9][a-z0-9-]*)\1[^>]*>\s*'
                r'<span[^>]*>\s*([0-9]+(?::[0-9]{2}){1,2})\s*</span>',
                text):
            durs.setdefault(m.group(2), m.group(3))
        items, seen = [], set()
        for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', text, re.S | re.I):
            attrs = self._attrs(m.group(1))
            if 'text-secondary' not in (attrs.get('class') or ''):
                continue
            hm = re.search(r'/cn/([a-z0-9][a-z0-9-]*)(?:[?#/]|$)',
                           attrs.get('href') or '')
            if not hm:
                continue
            vid, title = hm.group(1), self._clean(m.group(2))
            if vid in seen or vid in RESERVED or not title:
                continue
            if 'uncensored-leak' in vid or BAD.search(title):
                continue
            seen.add(vid)
            item = {'vod_id': vid, 'vod_name': title,
                    'vod_pic': covers.get(vid, ''),
                    'vod_remarks': durs.get(vid, '')}
            items.append(item)
            _cache_put(_META_CACHE, vid, dict(item), 256)
        return items

    @staticmethod
    def _pagecount(text, pg):
        pages = [int(p) for p in re.findall(r'[?&]page=(\d+)', text or '')]
        return max(pages + [pg])

    def _list_result(self, text, pg, empty_msg='无内容'):
        if not text:
            return {'list': [self._fail(self._last_error)], 'page': pg,
                    'pagecount': pg, 'limit': PAGE_SIZE, 'total': 0}
        items = self._parse_list(text)
        pagecount = self._pagecount(text, pg)
        if not items:
            # 首页空=无结果/被过滤给条目说明；翻页空=真到尾，空列表让壳停
            lst = [self._fail(empty_msg)] if pg == 1 else []
            return {'list': lst, 'page': pg, 'pagecount': pagecount,
                    'limit': PAGE_SIZE, 'total': 0}
        total = (pagecount - 1) * PAGE_SIZE + \
            (len(items) if pg >= pagecount else PAGE_SIZE)
        return {'list': items, 'page': pg, 'pagecount': pagecount,
                'limit': PAGE_SIZE, 'total': total}

    # ---------- 类型栏目：动态抓 genres，失败兜底写死表 ----------
    def _genres(self, deadline):
        if _GENRE_CACHE[1] and _GENRE_CACHE[0] > time.time():
            return list(_GENRE_CACHE[1])
        names, seen = [], set()
        text = self._get('/cn/genres', deadline)
        if text:
            for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', text, re.S | re.I):
                attrs = self._attrs(m.group(1))
                hm = re.search(r'/cn/genres/([^"/?#]+)',
                               attrs.get('href') or '')
                if not hm:
                    continue
                name = self._clean(m.group(2))
                if not name or '条影片' in name:
                    name = urllib.parse.unquote(hm.group(1))
                if name in seen or name in BAD_GENRES or BAD.search(name):
                    continue
                seen.add(name)
                names.append(name)
                if len(names) >= 30:
                    break
        if len(names) >= 8:
            _GENRE_CACHE[0] = time.time() + 3600
            _GENRE_CACHE[1] = list(names)
            return names
        return list(FALLBACK_GENRES)  # 失败不缓存，下次重试动态抓

    @staticmethod
    def _genre_tid(name):
        return 'genres/' + urllib.parse.quote(name, safe='')

    def _filters(self, genres):
        options = [{'n': '全部', 'v': ''}] + [
            {'n': g, 'v': self._genre_tid(g)} for g in genres]
        return {tid: [{'key': 'genre', 'name': '类型', 'value': options}]
                for tid, _ in CATEGORIES}

    # ---------- TVBox 协议 ----------
    def homeContent(self, filter=None):
        deadline = time.time() + 12
        # 快照列表秒出；类型动态抓给 6 秒子预算，抓不到用兜底表不拖首页
        genres = self._genres(min(deadline, time.time() + 6))
        classes = [{'type_id': t, 'type_name': n} for t, n in CATEGORIES]
        classes += [{'type_id': self._genre_tid(g), 'type_name': g}
                    for g in genres]
        return {'class': classes, 'filters': self._filters(genres),
                'list': [dict(it) for it in SNAPSHOT]}

    def homeVideoContent(self):
        text = self._get('/cn', time.time() + 12)
        items = self._parse_list(text) if text else []
        return {'list': items or [dict(it) for it in SNAPSHOT]}

    @staticmethod
    def _extend_dict(extend, filter_arg=None):
        for src in (extend, filter_arg):
            if isinstance(src, dict) and src:
                return src
            if isinstance(src, str) and src.strip().startswith('{'):
                try:
                    data = json.loads(src)
                    if isinstance(data, dict):
                        return data
                except Exception:
                    pass
        return {}

    def categoryContent(self, tid='new', pg=1, filter=None, extend=None):
        pg = self._page_no(pg)
        deadline = time.time() + 12
        ext = self._extend_dict(extend, filter)
        if ext.get('genre'):
            tid = str(ext['genre'])
        tid = str(tid or 'new').strip().strip('/')
        tid = re.sub(r'^cn/', '', tid)
        if tid == 'uncensored-leak' or 'uncensored-leak' in tid:
            return {'list': [self._fail('该栏目已过滤')], 'page': pg,
                    'pagecount': 1, 'limit': PAGE_SIZE, 'total': 0}
        if tid.startswith(('genres/', 'actresses/', 'makers/',
                           'directors/', 'labels/')):
            kind, _, name = tid.partition('/')
            name = urllib.parse.unquote(name)
            if BAD.search(name) or name in BAD_GENRES:
                return {'list': [self._fail('该栏目已过滤')], 'page': pg,
                        'pagecount': 1, 'limit': PAGE_SIZE, 'total': 0}
            path = '/cn/%s/%s?page=%d' % (
                kind, urllib.parse.quote(name, safe=''), pg)
        elif re.fullmatch(r'[a-z0-9][a-z0-9-]*', tid):
            path = '/cn/%s?page=%d' % (tid, pg)
        else:
            return {'list': [self._fail('未知栏目')], 'page': pg,
                    'pagecount': 1, 'limit': PAGE_SIZE, 'total': 0}
        return self._list_result(self._get(path, deadline), pg)

    def searchContent(self, key='', quick=False, pg='1'):
        pg = self._page_no(pg)
        key = str(key or '').strip()
        if not key:
            return {'list': [self._fail('搜索词为空')], 'page': pg,
                    'pagecount': 1, 'limit': PAGE_SIZE, 'total': 0}
        if BAD.search(key):
            return {'list': [self._fail('该搜索词已过滤')], 'page': pg,
                    'pagecount': 1, 'limit': PAGE_SIZE, 'total': 0}
        path = '/cn/search/%s?page=%d' % (
            urllib.parse.quote(key, safe=''), pg)
        return self._list_result(
            self._get(path, time.time() + 12), pg,
            empty_msg='无搜索结果: ' + key)

    def searchContentPage(self, key='', quick=False, pg='1'):
        return self.searchContent(key, quick, pg)

    # ---------- packer 解包（不执行 JS） ----------
    @staticmethod
    def _unpack(payload, radix, count, words):
        def to_base(n, base):
            digs = '0123456789abcdefghijklmnopqrstuvwxyz'
            if n == 0:
                return '0'
            out = ''
            while n:
                out = digs[n % base] + out
                n //= base
            return out
        table = {}
        for i in range(count):
            key = to_base(i, radix)
            table[key] = words[i] if i < len(words) and words[i] else key
        return re.sub(r'\b\w+\b',
                      lambda m: table.get(m.group(0), m.group(0)), payload)

    @classmethod
    def _unpack_page(cls, text):
        # packer 正则兼容单/双引号：}('payload',radix,count,'words'.split('|'))
        m = re.search(
            r"""eval\(function\(p,a,c,k,e,d\).*?\}\(\s*(['"])"""
            r"""((?:\\.|(?!\1).)*)\1\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(['"])"""
            r"""((?:\\.|(?!\5).)*)\5\s*\.split\(\s*(['"])\|\7\s*\)""",
            text or '', re.S)
        if not m:
            return ''
        payload = m.group(2).replace("\\'", "'").replace('\\"', '"')
        words = m.group(6).replace("\\'", "'").replace('\\"', '"')
        try:
            return cls._unpack(payload, int(m.group(3)), int(m.group(4)),
                               words.split('|'))
        except Exception:
            return ''

    @staticmethod
    def _label_of(url, var=''):
        if '/1080p/' in url or ('1280' in var and '/720p/' not in url):
            return '1080p'
        if '/720p/' in url or '842' in var:
            return '720p'
        if 'playlist' in url:
            return 'HLS'
        return '播放'

    def _extract_sources(self, text):
        found = []  # (label, url)，按 URL 去重，m3u8 查询串完整保留
        plain = self._unpack_page(text)
        for src in (plain, text or ''):
            if not src:
                continue
            src = src.replace('\\/', '/')
            for m in re.finditer(
                    r"""(source\w*)\s*=\s*(['"])"""
                    r"""(https?://[^'"]+?\.m3u8(?:\?[^'"]*)?)\2""", src):
                found.append((self._label_of(m.group(3), m.group(1)),
                              _html.unescape(m.group(3))))
            if found:
                break
            for m in re.finditer(
                    r"""https?://[^\s"'<>]+?\.m3u8(?:\?[^\s"'<>]*)?""",
                    src):
                url = _html.unescape(m.group(0))
                found.append((self._label_of(url), url))
            if found:
                break
        if not found:
            # 兜底：surrit uuid 拼 playlist（播放时 _probe_media 验真）
            m = re.search(r'surrit[^\s"\']*?/([0-9a-f-]{36})/', text or '')
            if m:
                found.append(('HLS', 'https://surrit.mrstcdn.store/%s/'
                                     'playlist.m3u8' % m.group(1)))
        order = {'1080p': 0, '720p': 1, 'HLS': 2, '播放': 3}
        out, seen_url, seen_label = [], set(), set()
        for label, url in sorted(found, key=lambda x: order.get(x[0], 3)):
            if url in seen_url or label in seen_label:
                continue
            if re.search(r'preview|trailer|/ad[s]?/', url, re.I):
                continue
            seen_url.add(url)
            seen_label.add(label)
            out.append((label, url))
        return out

    def _sources(self, vid, text=None, deadline=None):
        hit = _cache_get(_SRC_CACHE, vid)
        if hit and hit[0] > time.time():
            return list(hit[1])
        if text is None:
            text = self._get('/cn/' + vid, deadline)
        sources = self._extract_sources(text) if text else []
        if sources:  # 空结果不缓存 600 秒，下次点击重试
            _cache_put(_SRC_CACHE, vid,
                       (time.time() + 600, list(sources)), 64)
        return sources

    # ---------- 详情 ----------
    @staticmethod
    def _og(text, prop):
        m = re.search(r'<meta[^>]+property=(["\'])%s\1[^>]+content='
                      r'(["\'])(.*?)\2' % re.escape(prop), text or '', re.S)
        if not m:
            m = re.search(r'<meta[^>]+content=(["\'])(.*?)\1[^>]+property='
                          r'(["\'])%s\3' % re.escape(prop), text or '', re.S)
            return _html.unescape(m.group(2)) if m else ''
        return _html.unescape(m.group(3))

    def _info_links(self, text, kind):
        """只在详情信息区（发行日期起）里取链接，避开导航栏 VR 等噪声。"""
        start = (text or '').find('发行日期')
        scope = text[start:start + 12000] if start >= 0 else (text or '')
        names = []
        for m in re.finditer(
                r'href=(["\'])[^"\']*/cn/%s/([^"\']+)\1[^>]*>(.*?)</a>'
                % kind, scope, re.S):
            name = self._clean(m.group(3)) or \
                urllib.parse.unquote(m.group(2))
            if name and name not in names and name != 'ranking':
                names.append(name)
        return names

    @staticmethod
    def _label_value(text, name):
        start = (text or '').find('发行日期')
        scope = text[start:start + 12000] if start >= 0 else (text or '')
        m = re.search(re.escape(name) + r':\s*(?:<[^>]+>\s*)*([^<\n]+)',
                      scope)
        return m.group(1).strip() if m else ''

    def detailContent(self, ids=None):
        deadline = time.time() + 12
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        vid = str(raw or '').strip().lower().rstrip('/').split('/')[-1]
        vid = vid.split('?')[0]
        if not vid or vid == 'fail' or 'uncensored-leak' in vid:
            return {'list': [dict(self._fail('无效番号'),
                                  vod_play_from='播放',
                                  vod_play_url='播放$fail')]}
        text = self._get('/cn/' + vid, deadline)
        meta = _cache_get(_META_CACHE, vid) or {}
        if not text:
            # 详情拉不到也给骨架+播放线，点播放时 playerContent 再试
            return {'list': [{
                'vod_id': vid,
                'vod_name': meta.get('vod_name') or
                ('加载失败: ' + (self._last_error or '无内容')),
                'vod_pic': meta.get('vod_pic', ''),
                'vod_remarks': meta.get('vod_remarks', '下拉刷新重试'),
                'vod_year': '', 'vod_actor': '', 'vod_director': '',
                'type_name': '', 'vod_area': '',
                'vod_content': '详情加载失败: ' + (self._last_error or ''),
                'vod_play_from': '播放', 'vod_play_url': '播放$' + vid}]}
        title = self._og(text, 'og:title') or meta.get('vod_name') or \
            vid.upper()
        title = re.sub(r'\s*[-|]\s*MissAV.*$', '', title).strip()
        if BAD.search(title):
            return {'list': [dict(self._fail('该标题已过滤'),
                                  vod_id=vid, vod_play_from='过滤',
                                  vod_play_url='过滤$fail')]}
        actresses = self._info_links(text, 'actresses')
        if not actresses and self._og(text, 'og:video:actor'):
            actresses = [self._og(text, 'og:video:actor')]
        genres = [g for g in self._info_links(text, 'genres')
                  if g not in BAD_GENRES and not BAD.search(g)]
        directors = self._info_links(text, 'directors')
        makers = self._info_links(text, 'makers')
        labels = self._info_links(text, 'labels')
        date = self._label_value(text, '发行日期') or \
            (self._og(text, 'og:video:release_date') or '')[:10]
        dur = self._og(text, 'og:video:duration')
        remarks = meta.get('vod_remarks', '')
        if dur.isdigit():
            s = int(dur)
            remarks = '%d:%02d:%02d' % (s // 3600, s % 3600 // 60, s % 60)
        flags, lines = [], []
        for label, _url in self._sources(vid, text, deadline):
            flags.append(label)
            lines.append('%s$%s' % (label, vid))
        if not flags:
            flags, lines = ['播放'], ['播放$' + vid]
        # 相关推荐：同女优列表（无女优用首个具体类型），只在剩余时间
        # 充足时抓一次，deadline 内完成，抓不到不拖慢详情
        rel = []
        if deadline - time.time() > 3:
            rel_path = ''
            if actresses:
                rel_path = '/cn/actresses/%s' % urllib.parse.quote(
                    actresses[0], safe='')
            else:
                specific = [g for g in genres if g not in (
                    '高清', '4K', 'VR', '独家', '单体作品', '合集')]
                if specific:
                    rel_path = '/cn/genres/%s' % urllib.parse.quote(
                        specific[0], safe='')
            if rel_path:
                # 相关推荐子预算 5.5 秒：首选域名不行也不轮满全部镜像拖详情
                rel_text = self._get(
                    rel_path, min(deadline, time.time() + 5.5))
                if rel_text:
                    rel = [it for it in self._parse_list(rel_text)
                           if it['vod_id'] != vid][:12]
        if rel:
            flags.append('相关推荐')
            lines.append('#'.join('%s$%s' % (
                it['vod_name'][:30].replace('$', '').replace('#', ''),
                it['vod_id']) for it in rel))
        content_bits = ['番号: ' + vid.upper()]
        if date:
            content_bits.append('发行日期: ' + date)
        if makers:
            content_bits.append('发行商: ' + ','.join(makers))
        if labels:
            content_bits.append('标签: ' + ','.join(labels))
        vod = {
            'vod_id': vid, 'vod_name': title,
            'vod_pic': self._og(text, 'og:image') or meta.get('vod_pic', ''),
            'vod_remarks': remarks,
            'vod_year': date[:4] if date else '',
            'vod_actor': ','.join(actresses),
            'vod_director': ','.join(directors) or
            self._og(text, 'og:video:director'),
            'type_name': ','.join(genres[:8]),
            'vod_area': '',
            'vod_content': ' '.join(content_bits),
            'vod_play_from': '$$$'.join(flags),
            'vod_play_url': '$$$'.join(lines),
        }
        return {'list': [vod]}

    # ---------- 播放：真直链门禁 ----------
    def _probe_media(self, url, header, deadline=None):
        """parse:0 前验真：m3u8 验 #EXTM3U 头，mp4 验 ftyp；
        HTML/403/404/超时一律判不过，降 parse:1 交壳嗅探，不冒充直链。"""
        deadline = deadline or (time.time() + 12)
        timeout = min(5.0, deadline - time.time())
        if timeout < 0.5:
            return False
        headers = dict(header or {})
        if '.mp4' in url.lower():
            headers['Range'] = 'bytes=0-2047'
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                head = r.read(2048)
                ctype = (r.headers.get('Content-Type') or '').lower()
            if head.lstrip(b'\xef\xbb\xbf \t\r\n').startswith(b'#EXTM3U'):
                return True
            if b'ftyp' in head[:16]:
                return True
            return ('mpegurl' in ctype or 'video' in ctype) and \
                b'<html' not in head[:512].lower()
        except Exception:
            return False

    def playerContent(self, flag='', id='', vipFlags=None):
        deadline = time.time() + 12
        vid = str(id or '').strip().lower().rstrip('/').split('/')[-1]
        vid = vid.split('?')[0]
        header = {'User-Agent': UA,
                  'Referer': '%s/cn/%s' % (self.host, vid)}
        sources = self._sources(vid, deadline=deadline) if vid and \
            vid != 'fail' else []
        # 指定线路优先，其余按清晰度兜底逐个过门禁
        ordered = [s for s in sources if s[0] == flag] + \
            [s for s in sources if s[0] != flag]
        for _label, url in ordered:
            if self._probe_media(url, header, deadline):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                        'header': header,
                        'format': 'application/x-mpegURL'
                        if '.m3u8' in url.lower() else 'video/mp4'}
        return {'parse': 1, 'jx': 0, 'playUrl': '',
                'url': '%s/cn/%s' % (self.host, vid),
                'header': header, 'format': ''}

    # ---------- localProxy 四项 ----------
    def localProxy(self, param=None):
        """四项列表 [状态码, MIME, body(bytes), header字典]，错误也四项。
        支持 ?url=<本站/CDN 图片> 转发补 Referer（封面防盗链兜底），
        只允许本站与 surrit CDN 域名，不做开放代理。"""
        try:
            if isinstance(param, str):
                try:
                    param = json.loads(param)
                except Exception:
                    param = dict(urllib.parse.parse_qsl(param))
            param = param if isinstance(param, dict) else {}
            url = str(param.get('url') or '')
            if url:
                parts = urllib.parse.urlparse(url)
                allowed = ('mrstcdn.store',) + tuple(
                    urllib.parse.urlparse(h).netloc for h in self.hosts)
                if parts.scheme in ('http', 'https') and any(
                        parts.netloc == a or parts.netloc.endswith('.' + a)
                        for a in allowed if a):
                    req = urllib.request.Request(url, headers={
                        'User-Agent': UA, 'Referer': self.host + '/cn',
                        'Accept-Encoding': 'gzip'})
                    with urllib.request.urlopen(req, timeout=5) as r:
                        body = r.read(2_000_001)[:2_000_000]
                        ctype = r.headers.get('Content-Type') or \
                            'application/octet-stream'
                        enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc or body[:2] == b'\x1f\x8b':
                        try:
                            body = gzip.decompress(body)
                        except Exception:
                            pass
                    return [200, ctype, body, {}]
            return [404, 'text/plain', b'Not Found', {}]
        except Exception:
            return [404, 'text/plain', b'Not Found', {}]
