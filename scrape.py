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

def hameretz():
    out=[]
    base='https://hameretz2.org/schedule/'
    seen=set()
    for a in soup(base).select('a[href*="/e/"]'):
        m=re.match(r'^(.*) · (\d{1,2})\.(\d{1,2})$',text(a))
        link=urljoin(base,a['href'])
        if not m or link in seen: continue
        seen.add(link)
        d=date_of(DATE.search(f'{m[2]}.{m[3]}'))
        if not d or not TODAY<=d<=END: continue
        show=doors=desc=''
        try:
            page=soup(link); t=text(page)
            x=re.search(r'ב(?:ינואר|פברואר|מרץ|אפריל|מאי|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר)\s*·\s*(\d{1,2}:\d\d)',t)
            y=re.search(r'(\d{1,2}:\d\d)\s*דלתות',t)
            show=x[1].replace(':','').zfill(4) if x else ''
            doors=y[1].replace(':','').zfill(4) if y else ''
            meta=page.find('meta',attrs={'name':'description'})
            desc=meta['content'].split('.')[0] if meta else ''
        except Exception as e: print('h page',link,e)
        title=m[1].replace('|','/').strip()
        cat='p' if 'מסיב' in desc else 'f' if 'הקרנ' in desc or 'סרט' in desc else 'm' if 'הופעה' in desc else guess(title,desc)
        out.append(f'{d:%Y%m%d}|{show}|h|{cat}|{title}|{link}||{doors}')
    return out

def teder():
    """The Teder list is drawn by JavaScript, so a real (headless) browser is needed."""
    from playwright.sync_api import sync_playwright
    base='https://www.teder.fm/home'
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(locale='he-IL')
        page.goto(base,wait_until='networkidle',timeout=60000)
        page.wait_for_timeout(4000)
        doc=BeautifulSoup(page.content(),'html.parser')
        browser.close()
    out={}
    for a in doc.select('a[href*="/events/"]'):
        c=card(a,'/events/',True)
        if c is None: continue
        t=text(c); m=DATE.search(t)
        d=date_of(m) if m else None
        if not d or not TODAY<=d<=END: continue
        title=a.find(['h1','h2','h3','h4'])
        title=text(title) if title else re.split(r'[-·]?\s*יום \S+',text(a))[0]
        title=title.strip(' -·').replace('|','/')
        if len(title)<2 or title=='פרטים נוספים': continue
        x=TIME.search(t); link=urljoin(base,a['href'])
        out[(d,link)]=f'{d:%Y%m%d}|{x[1].zfill(2)+x[2] if x else ""}|d|{guess(title,t)}|{title}|{link}|'
    return list(out.values())

def barby():
    """Barby's page loads its shows from an internal JSON address; read it through a real browser."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(locale='he-IL')
        with page.expect_response(lambda r:'/api/shows/find' in r.url,timeout=60000) as res:
            page.goto('https://barby.co.il/',wait_until='domcontentloaded',timeout=60000)
        shows=res.value.json()['returnShow']['show']
        browser.close()
    print('b received',len(shows),'items; without a date:',sum(not x.get('showDate') for x in shows))
    out=[]
    for x in shows:
        found=DATE.search(x.get('showDate') or '')
        d=date_of(found) if found else None
        if not d or not TODAY<=d<=END or not x.get('showId') or not x.get('showName'): continue
        m=TIME.search(x.get('showTime') or '')
        # The listed time is when the doors open; Barby states that shows start an hour later.
        doors=f'{int(m[1]):02d}{m[2]}' if m else ''
        show=f'{(int(m[1])+1)%24:02d}{m[2]}' if m else ''
        title=' '.join(x['showName'].split()).replace('|','/')
        out.append(f'{d:%Y%m%d}|{show}|b|{guess(title,"")}|{title}|https://barby.co.il/show/{x["showId"]}||{doors}')
    return out

def main():
    path='site/events.json'
    old=json.load(open(path,encoding='utf-8'))
    rows,stale=[],[]
    jobs={v:(lambda v=v,a=a: collect(v,*a)) for v,a in SITES.items()}
    jobs.update(h=hameretz,d=teder,b=barby)
    for v,job in jobs.items():
        try: new=job()
        except Exception as e:
            print(v,'ERROR',e); new=[]
        print(v,len(new),'events'); print(*new[:3],sep='\n')
        if not new:
            stale.append(v)
            new=[r for r in old['rows'] if r.split('|')[2]==v]
        rows+=new
    json.dump({'updated':f'{TODAY:%d.%m.%Y}','stale':stale,'rows':sorted(rows)},open(path,'w',encoding='utf-8'),ensure_ascii=False,indent=0)

if __name__=='__main__': main()
