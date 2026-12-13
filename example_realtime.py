"""토스증권 Open API — 실시간 웹소켓 구독 예제 (무료 오픈소스)

AsyncAPI 3.0 (info.version 1.2.3) 기준.
    엔드포인트  wss://openapi-ws.tossinvest.com/ws/v1
    인증        handshake 헤더  Authorization: Bearer {access_token}
    구독        JSON 배열 1개를 텍스트 프레임으로 전송 (선언형 full-replace)
                  [{"id": "<uuid>"},
                   {"type": "trade:us",     "codes": ["NVDA"]},
                   {"type": "orderbook:us", "codes": ["NVDA"]}]
    수신        {"type": "subscriptions"} | {"type": "message", "topic": "...", "data": {...}}
                | {"type": "error"} | "PONG"
    유지        60초마다 텍스트 "PING" (서버는 180초 무수신 시 연결 종료)
    한도        연결당 구독 100건, 선언 5회/초, 계정당 연결 2개

실행
    pip install websockets requests
    python example_realtime.py NVDA SOXL 005930

국장 종목은 6자리 코드(예: 005930)와 `trade:kr` 토픽을 씁니다.
"""

from __future__ import annotations

import asyncio
import json
import sys
import uuid

import websockets

from toss_api import TossClient, WS_URL

PING_SECONDS = 60


async def consume(symbols_us: list[str], symbols_kr: list[str]) -> None:
    client = TossClient()
    token = client.issue_token()

    # websockets 12~15 호환 (extra_headers → additional_headers 로 이름이 바뀌었다)
    try:
        ws = await websockets.connect(
            WS_URL,
            additional_headers={"Authorization": f"Bearer {token}"},
            ping_interval=None,
            max_size=2**22,
        )
    except TypeError:
        ws = await websockets.connect(
            WS_URL,
            extra_headers={"Authorization": f"Bearer {token}"},
            ping_interval=None,
            max_size=2**22,
        )

    subs: list[dict] = [{"id": str(uuid.uuid4())}]
    if symbols_us:
        subs.append({"type": "trade:us", "codes": [s.upper() for s in symbols_us]})
        subs.append({"type": "orderbook:us", "codes": [s.upper() for s in symbols_us]})
    if symbols_kr:
        subs.append({"type": "trade:kr", "codes": [s.upper() for s in symbols_kr]})
    if len(symbols_us) + len(symbols_kr) > 49:
        print("경고: 구독은 채널×종목으로 계산해 연결당 100건까지만 됩니다. 종목을 줄이세요.")

    await ws.send(json.dumps(subs, ensure_ascii=False))
    print(f"구독 선언: {len(subs) - 1}개 토픽")

    async def keepalive() -> None:
        while True:
            await asyncio.sleep(PING_SECONDS)
            await ws.send("PING")

    pinger = asyncio.create_task(keepalive())
    try:
        async for raw in ws:
            text = raw if isinstance(raw, str) else raw.decode("utf-8", "replace")
            if text.strip().upper() == "PONG":
                continue
            try:
                frame = json.loads(text)
            except ValueError:
                print("깨진 프레임:", text[:120])
                continue

            ftype = frame.get("type")
            if ftype == "subscriptions":
                print("구독 확정:", frame.get("subscribed"))
                if frame.get("rejected"):
                    print("거부됨:", frame.get("rejected"))
            elif ftype == "message":
                topic = frame.get("topic", "")
                data = frame.get("data") or {}
                price = data.get("lastPrice")
                if price is not None:
                    volume = data.get("volume") or data.get("tradeVolume") or ""
                    print(f"{topic:22s} last={price} vol={volume}")
                else:
                    print(f"{topic:22s} {json.dumps(data, ensure_ascii=False)[:160]}")
            elif ftype == "error":
                err = frame.get("error") or {}
                code = err.get("code") if isinstance(err, dict) else err
                print("오류 프레임:", code, err)
                if code == "auth-revoked":
                    print("토큰이 무효화되었습니다. 재실행하세요.")
                    break
            else:
                print("기타 프레임:", text[:200])
    finally:
        pinger.cancel()
        await ws.close()


def main() -> None:
    args = sys.argv[1:] or ["NVDA", "SOXL"]
    us = [a for a in args if not a.isdigit()]
    kr = [a for a in args if a.isdigit()]
    try:
        asyncio.run(consume(us, kr))
    except KeyboardInterrupt:
        print("\n종료")


if __name__ == "__main__":
    main()
