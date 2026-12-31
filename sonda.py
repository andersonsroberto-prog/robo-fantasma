import json, urllib.request, datetime
for cod in ("AAPL","JPM","NKE","MMM","OUST"):
    for ev in ("earn","div%7Csplit%7Cearn"):
        u=f"https://query1.finance.yahoo.com/v8/finance/chart/{cod}?period1=1575158400&period2=1767139200&interval=1d&events={ev}"
        try:
            r=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=30))["chart"]["result"][0]
            e=r.get("events",{})
            print(cod,ev,{k:len(v) for k,v in e.items()}, json.dumps(e.get("earnings",e.get("earn",{})))[:1500])
        except Exception as x: print(cod,ev,str(x)[:200])
