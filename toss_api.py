"""토스증권 Open API — 파이썬 미니 클라이언트 (무료 오픈소스 버전)

REST v1.2.32 기준. 이 파일 하나로 아래를 할 수 있습니다.
    1) OAuth2 client_credentials 토큰 발급
    2) 계좌 목록 / 계좌 선택
    3) 현재가 + 호가 조회
    4) 현금 매수 가능 금액(순수 현금) 조회
    5) 시장가·지정가 매수/매도 주문 (DRY_RUN 기본)
    6) 서버 OCO 조건주문(익절 + 손절) 등록·조회·취소

주의
    - 주문은 실제 계좌로 나갑니다. DRY_RUN=True 가 기본이고, 실제 전송은
      client.dry_run = False 로 바꿔야 합니다.
    - WTS(토스증권 PC 웹) > 설정 > Open API 에서 키를 발급하고
      **허용 IP** 에 이 코드를 돌리는 PC의 공인 IP 를 등록해야 합니다.
    - 토스증권 Open API 에는 모의투자 환경이 없습니다.

사용 예
    export TOSS_CLIENT_ID=tsck_live_...
    export TOSS_CLIENT_SECRET=s_...
    python toss_api.py            # 연결 점검 + 현재가 출력 (주문 없음)

라이선스: MIT (이 파일). 상용 완성판은 https://portnet.gumroad.com/l/toss-invest-python-starter
"""

from __future__ import annotations

import json
import os
import time
from decimal import Decimal
from typing import Any

import requests

BASE_URL = "https://openapi.tossinvest.com"
WS_URL = "wss://openapi-ws.tossinvest.com/ws/v1"


class TossAPIError(RuntimeError):
    def __init__(self, status: int, code: str, payload: Any = None):
        self.status = status
        self.code = code
        self.payload = payload
        super().__init__(f"[{status}] {code}: {payload}")


