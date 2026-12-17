# -*- coding: utf-8 -*-
"""
HQporn TVBox Python 源 v1 (在线源写法, 2026-12-18 实测)
实测: hqporn.xxx 服务端渲染(Cloudflare后, 本机200); 首页 /=热门, /trend/N/ 翻页;
 最新 /fresh/[N/], /fresh/15min/[N/], /fresh/30min/[N/]; 最佳 /best/[N/];
 分类 /hd/<slug>/[N/] (站内500类, 过滤未成年/偷拍/乱伦/强奸等后432类);
 频道 /channels/<slug>/[N/] (站内181个, 过滤后168个);
 搜索 /search/<词>/[N/]; 卡片 /<slug>_<id>.html + icdn05封面jpg真图 + 时长, 108条/页(取前60);
 详情页 <source src="vcdn02.hqporn.xxx/key=...,end=.../...mp4"> 签名直链(480/720等, 现取,
 Range探活206 video/mp4, 无Referer亦通); 相关推荐在详情页卡片区, 作第二线路。
 未成年/偷拍/乱伦/强奸等分类不设栏+卡片分类/标题过滤+搜索违规词拦截;
 首页快照秒开+后台刷新; 手机规格5s/12s, 失败显示原因不缓存。本机通不等于手机通, 待手机实测。
"""
import re, json, time, zlib, base64, html, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

HOST = "https://hqporn.xxx"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|young|youth|underage|preteen|loli|shota|school|student|college|"
                 r"cheerleader|babysitter|teacher|daughter|sister|brother|\bsons?\b|\bsis\b|\bbro\b|"
                 r"step|incest|family|\bmoms?\b|mother|\bdad\b|daddy|uncle|aunt|cousin|taboo|"
                 r"voyeur|hidden|spy ?cam|upskirt|rape|forced|non-?consensual|sleeping|asleep|"
                 r"passed out|drunk|unconscious|barely legal|hentai|cartoon|jailbait|little girl|"
                 r"\b1[0-7]\s*(yo|years? old)\b|萝莉|少女|学生|乱伦|偷拍|偷窥|未成年|强奸", re.I)
BOARDS = [('trend', '热门'), ('fresh', '最新'), ('best', '最佳'),
          ('fresh15', '最新15分钟+'), ('fresh30', '最新30分钟+')]
