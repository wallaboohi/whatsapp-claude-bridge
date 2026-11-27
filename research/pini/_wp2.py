import sys,json,urllib.parse,urllib.request
UA={'User-Agent':'PiniResearch/1.0 (wallaboohi@gmail.com)'}
def txt(t,lang='en'):
    u=f'https://{lang}.wikipedia.org/w/api.php?'+urllib.parse.urlencode(dict(action='query',prop='extracts',explaintext=1,titles=t,format='json',redirects=1))
    r=json.load(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30))
    p=list(r['query']['pages'].values())[0]
    return p.get('extract','')
for t in sys.argv[1:]:
    try: s=txt(t)
    except Exception as e: s=''; print('ERR',t,e)
    open('src_wp/'+t.replace(' ','_').replace('/','_')+'.txt','w',encoding='utf-8').write(s); print(t,len(s))
