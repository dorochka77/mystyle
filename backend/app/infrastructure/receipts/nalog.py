"""Unofficial lknpd.nalog.ru client. Endpoints and fields follow public client sources only."""

import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.application.receipts.ports import (
    AmbiguousSubmission,
    AuthExpired,
    IncomeCandidate,
    NalogRequestError,
    RegisteredIncome,
    Repository,
)
from app.domain.receipts.entities import NalogSession
from app.infrastructure.receipts.crypto import seal, session_key, unseal

API = "https://lknpd.nalog.ru/api/v1"
MOSCOW = ZoneInfo("Europe/Moscow")
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
SOURCE_TYPE = "WEB"
APP_VERSION = "1.0.0"
CANCEL_REFUND = "Возврат средств"
SESSION_KEY = "default"


def new_device_id() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(21))


def format_time(value: datetime) -> str:
    moment = value.astimezone(MOSCOW)
    stamp = moment.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]
    offset = moment.strftime("%z")
    return f"{stamp}{offset[:3]}:{offset[3:]}"


def rubles(kopecks: int) -> str:
    return f"{(Decimal(kopecks) / 100).quantize(Decimal('0.01')):.2f}"


def receipt_print_url(inn: str, receipt_uuid: str) -> str:
    return f"{API}/receipt/{inn}/{receipt_uuid}/print"