CATS = [
    ('3some', 'Threesome'), ('4some', 'Foursome'), ('amateur-anal', 'Amateur Anal'), ('amateur-asian', 'Amateur Asian'),
    ('amateur-blowjob', 'Amateur Blowjob'), ('amateur-cougar', 'Amateur Cougar'), ('amateur-cuckold', 'Amateur Cuckold'), ('amateur-cumshot', 'Amateur Cumshot'),
    ('amateur-deepthroat', 'Amateur Deepthroat'), ('amateur-doggystyle', 'Amateur Doggystyle'), ('amateur-fake-tits', 'Amateur Fake Tits'), ('amateur-ffm', 'Amateur FFM'),
    ('amateur-french', 'Amateur French'), ('amateur-gangbang', 'Amateur Gangbang'), ('amateur-interracial', 'Amateur Interracial'), ('amateur-milf', 'Amateur MILF'),
    ('amateur-mmf', 'Amateur MMF'), ('amateur-sex', 'Amateur'), ('amateur-threesome', 'Amateur Threesome'), ('american', 'American'),
    ('anal-creampie', 'Anal Creampie'), ('anal-dildo', 'Anal Dildo'), ('anal-fingering', 'Anal Fingering'), ('anal-pov', 'Anal POV'),
    ('anal-sex', 'Anal'), ('anal-sex-toys', 'Anal Sex Toys'), ('anal-wife', 'Anal Wife'), ('arabian', 'Arabian'),
    ('asian', 'Asian'), ('asian-anal', 'Asian Anal'), ('asian-bbw', 'Asian BBW'), ('asian-bondage', 'Asian Bondage'),
    ('asian-compilation', 'Asian Compilation'), ('asian-creampie', 'Asian Creampie'), ('asian-cuckold', 'Asian Cuckold'), ('asian-doggystyle', 'Asian Doggystyle'),
    ('asian-facesitting', 'Asian Facesitting'), ('asian-femdom', 'Asian Femdom'), ('asian-fisting', 'Asian Fisting'), ('asian-lesbian', 'Asian Lesbian'),
    ('asian-mature', 'Asian Mature'), ('asian-milf', 'Asian MILF'), ('asian-pov', 'Asian POV'), ('bathroom', 'Bathroom'),
    ('bbc', 'Big Black Cock'), ('bbc-anal', 'Big Black Cock Anal'), ('bbw-big-black-cock', 'BBW Big Black Cock'), ('bbw-big-boobs', 'BBW Big Boobs'),
    ('bbw-compilation', 'BBW Compilation'), ('bbw-creampie', 'BBW Creampie'), ('bbw-double-penetration', 'BBW Double Penetration'), ('bbw-femdom', 'BBW Femdom'),
    ('bbw-ffm', 'BBW FFM'), ('bbw-granny', 'BBW Granny'), ('bbw-latina', 'BBW Latina'), ('bbw-lesbian', 'BBW Lesbian'),
    ('bbw-lingerie', 'BBW Lingerie'), ('bbw-milf', 'BBW MILF'), ('bbw-mmf', 'BBW MMF'), ('bbw-pawg', 'BBW PAWG'),
    ('bbw-pov', 'BBW POV'), ('bbw-threesome', 'BBW Threesome'), ('bdsm', 'BDSM'), ('bdsm-anal', 'BDSM Anal'),
    ('bdsm-gangbang', 'BDSM Gangbang'), ('bdsm-sex-toys', 'BDSM Sex Toys'), ('bdsm-slave', 'BDSM Slave'), ('bdsm-whipped', 'BDSM Whipped'),
    ('beach', 'Beach'), ('big-ass', 'Big Ass'), ('big-ass-anal', 'Big Ass Anal'), ('big-ass-facesitting', 'Big Ass Facesitting'),
    ('big-ass-latina', 'Big Ass Latina'), ('big-ass-milf', 'Big Ass MILF'), ('big-ass-pornstars', 'Big Ass Pornstars'), ('big-black-cock-blowjob', 'Big Black Cock Blowjob'),
    ('big-black-cock-compilation', 'Big Black Cock Compilation'), ('big-black-cock-cuckold', 'Big Black Cock Cuckold'), ('big-black-cock-cumshot', 'Big Black Cock Cumshot'), ('big-black-cock-deepthroat', 'Big Black Cock Deepthroat'),
    ('big-black-cock-doggystyle', 'Big Black Cock Doggystyle'), ('big-black-cock-gangbang', 'Big Black Cock Gangbang'), ('big-boobs', 'Big Boobs'), ('big-boobs-anal', 'Big Boobs Anal'),
    ('big-boobs-blowjob', 'Big Boobs Blowjob'), ('big-cock', 'Big Cock'), ('big-cock-blowjob', 'Big Cock Blowjob'), ('big-cock-deepthroat', 'Big Cock Deepthroat'),
    ('big-cock-handjob', 'Big Cock Handjob'), ('black', 'Black'), ('black-anal', 'Black Anal'), ('blonde', 'Blonde'),
    ('blonde-anal', 'Blonde Anal'), ('blonde-blowjob', 'Blonde Blowjob'), ('blonde-doggystyle', 'Blonde Doggystyle'), ('blowjob-compilation', 'Blowjob Compilation'),
    ('blowjobs', 'Blowjob'), ('bondage', 'Bondage'), ('bondage-anal', 'Bondage Anal'), ('bondage-sex-toys', 'Bondage Sex Toys'),
    ('brazzers', 'Brazzers'), ('british', 'British'), ('brunette', 'Brunette'), ('brunette-milf', 'Brunette MILF'),
    ('bukkake', 'Bukkake'), ('busty-anal', 'Busty Anal'), ('busty-bbw', 'Busty BBW'), ('busty-blonde', 'Busty Blonde'),
    ('busty-blowjob', 'Busty Blowjob'), ('busty-brunette', 'Busty Brunette'), ('busty-ebony', 'Busty Ebony'), ('busty-granny', 'Busty Granny'),
    ('busty-latina', 'Busty Latina'), ('busty-lesbian', 'Busty Lesbian'), ('busty-mature', 'Busty Mature'), ('busty-milf', 'Busty MILF'),
    ('busty-petite', 'Busty Petite'), ('busty-redhead', 'Busty Redhead'), ('car', 'Car'), ('car-blowjob', 'Car Blowjob'),
    ('cash', 'Cash'), ('casting', 'Casting'), ('cfnm', 'CFNM'), ('cheating', 'Cheating'),
    ('chinese', 'Chinese'), ('chinese-massage', 'Chinese Massage'), ('chinese-milf', 'Chinese MILF'), ('chubby', 'Chubby'),
    ('chubby-anal', 'Chubby Anal'), ('chubby-asian', 'Chubby Asian'), ('chubby-big-boobs', 'Chubby Big Boobs'), ('chubby-cougar', 'Chubby Cougar'),
    ('chubby-creampie', 'Chubby Creampie'), ('chubby-ffm', 'Chubby FFM'), ('chubby-hairy-pussy', 'Chubby Hairy Pussy'), ('chubby-lesbian', 'Chubby Lesbian'),
    ('chubby-mature', 'Chubby Mature'), ('chubby-milf', 'Chubby MILF'), ('chubby-redhead', 'Chubby Redhead'), ('chubby-wife', 'Chubby Wife'),
    ('close-up', 'Close-up'), ('clothed', 'Clothed'), ('colombian', 'Colombian'), ('compilation', 'Compilation'),
    ('cosplay', 'Cosplay'), ('cougar', 'Cougar'), ('cougar-anal', 'Cougar Anal'), ('couple', 'Couple'),
    ('creampie', 'Creampie'), ('creampie-compilation', 'Creampie Compilation'), ('creampie-gangbang', 'Creampie Gangbang'), ('cuckold', 'Cuckold'),
    ('cuckold-gangbang', 'Cuckold Gangbang'), ('cumshot', 'Cumshot'), ('cumshot-compilation', 'Cumshot Compilation'), ('curvy', 'Curvy'),
    ('curvy-anal', 'Curvy Anal'), ('curvy-blonde', 'Curvy Blonde'), ('curvy-latina', 'Curvy Latina'), ('curvy-lesbian', 'Curvy Lesbian'),
    ('curvy-mature', 'Curvy Mature'), ('curvy-milf', 'Curvy MILF'), ('curvy-redhead', 'Curvy Redhead'), ('curvy-wife', 'Curvy Wife'),
    ('cute', 'Cute'), ('cute-asian', 'Cute Asian'), ('cute-blonde', 'Cute Blonde'), ('cute-ebony', 'Cute Ebony'),
    ('cute-japanese', 'Cute Japanese'), ('cute-latina', 'Cute Latina'), ('cute-lesbian', 'Cute Lesbian'), ('cute-redhead', 'Cute Redhead'),
    ('czech', 'Czech'), ('czech-casting', 'Czech Casting'), ('czech-gangbang', 'Czech Gangbang'), ('czech-massage', 'Czech Massage'),
    ('deepthroat', 'Deepthroat'), ('dildo', 'Dildo'), ('doctor', 'Doctor'), ('doggystyle', 'Doggystyle'),
    ('doggystyle-anal', 'Doggystyle Anal'), ('doggystyle-compilation', 'Doggystyle Compilation'), ('doggystyle-creampie', 'Doggystyle Creampie'), ('double-penetration', 'Double Penetration'),
    ('dutch', 'Dutch'), ('ebony', 'Ebony'), ('ebony-creampie', 'Ebony Creampie'), ('ebony-doggystyle', 'Ebony Doggystyle'),
    ('ebony-facesitting', 'Ebony Facesitting'), ('ebony-femdom', 'Ebony Femdom'), ('ebony-gangbang', 'Ebony Gangbang'), ('ebony-lesbian', 'Ebony Lesbian'),
    ('ebony-milf', 'Ebony MILF'), ('facesitting', 'Facesitting'), ('facial', 'Facial'), ('facial-compilation', 'Facial Compilation'),
    ('facial-cumshot', 'Facial Cumshot'), ('fake-tits', 'Fake Tits'), ('fake-tits-anal', 'Fake Tits Anal'), ('fake-tits-latina', 'Fake Tits Latina'),
    ('femdom', 'Femdom'), ('femdom-blowjob', 'Femdom Blowjob'), ('femdom-bondage', 'Femdom Bondage'), ('femdom-facesitting', 'Femdom Facesitting'),
    ('femdom-fisting', 'Femdom Fisting'), ('femdom-strapon', 'Femdom Strapon'), ('femdom-whipped', 'Femdom Whipped'), ('ffm', 'FFM'),
    ('ffm-anal', 'FFM Anal'), ('ffm-blowjob', 'FFM Blowjob'), ('ffm-pov', 'FFM POV'), ('ffm-strapon', 'FFM Strapon'),
    ('ffm-threesome', 'FFM Threesome'), ('fingering', 'Fingering'), ('fishnet', 'Fishnet'), ('fisting', 'Fisting'),
    ('flexible', 'Flexible'), ('fmm', 'MMF'), ('fmm-threesome', 'MMF Threesome'), ('foot-fetish', 'Foot Fetish'),
    ('french', 'French'), ('french-granny', 'French Granny'), ('french-lesbian', 'French Lesbian'), ('french-mature', 'French Mature'),
    ('french-milf', 'French MILF'), ('gangbang', 'Gangbang'), ('german', 'German'), ('gilf', 'GILF'),
    ('glasses', 'Glasses'), ('gloryhole', 'Gloryhole'), ('granny', 'Granny'), ('granny-anal', 'Granny Anal'),
    ('granny-blowjob', 'Granny Blowjob'), ('granny-deepthroat', 'Granny Deepthroat'), ('granny-doggystyle', 'Granny Doggystyle'), ('granny-gangbang', 'Granny Gangbang'),
    ('group-sex', 'Group Sex'), ('gym', 'Gym'), ('hairy-pussy', 'Hairy Pussy'), ('handjob', 'Handjob'),
    ('handjob-cumshot', 'Handjob Cumshot'), ('hardcore', 'Hardcore'), ('hardcore-anal', 'Hardcore Anal'), ('hardcore-bdsm', 'Hardcore BDSM'),
    ('hardcore-compilation', 'Hardcore Compilation'), ('hardcore-gangbang', 'Hardcore Gangbang'), ('high-heels', 'High Heels'), ('homemade', 'Homemade'),
    ('homemade-anal', 'Homemade Anal'), ('homemade-bdsm', 'Homemade BDSM'), ('homemade-cougar', 'Homemade Cougar'), ('homemade-cuckold', 'Homemade Cuckold'),
    ('homemade-dildo', 'Homemade Dildo'), ('homemade-doggystyle', 'Homemade Doggystyle'), ('homemade-ffm', 'Homemade FFM'), ('homemade-fisting', 'Homemade Fisting'),
    ('homemade-gangbang', 'Homemade Gangbang'), ('homemade-mmf', 'Homemade MMF'), ('homemade-threesome', 'Homemade Threesome'), ('hospital', 'Hospital'),
    ('housewife', 'Housewife'), ('indian', 'Indian'), ('interracial', 'Interracial'), ('interracial-anal', 'Interracial Anal'),
    ('interracial-cuckold', 'Interracial Cuckold'), ('interracial-doggystyle', 'Interracial Doggystyle'), ('interracial-gangbang', 'Interracial Gangbang'), ('italian', 'Italian'),
    ('japan', 'Japanese'), ('japanese-blowjob', 'Japanese Blowjob'), ('japanese-facesitting', 'Japanese Facesitting'), ('japanese-gangbang', 'Japanese Gangbang'),
    ('japanese-lesbian', 'Japanese Lesbian'), ('japanese-massage', 'Japanese Massage'), ('japanese-mature', 'Japanese Mature'), ('japanese-milf', 'Japanese MILF'),
    ('japanese-wife', 'Japanese Wife'), ('jav', 'JAV'), ('joi', 'JOI'), ('kitchen', 'Kitchen'),
    ('korean', 'Korean'), ('latex', 'Latex'), ('latex-bondage', 'Latex Bondage'), ('latina-anal', 'Latina Anal'),
    ('latina-big-boobs', 'Latina Big Boobs'), ('latina-creampie', 'Latina Creampie'), ('latina-deepthroat', 'Latina Deepthroat'), ('latina-doggystyle', 'Latina Doggystyle'),
    ('latina-facesitting', 'Latina Facesitting'), ('latina-gangbang', 'Latina Gangbang'), ('latina-milf', 'Latina MILF'), ('latinas', 'Latina'),
    ('lesbi', 'Lesbian'), ('lesbian-anal', 'Lesbian Anal'), ('lesbian-bdsm', 'Lesbian BDSM'), ('lesbian-bondage', 'Lesbian Bondage'),
    ('lesbian-cougar', 'Lesbian Cougar'), ('lesbian-dildo', 'Lesbian Dildo'), ('lesbian-facesitting', 'Lesbian Facesitting'), ('lesbian-fingering', 'Lesbian Fingering'),
    ('lesbian-fisting', 'Lesbian Fisting'), ('lesbian-massage', 'Lesbian Massage'), ('lesbian-milf', 'Lesbian MILF'), ('lesbian-orgy', 'Lesbian Orgy'),
    ('lesbian-strapon', 'Lesbian Strapon'), ('lesbian-threesome', 'Lesbian Threesome'), ('lingerie', 'Lingerie'), ('maid', 'Maid'),
    ('massage', 'Massage'), ('masturbating', 'Masturbation'), ('mature', 'Mature'), ('mature-amateur', 'Mature Amateur'),
    ('mature-anal', 'Mature Anal'), ('mature-bbw', 'Mature BBW'), ('mature-big-boobs', 'Mature Big Boobs'), ('mature-blowjob', 'Mature Blowjob'),
    ('mature-casting', 'Mature Casting'), ('mature-creampie', 'Mature Creampie'), ('mature-cuckold', 'Mature Cuckold'), ('mature-deepthroat', 'Mature Deepthroat'),
    ('mature-doggystyle', 'Mature Doggystyle'), ('mature-fake-tits', 'Mature Fake Tits'), ('mature-femdom', 'Mature Femdom'), ('mature-ffm', 'Mature FFM'),
    ('mature-gangbang', 'Mature Gangbang'), ('mature-homemade', 'Mature Homemade'), ('mature-interracial', 'Mature Interracial'), ('mature-latina', 'Mature Latina'),
    ('mature-lesbians', 'Mature Lesbian'), ('mature-mmf', 'Mature MMF'), ('milf', 'MILF'), ('milf-anal', 'MILF Anal'),
    ('milf-big-boobs', 'MILF Big Boobs'), ('milf-blowjob', 'MILF Blowjob'), ('milf-bondage', 'MILF Bondage'), ('milf-casting', 'MILF Casting'),
    ('milf-cumshot', 'MILF Cumshot'), ('milf-deepthroat', 'MILF Deepthroat'), ('milf-dildo', 'MILF Dildo'), ('milf-doggystyle', 'MILF Doggystyle'),
    ('milf-facial', 'MILF Facial'), ('milf-fake-tits', 'MILF Fake Tits'), ('milf-ffm', 'MILF FFM'), ('milf-fisting', 'MILF Fisting'),
    ('milf-gangbang', 'MILF Gangbang'), ('milf-pov', 'MILF POV'), ('milf-solo', 'MILF Solo'), ('milf-threesome', 'MILF Threesome'),
    ('mmf-anal', 'MMF Anal'), ('natural-boobs', 'Natural Boobs'), ('nurse', 'Nurse'), ('nylon', 'Nylon'),
    ('office-sex', 'Office'), ('oiled', 'Oiled'), ('old-man', 'Old Man'), ('orgasm', 'Orgasm'),
    ('orgasm-compilation', 'Orgasm Compilation'), ('orgy', 'Orgy'), ('outdoor', 'Outdoor'), ('panties', 'Panties'),
    ('pantyhose', 'Pantyhose'), ('parody', 'Parody'), ('pawg', 'PAWG'), ('pawg-anal', 'PAWG Anal'),
    ('pawg-doggystyle', 'PAWG Doggystyle'), ('petite', 'Petite'), ('petite-asian', 'Petite Asian'), ('petite-brunette', 'Petite Brunette'),
    ('pissing', 'Pissing'), ('police', 'Police'), ('pov', 'POV'), ('pov-blowjob', 'POV Blowjob'),
    ('pov-creampie', 'POV Creampie'), ('pov-cumshot', 'POV Cumshot'), ('pov-deepthroat', 'POV Deepthroat'), ('pregnant', 'Pregnant'),
    ('prison', 'Prison'), ('professional-videos', 'Pornstars'), ('public', 'Public'), ('public-anal', 'Public Anal'),
    ('public-blowjob', 'Public Blowjob'), ('public-cumshot', 'Public Cumshot'), ('public-fingering', 'Public Fingering'), ('public-gangbang', 'Public Gangbang'),
    ('redhead', 'Redhead'), ('redhead-anal', 'Redhead Anal'), ('riding', 'Riding'), ('riding-dildo', 'Riding Dildo'),
    ('romantic', 'Romantic'), ('rough', 'Rough'), ('rough-anal', 'Rough Anal'), ('rough-deepthroat', 'Rough Deepthroat'),
    ('rough-doggystyle', 'Rough Doggystyle'), ('rough-gangbang', 'Rough Gangbang'), ('russian', 'Russian'), ('secretary', 'Secretary'),
    ('sensual', 'Sensual'), ('sex-toys', 'Sex Toys'), ('shaved-pussy', 'Shaved Pussy'), ('skinny', 'Skinny'),
    ('skinny-anal', 'Skinny Anal'), ('skinny-big-boobs', 'Skinny Big Boobs'), ('skinny-blonde', 'Skinny Blonde'), ('skinny-brunette', 'Skinny Brunette'),
    ('skinny-mature', 'Skinny Mature'), ('slave', 'Slave'), ('small-tits', 'Tiny Tits'), ('solo-fingering', 'Solo Fingering'),
    ('spanish', 'Spanish'), ('sport', 'Sport'), ('squirting', 'Squirting'), ('squirting-dildo', 'Squirting Dildo'),
    ('stockings', 'Stockings'), ('strapon', 'Strapon'), ('swallow', 'Swallow'), ('swingers', 'Swingers'),
    ('table', 'Table'), ('tease', 'Tease'), ('thai', 'Thai'), ('tied-up', 'Tied Up'),
    ('toilet', 'Toilet'), ('uniform', 'Uniform'), ('vibrator', 'Vibrator'), ('vintage', 'Vintage'),
    ('vintage-french', 'Vintage French'), ('webcam', 'Webcam'), ('whipped', 'Whipped'), ('wife', 'Wife'),
    ('wife-blowjob', 'Wife Blowjob'), ('wife-mmf', 'Wife MMF'), ('wife-threesome', 'Wife Threesome'), ('yoga', 'Yoga'),
]
CHANS = [
    ('21-naturals', '21 Naturals'), ('21-sextury', '21 Sextury'), ('247mg', '247MG'), ('3amxxx', '3AMXXX'),
    ('5kporn', '5KPORN'), ('a-girl-knows', 'A Girl Knows'), ('ad-4x', 'Ad 4X'), ('adult-member-zone', 'Adult Member Zone'),
    ('adult-time', 'Adult Time'), ('all-anal', 'All Anal'), ('amaraw', 'Amaraw'), ('anal-4k', 'Anal 4k'),
    ('anal-only', 'Anal Only'), ('anilos', 'Anilos'), ('av-69', 'AV 69'), ('aziani', 'Aziani'),
    ('baberotica', 'Baberotica'), ('babes', 'Babes'), ('bad-milfs', 'Bad MILFS'), ('baeb', 'BAEB'),
    ('bbc-pie', 'BBC Pie'), ('bellesa-films', 'Bellesa Films'), ('bemefi-com', 'Bemefi.com'), ('bffs', 'BFFS'),
    ('bitches-abroad', 'Bitches Abroad'), ('blackcockpassion', 'Blackcockpassion'), ('blacked', 'Blacked'), ('blacked-raw', 'Blacked Raw'),
    ('blow-pass', 'Blow Pass'), ('brazzers', 'Brazzers'), ('bums-bus', 'Bums Bus'), ('burning-angel', 'Burning Angel'),
    ('cannonprod-com', 'CannonProd.com'), ('casting-coach-x', 'Casting Coach X'), ('chicas-loca', 'Chicas Loca'), ('club-sweethearts', 'Club Sweethearts'),
    ('club-tug', 'Club Tug'), ('come-inside', 'Come Inside'), ('cum-4k', 'Cum 4K'), ('cum-louder', 'Cum Louder'),
    ('czech-av', 'Czech AV'), ('dagfs-network', 'DaGFs Network'), ('deep-lush', 'Deep Lush'), ('deeper', 'Deeper'),
    ('defloration-tv', 'Defloration TV'), ('deviant-hardcore', 'Deviant Hardcore'), ('devil-s-film', "Devil's Film"), ('dfxtra', 'DFXtra'),
    ('digital-playground', 'Digital Playground'), ('dirtyflix', 'DirtyFlix'), ('dog-fart-network', 'Dog Fart Network'), ('dogg-vision', 'Dogg Vision'),
    ('enjoyx', 'EnjoyX'), ('erito', 'ERITO'), ('evil-angel', 'Evil Angel'), ('exotic-4k', 'Exotic 4K'),
    ('exxxtra-small', 'Exxxtra Small'), ('fakehub', 'Fakehub'), ('fantasy-hd', 'Fantasy HD'), ('femjoy', 'FemJoy'),
    ('fetish-hits', 'Fetish Hits'), ('fetish-network', 'Fetish Network'), ('filf', 'FILF'), ('fullpornnetwork', 'FullPornNetwork'),
    ('fuxers-network', 'Fuxers Network'), ('girl-cum', 'Girl Cum'), ('gloryhole-secrets', 'Gloryhole Secrets'), ('gotfilled', 'GotFilled'),
    ('hardwerk-com', 'Hardwerk.com'), ('harmonyvision', 'HarmonyVision'), ('hitzefrei', 'Hitzefrei'), ('holed', 'HOLED'),
    ('homegrown', 'HomeGrown'), ('hotwifexxx', 'HotwifeXXX'), ('hussie-pass', 'Hussie Pass'), ('iluvmilfs', 'iluvmilfs'),
    ('inn-of-sin', 'Inn of Sin'), ('innocent-high', 'Innocent High'), ('inserted', 'Inserted'), ('italianshotclub', 'italianshotclub'),
    ('japan-hdv', 'Japan HDV'), ('jav-hub', 'JAV Hub'), ('jav-hd', 'JavHD'), ('joy-bear', 'Joy Bear'),
    ('karups-network', 'Karups Network'), ('kelly-madison', 'Kelly Madison'), ('lesbiantribe', 'Lesbiantribe'), ('lets-doe-it', 'Lets Doe It'),
    ('lezkiss', 'LezKiss'), ('lil-humpers', 'Lil Humpers'), ('look-at-her-now', 'Look At Her Now'), ('lovehomeporn', 'LoveHomePorn'),
    ('lubed', 'Lubed'), ('magmafilm', 'Magmafilm'), ('massage-creep', 'Massage Creep'), ('metart', 'MetArt'),
    ('mile-high-media', 'Mile High Media'), ('milfy', 'MILFY'), ('mofos', 'MOFOS'), ('mormon-girlz', 'Mormon Girlz'),
    ('my-dirty-hobby', 'My Dirty Hobby'), ('mylf', 'MYLF'), ('myslutwifegoesblack', 'Myslutwifegoesblack'), ('myveryfirsttime', 'MyVeryFirstTime'),
    ('nanny-spy', 'Nanny Spy'), ('naughty-america', 'Naughty America'), ('new-sensations', 'New Sensations'), ('nf-busty', 'NF Busty'),
    ('nubile-films', 'Nubile Films'), ('nubiles-porn', 'Nubiles Porn'), ('nympho', 'Nympho'), ('oblackgirls', 'oblackgirls'),
    ('oblowjobs', 'oblowjobs'), ('old-nanny', 'Old Nanny'), ('older-woman-fun', 'Older Woman Fun'), ('pascal-s-subsluts', "Pascal's Subsluts"),
    ('passion-hd', 'Passion-HD'), ('passionpov-com', 'Passionpov.com'), ('porn-cz', 'Porn CZ'), ('porn-fidelity', 'Porn Fidelity'),
    ('pornforce', 'PornForce'), ('pornlandvideos', 'Pornlandvideos'), ('pornpros', 'PornPros'), ('povd', 'POVD'),
    ('property-sex', 'Property Sex'), ('puba-the-pornstar-network', 'PUBA - The Pornstar Network'), ('puffy-network', 'Puffy Network'), ('pure-mature', 'Pure Mature'),
    ('purgatoryx', 'PurgatoryX'), ('real-ex-girlfriends', 'Real Ex Girlfriends'), ('realitykings', 'RealityKings'), ('relaxxxed', 'Relaxxxed'),
    ('ricky-s-room', "Ricky's Room"), ('rocco-siffredi', 'Rocco Siffredi'), ('sexy-momma', 'Sexy Momma'), ('sexyhub', 'Sexyhub'),
    ('she-will-cheat', 'She Will Cheat'), ('slayed', 'Slayed'), ('slutinspection', 'SlutInspection'), ('smut-puppet-network', 'Smut Puppet Network'),
    ('sologirlsmania', 'SoloGirlsMania'), ('spy-fam', 'Spy Fam'), ('squirted', 'Squirted'), ('stella-cardo', 'Stella Cardo'),
    ('stiffia', 'Stiffia'), ('swallowed', 'Swallowed'), ('swank-pass', 'Swank Pass'), ('teamskeet', 'TeamSkeet'),
    ('the-female-orgasm', 'The Female Orgasm'), ('the-white-boxxx', 'The White Boxxx'), ('tiny-4k', 'Tiny 4K'), ('tough-lovex', 'Tough LoveX'),
    ('true-amateurs', 'True Amateurs'), ('true-anal', 'True Anal'), ('tushy-raw', 'Tushy Raw'), ('twistys', 'Twistys'),
    ('upox', 'UPOX'), ('vip-4k', 'VIP 4K'), ('vip-members', 'VIP Members'), ('vipissy', 'VIPissy'),
    ('vixen', 'VIXEN'), ('vogov', 'VOGOV'), ('wankitnow', 'WankItNow'), ('white-ghetto', 'White Ghetto'),
    ('wicked', 'Wicked'), ('wtf-pass', 'WTF Pass'), ('x-empire', 'X Empire'), ('zero-tolerance', 'Zero Tolerance'),
]
SNAP_B64 = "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"

