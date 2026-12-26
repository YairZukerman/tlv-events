import json,re,datetime as dt
from zoneinfo import ZoneInfo
from urllib.parse import urljoin,unquote
import requests
from bs4 import BeautifulSoup

TODAY=dt.datetime.now(ZoneInfo('Asia/Jerusalem')).date()
END=TODAY+dt.timedelta(days=31)
HEAD={'User-Agent':'Mozilla/5.0 (compatible; tlv-events/1.0)'}
DATE=re.compile(r'(?<!\d)(\d{1,2})[./-](\d{1,2})(?:[./-](\d{4}|\d{2}))?(?!\d)')
TIME=re.compile(r'(?<!\d)([01]?\d|2[0-3]):([0-5]\d)')

def soup(url):
    r=requests.get(url,headers=HEAD,timeout=30); r.raise_for_status()
    r.encoding='utf-8'; return BeautifulSoup(r.text,'html.parser')

def text(n): return ' '.join(n.get_text(' ',strip=True).split())

def date_of(m):
    d,mo,y=int(m[1]),int(m[2]),m[3]
    try:
        if y: return dt.date(int(y)+(2000 if len(y)==2 else 0),mo,d)
        x=dt.date(TODAY.year,mo,d)
        return x if x>=TODAY-dt.timedelta(30) else x.replace(year=x.year+1)
    except ValueError: return None

def card(a,marker,need_time=False):
    """Smallest block around the link that holds a date (and a time, if needed), for one event only."""
    n,fallback=a,None
    for _ in range(9):
        if n is None: break
        links={unquote(x['href']) for x in n.select(f'a[href*="{marker}"]')}
        if len(links)>1: break
        t=text(n)
        if DATE.search(t):
            fallback=fallback if fallback is not None else n
            if not need_time or TIME.search(t): return n
        n=n.parent
    return fallback

def full_title(link,short):
    """The Levontin listing cuts long names, so read the name from the event page."""
    try:
        page=soup(link)
        h=page.find('meta',property='og:title')
        t=h['content'] if h else text(page.find('h1') or page.title)
        return re.split(r'\s+[–-]\s+(?:Levontin|לבונטין|מועדון)',t)[0].replace('|','/').strip() or short
    except Exception as e:
        print('title',link,e); return short

def collect(venue,url,marker,cat):
    out={}
    for a in soup(url).select(f'a[href*="{marker}"]'):
        c=card(a,marker,venue=='l')
        if c is None: continue
        t=text(c); link=urljoin(url,a['href'])
        title=a.get('title') or text(a.find(['h2','h3','h4','strong']) or a)
        title=DATE.split(title)[0]
        title=re.split(r' (?:הופעות|מסיבות|סטנד-אפ|הרצאות|פודקאסטים לייב) ',title)[0]
        title=re.sub(r'\s*(יום \S+?)?\s*,?\s*$','',title).replace('|','/').strip()
        if len(title)<2 or title.startswith('http') or title=='כרטיסים': continue
        times=sorted({f'{int(h):02d}{m}' for h,m in TIME.findall(t)})[:2]
        if venue=='l': times=times[-1:]
        sold='1' if re.search(r'sold ?out|אזל',str(c),re.I) else ''
        found=list(DATE.finditer(t))
        if venue=='l': found=found[-1:]
        elif venue!='t': found=found[:1]
        for m in found:
            d=date_of(m)
            if d and TODAY<=d<=END:
                key=(d,link)
                if key in out and out[key].split('|')[3]!='m' and cat(title,t)=='m': continue
                out[key]=f'{d:%Y%m%d}|{",".join(times)}|{venue}|{cat(title,t)}|{title}|{link}|{sold}'
    if venue=='l':
        names={}
        for k,row in out.items():
            f=row.split('|'); link=f[5]
            if link not in names: names[link]=full_title(link,f[4])
            f[4]=names[link]; out[k]='|'.join(f)
    if venue=='r':
        try:
            films={urljoin(url,a['href']) for a in soup(url+'movies/').select('a[href*="/product/"]')}
            for k,row in out.items():
                f=row.split('|')
                if f[5] in films: f[3]='f'; out[k]='|'.join(f)
        except Exception as e: print('movies',e)
    return list(out.values())

def guess(title,t):
    s=title+' '+t
    for words,c in [(('סטנדאפ','סטנד אפ','סטנד-אפ'),'s'),(('מסיבת','מסיבות','PARTY'),'p'),(('ילדים',),'k'),(('הרצאה','הרצאות'),'a'),(('מחזה','מחזמר','קומדיה','תיאטרון','מחול'),'h')]:
        if any(w in s for w in words): return c
    return 'm'

SITES={
 'l':('https://levontin7.com/','/events/',lambda a,b:'m'),
 'o':('https://ozentelaviv.com/','/event/',guess),
 'r':('https://radical.org.il/calendar/','/product/',lambda a,b:'m' if 'מרתף' in a else 'a'),
 'z':('https://www.tzavta.co.il/shows','/event/',guess),
 't':('https://www.hatarbut.co.il/events/category/%D7%94%D7%95%D7%A4%D7%A2%D7%95%D7%AA-%D7%95%D7%9E%D7%95%D7%96%D7%99%D7%A7%D7%94/','/events/event/',guess),
}

def main():
    path='site/events.json'
    old=json.load(open(path,encoding='utf-8'))
    rows,stale=[],[]
    for v,(url,marker,cat) in SITES.items():
        try: new=collect(v,url,marker,cat)
        except Exception as e:
            print(v,'ERROR',e); new=[]
        print(v,len(new),'events'); print(*new[:3],sep='\n')
        if not new:
            stale.append(v)
            new=[r for r in old['rows'] if r.split('|')[2]==v]
        rows+=new
    json.dump({'updated':f'{TODAY:%d.%m.%Y}','stale':stale,'rows':sorted(rows)},open(path,'w',encoding='utf-8'),ensure_ascii=False,indent=0)

if __name__=='__main__': main()