class NalogClient:
    def __init__(
        self,
        *,
        inn: str | None,
        password: str | None,
        secret: str,
        store: Repository,
        transport: httpx.BaseTransport | None = None,
        now: Any | None = None,
    ) -> None:
        self._inn = (inn or "").strip()
        self._password = password or ""
        self._key = session_key(secret)
        self._store = store
        self._transport = transport
        self._now = now or (lambda: datetime.now(UTC))

    def _device(self, device_id: str) -> dict[str, object]:
        return {
            "sourceDeviceId": device_id,
            "sourceType": SOURCE_TYPE,
            "appVersion": APP_VERSION,
            "metaDetails": {"userAgent": USER_AGENT},
        }

    def _headers(self, token: str | None = None) -> dict[str, str]:
        headers = {
            "accept": "application/json, text/plain, */*",
            "accept-language": "ru-RU,ru;q=0.9",
            "content-type": "application/json",
        }
        if token:
            headers["authorization"] = f"Bearer {token}"
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, object] | None = None,
        params: dict[str, str] | None = None,
        token: str | None = None,
        ambiguous_on_network: bool = False,
    ) -> tuple[int, dict[str, object] | list[object] | None]:
        try:
            with httpx.Client(
                base_url=API + "/",
                transport=self._transport,
                timeout=20,
                follow_redirects=False,
                headers={"user-agent": USER_AGENT},
            ) as client:
                response = client.request(
                    method,
                    path.lstrip("/"),
                    json=body,
                    params=params,
                    headers=self._headers(token),
                )
                status = response.status_code
                try:
                    payload: dict[str, object] | list[object] | None = response.json()
                except ValueError:
                    payload = None
        except httpx.HTTPError as exc:
            if ambiguous_on_network:
                raise AmbiguousSubmission from exc
            raise NalogRequestError("nalog_unavailable") from exc
        return status, payload if isinstance(payload, (dict, list)) or payload is None else None

    def _load(self) -> tuple[NalogSession | None, dict[str, object]]:
        row = self._store.get_session(SESSION_KEY)
        if row is None or not row.payload:
            return row, {}
        try:
            return row, unseal(self._key, row.payload)
        except (ValueError, KeyError):
            return row, {}

    def _persist(
        self,
        *,
        device_id: str,
        access: str,
        refresh: str,
        expire_at: datetime | None,
        inn: str,
        status: str,
    ) -> NalogSession:
        now = self._now()
        payload = seal(
            self._key,
            {
                "device_id": device_id,
                "access_token": access,
                "refresh_token": refresh,
                "token_expire_in": expire_at.isoformat() if expire_at else "",
                "inn": inn,
            },
        )
        existing = self._store.get_session(SESSION_KEY)
        row = existing or NalogSession(
            key=SESSION_KEY, payload="", status="disconnected", updated_at=now
        )
        row.inn = inn or None
        row.token_expire_in = expire_at
        row.payload = payload
        row.status = status
        row.updated_at = now
        saved = self._store.save_session(row)
        self._store.commit()
        return saved

    def _parse_expiry(self, value: object) -> datetime | None:
        if not isinstance(value, str) or not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)

    def _login(self, device_id: str) -> NalogSession:
        if not self._inn or not self._password:
            raise AuthExpired
        status, payload = self._request(
            "POST",
            "auth/lkfl",
            body={
                "username": self._inn,
                "password": self._password,
                "deviceInfo": self._device(device_id),
            },
        )
        if status >= 500:
            raise NalogRequestError("nalog_unavailable")
        if not isinstance(payload, dict):
            raise AuthExpired
        token = payload.get("token")
        refresh = payload.get("refreshToken")
        profile = payload.get("profile")
        inn = profile.get("inn") if isinstance(profile, dict) else None
        if (
            status >= 400
            or not isinstance(token, str)
            or not isinstance(refresh, str)
            or not isinstance(inn, str)
        ):
            raise AuthExpired
        return self._persist(
            device_id=device_id,
            access=token,
            refresh=refresh,
            expire_at=self._parse_expiry(payload.get("tokenExpireIn")),
            inn=inn,
            status="connected",
        )

    def _refresh(self, device_id: str, refresh_token: str, inn: str) -> NalogSession:
        status, payload = self._request(
            "POST",
            "auth/token",
            body={"refreshToken": refresh_token, "deviceInfo": self._device(device_id)},
        )
        if status >= 500:
            raise NalogRequestError("nalog_unavailable")
        if status >= 400 or not isinstance(payload, dict):
            raise AuthExpired
        token = payload.get("token")
        if not isinstance(token, str) or not token:
            raise AuthExpired
        new_refresh = payload.get("refreshToken")
        refresh = new_refresh if isinstance(new_refresh, str) and new_refresh else refresh_token
        return self._persist(
            device_id=device_id,
            access=token,
            refresh=refresh,
            expire_at=self._parse_expiry(payload.get("tokenExpireIn")),
            inn=inn,
            status="connected",
        )

    def _fresh(self, access: str, expire_at: datetime | None, now: datetime) -> bool:
        return bool(access and expire_at and expire_at - now > timedelta(seconds=60))

    def _refresh_or_login(self, device_id: str, refresh: str, inn: str) -> NalogSession:
        if refresh:
            try:
                return self._refresh(device_id, refresh, inn)
            except AuthExpired:
                pass
        return self._login(device_id)

    def _credentials_ready(self) -> bool:
        return bool(self._inn and self._password)

    def ensure_session(self) -> NalogSession:
        if not self._credentials_ready():
            raise AuthExpired
        _row, data = self._load()
        device_id = str(data.get("device_id") or "") or new_device_id()
        access = str(data.get("access_token") or "")
        refresh = str(data.get("refresh_token") or "")
        inn = str(data.get("inn") or self._inn)
        expire_at = self._parse_expiry(data.get("token_expire_in"))
        now = self._now()
        if self._fresh(access, expire_at, now):
            return (
                _row
                if _row is not None
                else self._persist(
                    device_id=device_id,
                    access=access,
                    refresh=refresh,
                    expire_at=expire_at,
                    inn=inn,
                    status="connected",
                )
            )
        session = self._refresh_or_login(device_id, refresh, inn)
        _row, data = self._load()
        access = str(data.get("access_token") or "")
        refresh = str(data.get("refresh_token") or "")
        expire_at = self._parse_expiry(data.get("token_expire_in"))
        device_id = str(data.get("device_id") or device_id)
        inn = str(data.get("inn") or inn)
        if self._fresh(access, expire_at, self._now()) or not refresh:
            return session
        try:
            return self._refresh(device_id, refresh, inn)
        except AuthExpired:
            return session

    def connect(self) -> NalogSession:
        if not self._credentials_ready():
            raise AuthExpired
        _row, data = self._load()
        device_id = str(data.get("device_id") or "") or new_device_id()
        return self._login(device_id)

    def _authed(
        self, method: str, path: str, **kwargs: Any
    ) -> dict[str, object] | list[object] | None:
        session = self.ensure_session()
        _row, data = self._load()
        token = str(data.get("access_token") or "")
        status, payload = self._request(method, path, token=token, **kwargs)
        if status == 401:
            session = self.connect() if data.get("refresh_token") else self.ensure_session()
            _row, data = self._load()
            token = str(data.get("access_token") or "")
            status, payload = self._request(method, path, token=token, **kwargs)
        if status == 401:
            session.status = "auth_expired"
            self._store.save_session(session)
            self._store.commit()
            raise AuthExpired
        if status >= 500:
            if kwargs.get("ambiguous_on_network"):
                raise AmbiguousSubmission
            raise NalogRequestError("nalog_unavailable")
        if status >= 400:
            raise NalogRequestError("nalog_rejected")
        return payload

    def create_income(
        self,
        *,
        service_name: str,
        amount_kopecks: int,
        operation_time: datetime,
    ) -> RegisteredIncome:
        amount = rubles(amount_kopecks)
        now = self._now()
        payload = self._authed(
            "POST",
            "income",
            body={
                "paymentType": "CASH",
                "ignoreMaxTotalIncomeRestriction": False,
                "client": {
                    "contactPhone": None,
                    "displayName": None,
                    "incomeType": "FROM_INDIVIDUAL",
                    "inn": None,
                },
                "requestTime": format_time(now),
                "operationTime": format_time(operation_time),
                "services": [{"name": service_name, "amount": amount, "quantity": 1}],
                "totalAmount": amount,
            },
            ambiguous_on_network=True,
        )
        if not isinstance(payload, dict):
            raise AmbiguousSubmission
        receipt_uuid = payload.get("approvedReceiptUuid")
        if not isinstance(receipt_uuid, str) or not receipt_uuid:
            raise AmbiguousSubmission
        _row, data = self._load()
        inn = str(data.get("inn") or self._inn)
        return RegisteredIncome(
            receipt_uuid=receipt_uuid, inn=inn, print_url=receipt_print_url(inn, receipt_uuid)
        )

    def list_incomes(self, *, start: datetime, end: datetime) -> list[IncomeCandidate]:
        items: list[IncomeCandidate] = []
        offset = 0
        while True:
            payload = self._authed(
                "GET",
                "incomes",
                params={
                    "from": format_time(start),
                    "to": format_time(end),
                    "offset": str(offset),
                    "limit": "50",
                    "sortBy": "operation_time:desc",
                },
            )
            if not isinstance(payload, dict):
                raise NalogRequestError("nalog_rejected")
            content = payload.get("content")
            if not isinstance(content, list):
                raise NalogRequestError("nalog_rejected")
            for raw in content:
                if not isinstance(raw, dict):
                    continue
                identifier = raw.get("approvedReceiptUuid")
                name = raw.get("name")
                if not isinstance(identifier, str) or not identifier:
                    continue
                services = raw.get("services")
                if isinstance(services, list) and services and isinstance(services[0], dict):
                    name = services[0].get("name") or name
                try:
                    total = Decimal(str(raw.get("totalAmount", "0"))).quantize(Decimal("0.01"))
                except (InvalidOperation, ValueError):
                    continue
                cancelled = raw.get("cancellationInfo") not in (None, {})
                op = raw.get("operationTime")
                op_time = self._parse_expiry(op) if isinstance(op, str) else None
                items.append(
                    IncomeCandidate(
                        receipt_uuid=identifier,
                        service_name=str(name or ""),
                        total_amount=total,
                        operation_time=op_time,
                        cancelled=bool(cancelled),
                    )
                )
            if not payload.get("hasMore"):
                break
            offset += 50
            if offset > 1000:
                break
        return items

    def cancel_income(self, receipt_uuid: str) -> None:
        now = self._now()
        payload = self._authed(
            "POST",
            "cancel",
            body={
                "receiptUuid": receipt_uuid,
                "comment": CANCEL_REFUND,
                "operationTime": format_time(now),
                "requestTime": format_time(now),
            },
            ambiguous_on_network=True,
        )
        if payload is not None and not isinstance(payload, dict):
            raise AmbiguousSubmission
