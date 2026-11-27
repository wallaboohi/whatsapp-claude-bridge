import sys,json,urllib.parse,urllib.request
UA={'User-Agent':'PiniResearch/1.0 (wallaboohi@gmail.com)'}
def txt(t,lang='en'):
    u=f'https://{lang}.wikipedia.org/w/api.php?'+urllib.parse.urlencode(dict(action='query',prop='extracts',explaintext=1,titles=t,format='json',redirects=1))
    r=json.load(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30))
    return list(r['query']['pages'].values())[0].get('extract','')
for t in sys.argv[1:]:
    s=txt(t); open('research/pini/_wp_'+t.replace(' ','_').replace('/','_')+'.txt','w',encoding='utf-8').write(s); print(t,len(s))