class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None
    def getName(self): return "HQporn"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))
    def manualVideoCheck(self): return False
    def getDependence(self): return []
    def localProxy(self, param): return None
    def action(self, action): return None
    def destroy(self): pass

    def _get(self, path, deadline=None):
        url = path if path.startswith("http") else self.host + path
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < 300: return hit[1]
        last = None
        for _ in range(2):
            if deadline and time.time() > deadline: break
            try:
                if requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=5)
                    if r.status_code != 200: raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        text = resp.read().decode("utf-8", "ignore")
                if "b-thumb-item" not in text and "<source src=" not in text:
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)  # 只缓存成功, 失败不缓存
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        for m in re.finditer(r'href="(/[^"]+_\d+\.html)"[^>]*?title="([^"]+)"(.*?)'
                             r'b-thumb-item__detail">(.*?)</div>', page, re.S):
            vid, mid, detail = m.group(1), m.group(3), m.group(4)
            if vid in seen: continue
            seen.add(vid)
            name = html.unescape(m.group(2)).strip()
            if not name or BAD.search(name): continue
            if any(BAD.search(s.replace("-", " "))
                   for s in re.findall(r'href="/hd/([^"/]+)/"', detail)):
                continue
            img = (re.search(r'data-src="([^"]+\.jpg)"', mid)
                   or re.search(r'srcset="([^"]+\.jpg)"', mid))
            if not img: continue
            dur = re.search(r'b-thumb-item__duration">\s*<span>([^<]+)<', mid)
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": img.group(1),
                        "vod_remarks": dur.group(1).strip() if dur else "HD"})
        return out

    def _classes(self):
        return ([{"type_id": k, "type_name": v} for k, v in BOARDS] +
                [{"type_id": "cat:" + k, "type_name": v} for k, v in CATS] +
                [{"type_id": "chan:" + k, "type_name": v} for k, v in CHANS])

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"list": []}
        return self._snap

    def homeContent(self, filter):
        snap = self._snapshot()
        def refresh():
            try: self._get("/fresh/")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": self._classes(), "filters": {}, "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/fresh/", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def _path(self, tid, pg):
        tid = str(tid)
        if tid == "trend": return "/" if pg == 1 else "/trend/%d/" % pg
        if tid == "fresh": return "/fresh/" if pg == 1 else "/fresh/%d/" % pg
        if tid == "best": return "/best/" if pg == 1 else "/best/%d/" % pg
        if tid == "fresh15":
            return "/fresh/15min/" if pg == 1 else "/fresh/15min/%d/" % pg
        if tid == "fresh30":
            return "/fresh/30min/" if pg == 1 else "/fresh/30min/%d/" % pg
        if tid.startswith("cat:"):
            base = "/hd/%s/" % urllib.parse.quote(tid[4:])
        elif tid.startswith("chan:"):
            base = "/channels/%s/" % urllib.parse.quote(tid[5:])
        else:
            base = "/fresh/"
        return base if pg == 1 else base + "%d/" % pg

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        try:
            lst = self._cards(self._get(self._path(tid, pg), time.time() + 12))[:60]
            if not lst: raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1,
                    "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _play_url(self, page):
        for src in re.findall(r'<source[^>]+src="([^"]+)"', page):
            u = html.unescape(src)
            if ".mp4" in u or ".m3u8" in u:
                return u
        return ""

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            page = self._get(vid, time.time() + 12)
            t = re.search(r"<title>\s*(.*?)\s*</title>", page, re.S)
            name = html.unescape(t.group(1)).strip() if t else str(vid)
            name = re.sub(r"\s*-\s*HQporn\.xxx\s*$", "", name, flags=re.I)
            pic = re.search(r'poster="([^"]+)"', page)
            play = self._play_url(page)
            q = re.search(r"_(\d{3,4})\.mp4", play)
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": pic.group(1) if pic else "",
                   "vod_remarks": (q.group(1) + "P") if q else "HD",
                   "vod_play_from": "HQporn",
                   "vod_play_url": "播放$" + str(vid),
                   "vod_content": name}
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""),
                               c["vod_id"]) for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "HQporn",
                              "vod_play_url": "重试$" + str(vid)}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            base = "/search/%s/" % urllib.parse.quote(str(key).strip())
            path = base if pg == 1 else base + "%d/" % pg
            lst = self._cards(self._get(path, time.time() + 12))[:60]
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e,
                              "vod_pic": ""}]}

    def playerContent(self, flag, id, vipFlags):
        try:
            # 直链签名有时效, 现取详情页不走缓存
            self._cache.pop(self.host + str(id), None)
            page = self._get(id, time.time() + 12)
            url = self._play_url(page)
            if not url: raise IOError("无播放地址")
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + str(id)}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + str(id),
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
