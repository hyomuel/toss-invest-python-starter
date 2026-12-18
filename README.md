# 토스증권 Open API 파이썬 스타터 (Free)

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e.svg)](LICENSE)
[![Toss Open API v1.2.32](https://img.shields.io/badge/Toss%20Open%20API-v1.2.32-0064FF)](https://developers.tossinvest.com/docs)
[![WebSocket AsyncAPI 3.0](https://img.shields.io/badge/WebSocket-AsyncAPI%203.0-7c5cff)](https://developers.tossinvest.com/docs)
[![DRY_RUN default](https://img.shields.io/badge/orders-DRY__RUN%20by%20default-orange)](toss_api.py)

토스증권이 공개한 **Open API** 를 파이썬으로 다루는 가장 작은 시작점입니다.
이 저장소의 코드 두 개(약 500줄)에 **토큰 발급 → 계좌 조회 → 현재가·호가 → 순수 현금 조회 → 매수 주문 → 서버 OCO 조건주문 → 실시간 웹소켓 구독** 이 모두 들어 있습니다.

- REST 기준: `openapi.tossinvest.com` **v1.2.32** (2026-12)
- 실시간 기준: AsyncAPI 3.0 **v1.2.3** — `wss://openapi-ws.tossinvest.com/ws/v1`
- 공식 문서: <https://developers.tossinvest.com/docs>

> ⚠️ 토스증권 Open API에는 **모의투자 환경이 없습니다.** 이 코드는 `dry_run=True` 가 기본이라 실수로 주문이 나가지 않습니다.
> 실주문은 `TossClient(dry_run=False)` 로 명시해야만 전송됩니다.

**한국어 가이드(웹소켓·OCO 실전 예제 포함)**: <https://hyomuel.com/blog/toss-invest-open-api-python-starter-guide>
**완성형 프로 스타터킷(국/미장 통합 봇 + 스크리너 + 백테스터 + 웹 대시보드, $19)**: <https://portnet.gumroad.com/l/toss-invest-python-starter>

### 이 저장소로 5분 안에 할 수 있는 것

- API 키를 넣고 `python toss_api.py` → 토큰 발급·계좌·현재가·가용현금까지 한 번에 점검
- `example_realtime.py NVDA SOXL` → 실시간 체결·호가 웹소켓 구독 (PING·백오프·재구독 포함)
- `place_oco()` → PC가 꺼져도 서버가 지켜주는 익절+손절 조건주문
- 모든 주문은 `dry_run=True` 가 기본이라, 코드를 읽는 동안 실수로 주문이 나가지 않습니다

> **Pro가 필요할 때**: 국장·미장을 한 프로세스로 자동 전환하고, 11,000+ 종목 스크리너·백테스터·웹 대시보드·킬스위치까지 필요하다면 [**Pro 스타터킷 ($19)**](https://portnet.gumroad.com/l/toss-invest-python-starter)을 보세요. 이 저장소(Free)는 그 핵심 API 레이어만 MIT로 공개한 버전입니다.

---

## 1. 파일

| 파일 | 내용 |
|---|---|
| `toss_api.py` | REST 미니 클라이언트 — 토큰·계좌·현재가·호가·가용현금·주문·OCO. 직접 실행하면 연결 점검 |
| `example_realtime.py` | 웹소켓 실시간 체결/호가 구독 예제 (PING·백오프·구독 ack 처리) |
| `.env.example` | 환경변수 템플릿 |

## 2. 준비 (한 번만)

### 2-1. 공인 IP 등록

토스증권 Open API는 **허용 IP** 를 등록해야 호출이 됩니다. 등록하지 않으면 REST는 `403 ip-not-allowed`, 웹소켓은 handshake `403` 으로 거절됩니다.

```bash
curl -s https://api.ipify.org     # 내 공인 IP
```

토스증권 WTS(PC 웹) → **설정 → Open API → 허용 IP 관리** 에 위 IP를 추가합니다.
(집·회사·클라우드에서 돌린다면 각각 등록하거나, 고정 IP 프록시를 쓰세요.)

### 2-2. API 키 발급

같은 화면에서 `client_id`(`tsck_live_...`)와 `client_secret`(`s_...`)을 발급합니다.
**복사 버튼**으로 복사하세요. 키는 채팅·깃허브·스크린샷에 절대 올리지 마세요.

### 2-3. 설치

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env    # Windows: copy .env.example .env
# .env 에 TOSS_CLIENT_ID / TOSS_CLIENT_SECRET 입력
```

## 3. 실행 화면 (연결 점검)

```bash
python toss_api.py
```

키와 허용 IP가 맞으면 아래처럼 한 번에 출력됩니다.

```text
1) 토큰 발급 ...
   OK
2) 계좌 ...
   accountSeq=1 type=BROKERAGE
3) 현재가 ...
   NVDA: 182.43 USD
   SOXL: 28.11 USD
4) 가용 현금 ...
   USD 22.74
   KRW 28989
DRY_RUN=True 이므로 주문은 나가지 않았습니다.
```

## 4. 코드로 쓰기

### 4-1. 토큰과 현재가

```python
from toss_api import TossClient

client = TossClient()              # 환경변수에서 키를 읽는다
client.issue_token()               # 하루 유효, 만료 5분 전 자동 갱신

price = client.get_price("NVDA")
print(price["lastPrice"], price["currency"])
```

### 4-2. 계좌와 순수 현금

```python
accounts = client.get_accounts()   # accountSeq, accountType(BROKERAGE 등)
usd = client.get_buying_power("USD")   # cashBuyingPower — 미수·신용 제외 순수 현금
krw = client.get_buying_power("KRW")
```

`buyingPower` 가 아니라 **`cashBuyingPower`** 를 쓰는 것이 핵심입니다. 스펙 설명 그대로 "현금 기반 매수 가능 금액(미수 미발생 기준)"이라, 미수·신용·통합증거금이 섞이지 않습니다.

### 4-3. 주문 (있으면 실제로 나갑니다)

```python
# 시장가 매수 1주 — dry_run=False 일 때만 전송
client.dry_run = False
client.place_order("NVDA", "BUY", 1, order_type="MARKET")

# 지정가 매수
client.place_order("NVDA", "BUY", 1, order_type="LIMIT", price="180.00")
```

> 주문에는 `clientOrderId` 가 붙습니다. 같은 값으로 다시 보내면 중복 주문이 되지 않습니다(멱등).
> 이 예제는 호출마다 새 값을 만들지만, 실전 코드에서는 주문 단위로 고정해 재시도에 대비하세요.

### 4-4. 서버 OCO (익절 + 손절)

토스증권의 조건주문은 **서버가 감시**하므로 PC가 꺼져도 동작합니다.

```python
client.place_oco(
    symbol="NVDA",
    quantity=1,
    take_profit_price="185.00",   # first: 익절 감시가
    stop_loss_price="178.00",     # second: 손절 감시가
)
```

지켜야 하는 규칙(스펙 v1.2.32):

- `first`·`second` **모두 SELL**
- `first` 감시가(익절) **>** 현재가 **>** `second` 감시가(손절)
- `orderType` 은 **LIMIT 만** (시장가 불가)
- `expireDate` 는 오늘부터 **1년 이내**, KST 기준 `yyyy-mm-dd`
- 손절은 감시가에 닿으면 **지정가 주문**이 나가므로, 체결을 위해 주문가를 0.2% 정도 불리하게 지정
- **소수점 수량은 OCO 불가** (지정가만 지원) → 소수점 포지션은 소프트웨어 손절로 감시

## 5. 실시간 웹소켓

```bash
python example_realtime.py NVDA SOXL      # 미장
python example_realtime.py 005930 000660  # 국장(6자리 코드)
```

프로토콜 요약:

```jsonc
// 1) handshake
//    Authorization: Bearer {access_token}
// 2) 구독 (텍스트 프레임 1개, 선언형 full-replace)
[{"id": "5c1f..."},
 {"type": "trade:us",     "codes": ["NVDA"]},
 {"type": "orderbook:us", "codes": ["NVDA"]},
 {"type": "personal:order", "codes": ["1"]}]
// 3) 수신
{"type": "subscriptions", "subscribed": ["trade:us:NVDA"], "rejected": []}
{"type": "message", "topic": "trade:us:NVDA", "data": {"lastPrice": "182.43", ...}}
{"type": "error", "error": {"code": "auth-revoked"}}
```

- **60초마다 `PING`** 을 보내야 합니다. 서버는 180초 무수신이면 연결을 끊습니다.
- **연결당 구독 100건** (채널 × 종목으로 계산), 선언은 **초당 5회** 까지.
- 끊기면 **지수 백오프**로 재연결하고 구독을 **다시 선언**해야 합니다.
- 실시간 체결은 **LOSSY**(중간 프레임 유실 가능)이고 누적 거래량을 주지 않습니다. 거래량·VWAP·ATR은 REST 1분봉으로 계산하세요.

## 6. 자주 만나는 오류

| 증상 | 원인 | 해결 |
|---|---|---|
| `403 ip-not-allowed` / WS handshake `403` | 허용 IP 미등록·변경 | 현재 공인 IP를 WTS에 다시 등록 |
| `401 invalid_client` | 키 오입력(앞뒤 공백) | 복사 버튼으로 다시 |
| `401 token-revoked` | 다른 프로세스가 새 토큰 발급 | 토큰은 계정당 1개 — 한 프로세스만 돌리기 |
| `429 rate-limited` | 호출 한도 초과 | `Retry-After` 대기, 요청 묶기 |
| `400 invalid tick` | 호가 단위 불일치(국장) | KRX 호가표로 가격 반올림 |
| `422 order-hours-closed` | 주문 가능 시간 아님 | 장 시간 확인 |
| `422 insufficient-buying-power` | 순수 현금 부족 | `cashBuyingPower` 확인 |
| WS `too-many-topics` | 구독 100건 초과 | 종목 줄이기 |
| WS 연결이 30초쯤 뒤 끊김 | PING 미전송 | 60초 PING 구현 |

## 7. 무료 버전과 프로 버전

| | Free (이 저장소) | [Pro 스타터킷 ($19)](https://portnet.gumroad.com/l/toss-invest-python-starter) |
|---|---|---|
| 토큰·계좌·현재가·주문·OCO | ✅ | ✅ |
| 실시간 웹소켓 구독 예제 | ✅ | ✅ (재연결·구독 100건 자동 절단·REST 폴백·주문 이벤트 동기화) |
| 국장·미장 통합 실행 엔진 | — | ✅ `MARKET=auto` 자동 세션 전환 |
| 전 종목 + 현금 맞춤 스크리너 | — | ✅ 11,000+ 종목 → 살 수 있는 단타 후보 |
| 백테스터(수수료·세금·슬리피지) | — | ✅ |
| 리스크(서킷브레이커·트레일링·본절·레짐·MTF) | — | ✅ |
| 웹 대시보드 + 킬스위치 | — | ✅ `127.0.0.1:8765` |
| 매매일지(SQLite) | — | ✅ |
| 원클릭 윈도우 배치 | — | ✅ 9개 |
| 오프라인 단위 테스트 | — | ✅ 172개 |
| 매뉴얼 | 이 README | 661줄 (설정 100여 항목·FAQ·보안 체크리스트) |
| 라이선스 | MIT | 상용(1인, 재판매 금지) · 12개월 지원 |

## 8. 라이선스 · 면책

- 이 저장소 코드: **MIT** (`LICENSE`).
- 토스증권과 제휴·보증 관계가 없는 **비공식** 오픈소스입니다. "Toss", "토스증권"은 각 소유자의 상표입니다.
- API 이용 조건(허용 IP, 호출 한도, 자동매매 관련 약관, 시세 데이터 사용 범위)은 **사용자가 직접 확인·준수**해야 합니다.
- 이 코드는 투자 자문이 아닙니다. 주식 거래에는 원금 손실 위험이 있고, 모든 매매 판단과 결과는 본인에게 있습니다.