class TossClient:
    """토스증권 Open API 최소 클라이언트."""

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        account_seq: int | None = None,
        dry_run: bool = True,
        timeout: float = 15.0,
    ):
        self.client_id = client_id or os.environ.get("TOSS_CLIENT_ID", "")
        self.client_secret = client_secret or os.environ.get("TOSS_CLIENT_SECRET", "")
        if not self.client_id or not self.client_secret:
            raise SystemExit("TOSS_CLIENT_ID / TOSS_CLIENT_SECRET 환경변수를 설정하세요.")
        env_seq = os.environ.get("TOSS_ACCOUNT_SEQ")
        self.account_seq = account_seq or (int(env_seq) if env_seq else None)
        self.dry_run = dry_run
        self.timeout = timeout
        self.session = requests.Session()
        self._token: str | None = None
        self._token_expires_at = 0.0

    # ------------------------------------------------------------------ auth
    def issue_token(self) -> str:
        """POST /oauth2/token (form-urlencoded). 토큰은 하루 유효하며 계정당 1개만 살아 있습니다."""
        resp = self.session.post(
            BASE_URL + "/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=self.timeout,
        )
        if resp.status_code != 200:
            raise TossAPIError(resp.status_code, "token-error", resp.text[:400])
        body = resp.json()
        self._token = body["access_token"]
        # 만료 5분 전에 미리 갱신한다.
        self._token_expires_at = time.time() + int(body.get("expires_in") or 86400) - 300
        return self._token

    def _auth_header(self) -> dict[str, str]:
        if not self._token or time.time() >= self._token_expires_at:
            self.issue_token()
        return {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}

    # --------------------------------------------------------------- request
    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json_body: dict | None = None,
        use_account: bool = False,
    ) -> Any:
        """성공 응답의 result 를 돌려준다. 401 은 토큰을 새로 받아 1회 재시도."""
        for attempt in (1, 2):
            headers = self._auth_header()
            if use_account:
                headers["X-Tossinvest-Account"] = str(self._ensure_account())
            resp = self.session.request(
                method, BASE_URL + path,
                params=params, json=json_body, headers=headers, timeout=self.timeout,
            )
            if resp.status_code == 401 and attempt == 1:
                self._token = None
                continue
            if resp.status_code == 429:
                # 레이트리밋: Retry-After 를 존중한다.
                wait = float(resp.headers.get("Retry-After") or 1)
                time.sleep(min(wait, 10))
                if attempt == 1:
                    continue
            if resp.status_code >= 400:
                try:
                    payload = resp.json()
                except ValueError:
                    payload = resp.text[:400]
                raise TossAPIError(resp.status_code, _error_code(payload), payload)
            body = resp.json()
            return body.get("result", body)
        raise TossAPIError(429, "rate-limited", "재시도 후에도 제한에 걸렸습니다.")

    def _ensure_account(self) -> int:
        if self.account_seq:
            return self.account_seq
        accounts = self.get_accounts()
        brokerage = [a for a in accounts if a.get("accountType") == "BROKERAGE"] or accounts
        if not brokerage:
            raise TossAPIError(404, "no-account", accounts)
        self.account_seq = int(brokerage[0]["accountSeq"])
        return self.account_seq

    # ---------------------------------------------------------------- market
    def get_accounts(self) -> list[dict]:
        """GET /api/v1/accounts"""
        return self._request("GET", "/api/v1/accounts") or []

    def get_price(self, symbol: str) -> dict:
        """GET /api/v1/prices — 현재가(lastPrice), 통화, 거래량 등."""
        result = self._request("GET", "/api/v1/prices", params={"symbols": symbol})
        items = result if isinstance(result, list) else result.get("prices", [])
        if not items:
            raise TossAPIError(404, "price-not-found", symbol)
        item = items[0]
        return item.get("price", item)

    def get_orderbook(self, market: str, symbol: str) -> dict:
        """GET /api/v1/orderbook — 시장은 US / KR."""
        return self._request("GET", "/api/v1/orderbook",
                             params={"market": market.upper(), "symbol": symbol.upper()})

    def get_buying_power(self, currency: str = "USD") -> Decimal:
        """GET /api/v1/buying-power — 순수 현금으로 매수 가능한 금액(cashBuyingPower)."""
        result = self._request(
            "GET", "/api/v1/buying-power",
            params={"currency": currency.upper()}, use_account=True,
        )
        for key in ("cashBuyingPower", "buyingPower", "availableCash"):
            if isinstance(result, dict) and result.get(key) is not None:
                return Decimal(str(result[key]))
        return Decimal("0")

    def get_holdings(self, market: str = "US") -> list[dict]:
        """GET /api/v1/holdings"""
        result = self._request("GET", "/api/v1/holdings",
                               params={"market": market.upper()}, use_account=True)
        return result.get("holdings", []) if isinstance(result, dict) else (result or [])

    # ---------------------------------------------------------------- orders
    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: str | int,
        *,
        order_type: str = "MARKET",
        price: str | float | None = None,
        time_in_force: str = "DAY",
    ) -> dict:
        """POST /api/v1/orders — 시장가/지정가 매수·매도."""
        side = side.upper()
        order_type = order_type.upper()
        body: dict[str, Any] = {
            "symbol": symbol.upper(),
            "side": side,
            "orderType": order_type,
            "quantity": str(quantity),
            "timeInForce": time_in_force,
            "clientOrderId": f"oss-{int(time.time() * 1000)}",
        }
        if order_type == "LIMIT":
            if price is None:
                raise ValueError("지정가 주문에는 price 가 필요합니다.")
            body["price"] = str(price)
        if self.dry_run:
            print(f"[DRY_RUN] 주문 전송 안 함: {json.dumps(body, ensure_ascii=False)}")
            return {"dryRun": True, "request": body}
        return self._request("POST", "/api/v1/orders", json_body=body, use_account=True)

    def place_oco(
        self,
        symbol: str,
        quantity: str | int,
        take_profit_price: str | float,
        stop_loss_price: str | float,
        *,
        expire_date: str | None = None,
    ) -> dict:
        """POST /api/v1/conditional-orders — 서버 OCO(익절 지정가 + 손절).

        공식 규칙
            - first / second 모두 SELL
            - first 감시가(익절) > 현재가 > second 감시가(손절)
            - orderType 은 LIMIT 만
            - expireDate 는 오늘부터 1년 이내 (KST 기준 yyyy-mm-dd)
        """
        current = Decimal(str(self.get_price(symbol)["lastPrice"]))
        tp = Decimal(str(take_profit_price))
        sl = Decimal(str(stop_loss_price))
        if not (sl < current < tp):
            raise ValueError(f"OCO 조건 위반: 손절({sl}) < 현재가({current}) < 익절({tp})")
        if expire_date is None:
            expire_date = time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400))
        # 손절은 감시가에 닿으면 지정가 주문이 나가므로 체결을 위해 0.2% 불리하게 지정한다.
        sl_order = (sl * Decimal("0.998")).quantize(Decimal("0.01"))
        body = {
            "symbol": symbol.upper(),
            "type": "OCO",
            "quantity": str(quantity),
            "orderType": "LIMIT",
            "clientOrderId": f"oco-{int(time.time() * 1000)}",
            "expireDate": expire_date,
            "first": {"orderSide": "SELL", "triggerPrice": str(tp), "orderPrice": str(tp)},
            "second": {"orderSide": "SELL", "triggerPrice": str(sl), "orderPrice": str(sl_order)},
        }
        if self.dry_run:
            print(f"[DRY_RUN] 조건주문 전송 안 함: {json.dumps(body, ensure_ascii=False)}")
            return {"dryRun": True, "request": body}
        return self._request("POST", "/api/v1/conditional-orders", json_body=body, use_account=True)

    def list_conditional_orders(self, status: str = "OPEN") -> list[dict]:
        result = self._request("GET", "/api/v1/conditional-orders",
                               params={"status": status.upper()}, use_account=True)
        return result.get("conditionalOrders", []) if isinstance(result, dict) else []

    def cancel_conditional_order(self, conditional_order_id: str) -> dict:
        return self._request("DELETE", f"/api/v1/conditional-orders/{conditional_order_id}",
                             use_account=True)


def _error_code(payload: Any) -> str:
    if isinstance(payload, dict):
        for key in ("code", "error", "errorCode"):
            if payload.get(key):
                return str(payload[key])
    return "api-error"


def _main() -> None:
    client = TossClient()
    print("1) 토큰 발급 ...")
    client.issue_token()
    print("   OK")
    print("2) 계좌 ...")
    accounts = client.get_accounts()
    for acc in accounts:
        print(f"   accountSeq={acc.get('accountSeq')} type={acc.get('accountType')}")
    print("3) 현재가 ...")
    for symbol in ("NVDA", "SOXL"):
        try:
            price = client.get_price(symbol)
            print(f"   {symbol}: {price.get('lastPrice')} {price.get('currency', '')}")
        except TossAPIError as exc:
            print(f"   {symbol}: 조회 실패 {exc}")
    print("4) 가용 현금 ...")
    print(f"   USD {client.get_buying_power('USD')}")
    try:
        print(f"   KRW {client.get_buying_power('KRW')}")
    except TossAPIError as exc:
        print(f"   KRW 조회 실패 {exc}")
    print("\nDRY_RUN=True 이므로 주문은 나가지 않았습니다.")


if __name__ == "__main__":
    _main()
