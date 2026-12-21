# S(@s_trader91) 유튜브: 영상 하나(vid)로 채널을 찾아 최근 N일 영상을 Gemini 로 자세히 봄 → out/s/{ID}/summary.md, stocks.json, meta.json
# 이미 한 영상(done/s/{ID}/stocks.json)은 건너뜀. 하루 한도(429 per day)면 멈추고 다음 실행 때 이어서.
import json, os, re, sys, time, datetime as dt
import xml.etree.ElementTree as ET
import requests
seed, days, done_dir, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
KEY = os.environ["GEMINI_API_KEY"]
H = {"User-Agent": "Mozilla/5.0", "Accept-Language": "ko-KR,ko;q=0.9"}
ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
os.makedirs(f"{out}/s", exist_ok=True)
o = requests.get("https://www.youtube.com/oembed", params={"url": f"https://www.youtube.com/watch?v={seed}", "format": "json"}, headers=H, timeout=30).json()
print("채널", o.get("author_name"), o.get("author_url"))
ch = os.environ.get("CH_ID", "")
if not ch:
    for url in (f"https://www.youtube.com/watch?v={seed}", o["author_url"]):
        t = requests.get(url, headers=H, timeout=30).text
        m = re.search(r'"(?:channelId|externalId)":"(UC[\w-]{22})"', t) or re.search(r'channel/(UC[\w-]{22})', t)
        if m:
            ch = m.group(1); break
print("채널 ID", ch)
r = requests.get("https://www.youtube.com/feeds/videos.xml", params={"channel_id": ch}, headers=H, timeout=30)
r.raise_for_status()
since = (dt.datetime.utcnow() - dt.timedelta(days=days)).strftime("%Y-%m-%d")
vids = []
for e in ET.fromstring(r.content).findall("a:entry", ns):
    vid = e.findtext("yt:videoId", "", ns); title = e.findtext("a:title", "", ns)
    link = e.find("a:link", ns).get("href", ""); pub = e.findtext("a:published", "", ns)
    vids.append(dict(id=vid, title=title, date=pub[:10], published=pub, shorts="/shorts/" in link))
if seed not in [v["id"] for v in vids]:                 # 라이브 다시보기는 RSS 에 안 나올 수 있음
    vids.append(dict(id=seed, title=os.environ.get("SEED_TITLE", "라이브"), date=dt.datetime.utcnow().strftime("%Y-%m-%d"), published=dt.datetime.utcnow().isoformat(), shorts=False))
json.dump(dict(channel=o.get("author_name"), url=o.get("author_url"), id=ch, videos=vids), open(f"{out}/s/channel.json", "w"), ensure_ascii=False, indent=1)
todo = [v for v in vids if v["date"] >= since and not os.path.exists(f"{done_dir}/s/{v['id']}/stocks.json")]
todo.sort(key=lambda v: (v["shorts"], v["published"]), reverse=False)
todo = [v for v in todo if not v["shorts"]] + [v for v in todo if v["shorts"]]
print("대상", [(v["date"], v["title"][:30], v["shorts"]) for v in todo])
PROMPT = """이 영상은 스레드 주식 계정 s_trader91(자칭 'S', 22만 주식채널) 운영자의 한국 주식 방송이다. 처음부터 끝까지 빠짐없이 보고 한국어 JSON 하나만 출력해.
{"summary_md": "마크다운. 1) 전체 요약 15줄 2) 시간 순서 정리 [분:초]: 화면에 띄운 종목·지수, 한 말, 판단 근거(차트 모양·이평선 몇 일선·시가·박스·고점·거래량·재료·섹터) 3) 관심종목을 고르는 법·넣고 빼는 기준에 대해 한 말 원문 그대로(시각) 4) 매매 원칙 원문 인용(시각) 5) 화면에 보인 키움 관심종목 창의 그룹 이름과 그 안 종목들(시각)",
 "stocks": [{"t":"분:초","name":"종목명(화면 글자 그대로)","code":"종목코드(보일 때만, 아니면 null)","sector":"그 종목을 묶은 섹터/테마(말하거나 화면 그룹 이름, 모르면 null)","said":"그때 한 말 원문 한 줄","label":"아래 중 하나: 내일볼종목, 아직살아있음, 괜찮다, 관심, 위험/조심, 빼라/죽었다, 상한가복기, 급등복기, 그냥언급","chart":"화면 차트에서 보이는 모양 한 줄(예: 20일선 위 정배열, 박스 상단 돌파, 시가 위 양봉, 장대양봉 뒤 눌림 등)"}],
 "watch_groups": [{"t":"분:초","group":"관심종목 창 그룹 이름","names":["종목",...]}]}
stocks 는 이름이 나오거나 화면에 차트를 띄운 종목 전부(같은 종목이 다른 시각에 다시 나오면 따로). 추측하지 말고 보이고 들리는 것만."""
for v in todo:
    body = {"contents": [{"parts": [{"file_data": {"file_uri": f"https://www.youtube.com/watch?v={v['id']}"}}, {"text": PROMPT}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 65000, "responseMimeType": "application/json"}}
    res = None
    for model in [m for _ in range(3) for m in ("gemini-3.8-flash", "gemini-flash-latest")] + ["gemini-flash-lite-latest"] * 3:
        try:
            rr = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={KEY}", json=body, timeout=1200)
        except requests.RequestException as ex:
            print(v["id"], model, "연결 오류", ex); time.sleep(60); continue
        print(v["id"], model, rr.status_code)
        if rr.ok:
            try:
                txt = "".join(p.get("text", "") for p in rr.json()["candidates"][0]["content"]["parts"])
                res = json.loads(txt); res["model"] = model; break
            except Exception as ex:
                print("응답 이상", ex, rr.text[:300])
        else:
            print(rr.text[:300])
            if rr.status_code == 429 and "per day" in rr.text.lower():
                if "lite" in model:
                    print("하루 한도 — 다음 실행 때 이어서"); sys.exit(0)
                continue                                  # 큰 모델 한도면 가벼운 모델로
        time.sleep(60)
    if not res:
        continue
    d = f"{out}/s/{v['id']}"; os.makedirs(d, exist_ok=True)
    json.dump(v, open(f"{d}/meta.json", "w"), ensure_ascii=False, indent=1)
    open(f"{d}/summary.md", "w").write(f"# {v['date']} {v['title']}\n\nhttps://youtu.be/{v['id']} · {res.get('model')}\n\n" + res.get("summary_md", ""))
    json.dump(dict(stocks=res.get("stocks", []), watch_groups=res.get("watch_groups", [])), open(f"{d}/stocks.json", "w"), ensure_ascii=False, indent=1)
    time.sleep(20)
