"""The media provider behind live classes (ADR-0019): one adapter, LiveKit, for LiveKit Cloud
and self-hosted servers alike.

The rest of the module talks to `LiveProvider` only, so another SFU can be added without
touching sessions, attendance or the interactive features. The adapter:

- signs join tokens (the browser never gets the API secret and never signs anything);
- verifies webhooks with LiveKit's own receiver (JWT signed with the API secret, carrying
  the SHA-256 of the exact body) and turns them into `ProviderEvent`s;
- calls the server API (rooms, participants, data messages, egress) with a timeout and a
  bounded retry on transport errors and 5xx, never on a refusal (4xx).

Our routes are synchronous (FastAPI runs them in a thread pool), so each server call runs
its own short event loop. Nothing here logs a token, a secret or a request body.
"""

import asyncio
import base64
import concurrent.futures
import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import aiohttp
from livekit import api as lk

from school_api.core.config import Settings
from school_api.core.errors import AppError

logger = logging.getLogger(__name__)

# What a participant may publish. The names are LiveKit's TrackSource names.
CAMERA = "camera"
MICROPHONE = "microphone"
SCREEN = "screen_share"
SCREEN_AUDIO = "screen_share_audio"
_SOURCE_ENUM = {
    CAMERA: lk.TrackSource.CAMERA,
    MICROPHONE: lk.TrackSource.MICROPHONE,
    SCREEN: lk.TrackSource.SCREEN_SHARE,
    SCREEN_AUDIO: lk.TrackSource.SCREEN_SHARE_AUDIO,
}
# Topic of the data messages this API sends; clients ignore every other topic.
SIGNAL_TOPIC = "school.v1"


def unavailable() -> AppError:
    return AppError(503, "live_unavailable", "Live classes are not available right now")


class ProviderError(Exception):
    """A provider call failed after its retries. `retryable` is False for a refusal."""

    def __init__(self, op: str, retryable: bool) -> None:
        super().__init__(op)
        self.op = op
        self.retryable = retryable


class WebhookRejectedError(Exception):
    pass


@dataclass(frozen=True)
class ProviderEvent:
    """A verified webhook, reduced to what the control plane uses. No names or metadata."""

    id: str
    kind: str
    room: str
    occurred_at: datetime
    identity: str | None = None
    connection: str | None = None  # LiveKit's participant sid: one per connection
    # "egress" for the recorder LiveKit Egress puts in the room. The server sets a participant's
    # kind from the grant in its token, which only holders of the API secret can sign.
    participant_kind: str | None = None
    egress_id: str | None = None
    egress_status: str | None = None
    egress_size: int | None = None
    egress_duration_seconds: int | None = None
    egress_error: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RecordingState:
    """What the recorder itself says about one recording (asked, not sent)."""

    status: str  # starting / active / ending / complete / failed
    size_bytes: int | None
    duration_seconds: int | None
    error: str | None


class LiveProvider(Protocol):
    name: str

    def public_url(self) -> str: ...

    def issue_token(
        self, *, room: str, identity: str, name: str, sources: list[str], ttl_seconds: int
    ) -> tuple[str, datetime]: ...

    def verify_webhook(self, body: bytes, authorization: str) -> ProviderEvent: ...

    def ensure_room(self, room: str, *, max_participants: int) -> None: ...

    def close_room(self, room: str) -> None: ...

    def remove_participant(self, room: str, identity: str) -> None: ...

    def set_sources(self, room: str, identity: str, sources: list[str]) -> None: ...

    def mute(self, room: str, identity: str, source: str) -> bool: ...

    def signal(self, room: str, payload: dict[str, Any]) -> None: ...

    def start_recording(self, room: str, *, storage_key: str) -> str: ...

    def stop_recording(self, egress_id: str) -> None: ...

    def recording_state(self, egress_id: str) -> RecordingState | None: ...

    def health(self) -> bool: ...


def _http_url(url: str) -> str:
    if url.startswith("wss://"):
        return "https://" + url[len("wss://") :]
    if url.startswith("ws://"):
        return "http://" + url[len("ws://") :]
    return url


def _ws_url(url: str) -> str:
    if url.startswith("https://"):
        return "wss://" + url[len("https://") :]
    if url.startswith("http://"):
        return "ws://" + url[len("http://") :]
    return url


def _run[T](factory: Callable[[], Awaitable[T]]) -> T:
    """Run one coroutine to completion from synchronous code, even under a running loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(_as_coro(factory))
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        return ex.submit(lambda: asyncio.run(_as_coro(factory))).result()


async def _as_coro[T](factory: Callable[[], Awaitable[T]]) -> T:
    return await factory()


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, lk.TwirpError):
        return exc.status >= 500 or exc.code in (
            lk.TwirpErrorCode.UNAVAILABLE,
            lk.TwirpErrorCode.DEADLINE_EXCEEDED,
            lk.TwirpErrorCode.INTERNAL,
        )
    return isinstance(exc, aiohttp.ClientError | asyncio.TimeoutError | TimeoutError | OSError)


def _not_found(exc: BaseException) -> bool:
    return isinstance(exc, lk.TwirpError) and exc.code == lk.TwirpErrorCode.NOT_FOUND


class LiveKitProvider:
    name = "livekit"

    def __init__(self, settings: Settings) -> None:
        if not settings.livekit_configured:
            raise ValueError("LiveKit is not configured")
        if not (settings.livekit_url and settings.livekit_api_key and settings.livekit_api_secret):
            raise ValueError("LiveKit is not configured")
        self._api_url = _http_url(settings.livekit_url)
        self._public_url = _ws_url(settings.livekit_public_url or settings.livekit_url)
        self._key = settings.livekit_api_key.get_secret_value()
        self._secret = settings.livekit_api_secret.get_secret_value()
        self._timeout = settings.livekit_request_timeout_seconds
        self._retries = settings.livekit_max_retries
        self._settings = settings

    # --- Tokens and webhooks (local, no network) -------------------------------------------

    def public_url(self) -> str:
        return self._public_url

    def issue_token(
        self, *, room: str, identity: str, name: str, sources: list[str], ttl_seconds: int
    ) -> tuple[str, datetime]:
        grants = lk.VideoGrants(
            room_join=True,
            room=room,
            can_subscribe=True,
            # Chat, polls and the whiteboard go through the API; data from a client is ignored
            # anyway, so nobody gets to publish it.
            can_publish_data=False,
            can_publish=bool(sources),
            can_publish_sources=sorted(set(sources)),
            can_update_own_metadata=False,
        )
        ttl = timedelta(seconds=ttl_seconds)
        token = (
            lk.AccessToken(self._key, self._secret)
            .with_identity(identity)
            .with_name(name)
            .with_grants(grants)
            .with_ttl(ttl)
            .to_jwt()
        )
        return token, datetime.now(UTC) + ttl

    def verify_webhook(self, body: bytes, authorization: str) -> ProviderEvent:
        receiver = lk.WebhookReceiver(lk.TokenVerifier(self._key, self._secret))
        try:
            event = receiver.receive(body.decode("utf-8"), authorization)
        except Exception as exc:  # the receiver raises bare Exception on a bad hash
            raise WebhookRejectedError(type(exc).__name__) from None
        return _event_of(event)

    # --- Server API ------------------------------------------------------------------------

    def _call[T](
        self, op: str, fn: Callable[[lk.LiveKitAPI], Awaitable[T]], *, missing_ok: bool = False
    ) -> T | None:
        attempt = 0
        while True:
            attempt += 1

            async def go() -> T:
                client = lk.LiveKitAPI(
                    self._api_url,
                    self._key,
                    self._secret,
                    timeout=aiohttp.ClientTimeout(total=self._timeout),
                    failover=False,
                )
                try:
                    return await fn(client)
                finally:
                    await client.aclose()

            started = time.monotonic()
            try:
                return _run(go)
            except Exception as exc:
                if missing_ok and _not_found(exc):
                    return None
                retry = _retryable(exc)
                logger.warning(
                    "live_provider_call_failed",
                    extra={
                        "op": op,
                        "attempt": attempt,
                        "error": type(exc).__name__,
                        "ms": int((time.monotonic() - started) * 1000),
                    },
                )
                if not retry or attempt > self._retries:
                    raise ProviderError(op, retry) from None
                time.sleep(min(0.2 * 2 ** (attempt - 1), 1.0))

    def ensure_room(self, room: str, *, max_participants: int) -> None:
        req = lk.CreateRoomRequest(
            name=room,
            max_participants=max_participants,
            # Kept open through short gaps (everyone reconnecting); closed by end_session.
            empty_timeout=10 * 60,
            departure_timeout=60,
        )
        self._call("create_room", lambda c: c.room.create_room(req))

    def close_room(self, room: str) -> None:
        req = lk.DeleteRoomRequest(room=room)
        self._call("delete_room", lambda c: c.room.delete_room(req), missing_ok=True)

    def remove_participant(self, room: str, identity: str) -> None:
        req = lk.RoomParticipantIdentity(room=room, identity=identity)
        self._call("remove_participant", lambda c: c.room.remove_participant(req), missing_ok=True)

    def set_sources(self, room: str, identity: str, sources: list[str]) -> None:
        perm = lk.ParticipantPermission(
            can_subscribe=True,
            can_publish=bool(sources),
            can_publish_data=False,
            can_publish_sources=[_SOURCE_ENUM[s] for s in sorted(set(sources))],
        )
        req = lk.UpdateParticipantRequest(room=room, identity=identity, permission=perm)
        self._call("update_participant", lambda c: c.room.update_participant(req), missing_ok=True)

    def mute(self, room: str, identity: str, source: str) -> bool:
        wanted = _SOURCE_ENUM[source]

        async def go(c: lk.LiveKitAPI) -> bool:
            info = await c.room.get_participant(
                lk.RoomParticipantIdentity(room=room, identity=identity)
            )
            done = False
            for track in info.tracks:
                if track.source == wanted and not track.muted:
                    await c.room.mute_published_track(
                        lk.MuteRoomTrackRequest(
                            room=room, identity=identity, track_sid=track.sid, muted=True
                        )
                    )
                    done = True
            return done

        return bool(self._call("mute", go, missing_ok=True))

    def signal(self, room: str, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, separators=(",", ":")).encode()
        req = lk.SendDataRequest(
            room=room, data=data, kind=lk.DataPacket.Kind.RELIABLE, topic=SIGNAL_TOPIC
        )
        self._call("send_data", lambda c: c.room.send_data(req), missing_ok=True)

    def start_recording(self, room: str, *, storage_key: str) -> str:
        s = self._settings
        if not (s.storage_bucket and s.storage_access_key and s.storage_secret_key):
            raise ProviderError("start_egress", False)
        upload = lk.S3Upload(
            access_key=s.storage_access_key.get_secret_value(),
            secret=s.storage_secret_key.get_secret_value(),
            region=s.storage_region,
            bucket=s.storage_bucket,
            endpoint=s.storage_endpoint_url or "",
            force_path_style=True,
        )
        req = lk.RoomCompositeEgressRequest(
            room_name=room,
            layout="speaker",
            file_outputs=[
                lk.EncodedFileOutput(
                    file_type=lk.EncodedFileType.MP4, filepath=storage_key, s3=upload
                )
            ],
        )
        info = self._call("start_egress", lambda c: c.egress.start_room_composite_egress(req))
        if info is None:
            raise ProviderError("start_egress", False)
        return str(info.egress_id)

    def stop_recording(self, egress_id: str) -> None:
        req = lk.StopEgressRequest(egress_id=egress_id)
        self._call("stop_egress", lambda c: c.egress.stop_egress(req), missing_ok=True)

    def recording_state(self, egress_id: str) -> RecordingState | None:
        """None when the media server no longer knows this recording."""
        req = lk.ListEgressRequest(egress_id=egress_id)
        found = self._call("list_egress", lambda c: c.egress.list_egress(req), missing_ok=True)
        for info in found.items if found is not None else ():
            if info.egress_id == egress_id:
                return _recording_state(info)
        return None

    def health(self) -> bool:
        try:
            self._call("list_rooms", lambda c: c.room.list_rooms(lk.ListRoomsRequest(names=[])))
        except ProviderError:
            return False
        return True


_EGRESS_STATUS = {
    lk.EgressStatus.EGRESS_STARTING: "starting",
    lk.EgressStatus.EGRESS_ACTIVE: "active",
    lk.EgressStatus.EGRESS_ENDING: "ending",
    lk.EgressStatus.EGRESS_COMPLETE: "complete",
    lk.EgressStatus.EGRESS_FAILED: "failed",
    lk.EgressStatus.EGRESS_ABORTED: "failed",
    lk.EgressStatus.EGRESS_LIMIT_REACHED: "complete",
}


def _recording_state(info: Any) -> RecordingState:
    size = None
    duration = None
    for f in info.file_results:
        size = int(f.size) or size
        duration = int(f.duration // 1_000_000_000) or duration
    return RecordingState(
        status=_EGRESS_STATUS.get(info.status, "active"),
        size_bytes=size,
        duration_seconds=duration,
        error=info.error[:300] or None,
    )


def _event_of(e: Any) -> ProviderEvent:
    if not e.id or not e.event:
        raise WebhookRejectedError("missing id")  # without an id an event cannot be deduplicated
    room = e.room.name if e.HasField("room") else ""
    identity = e.participant.identity if e.HasField("participant") else None
    connection = (e.participant.sid or None) if e.HasField("participant") else None
    participant_kind = (
        "egress"
        if e.HasField("participant") and e.participant.kind == lk.ParticipantInfo.Kind.EGRESS
        else None
    )
    if not room and e.HasField("egress_info"):
        room = e.egress_info.room_name
    occurred = datetime.fromtimestamp(e.created_at, UTC) if e.created_at else datetime.now(UTC)
    egress: dict[str, Any] = {}
    if e.HasField("egress_info"):
        state = _recording_state(e.egress_info)
        egress = {
            "egress_id": e.egress_info.egress_id,
            "egress_status": state.status,
            "egress_size": state.size_bytes,
            "egress_duration_seconds": state.duration_seconds,
            "egress_error": state.error,
        }
    return ProviderEvent(
        id=e.id,
        kind=e.event,
        room=room,
        occurred_at=occurred,
        identity=identity or None,
        connection=connection and connection[:64],
        participant_kind=participant_kind,
        **egress,
    )


def sha256_b64(body: bytes) -> str:
    import hashlib

    return base64.b64encode(hashlib.sha256(body).digest()).decode()


_provider_cache: dict[tuple[str | None, ...], LiveKitProvider] = {}


def provider_for(settings: Settings) -> LiveProvider | None:
    """The configured provider, or None when live media is not set up."""
    if not settings.livekit_configured:
        return None
    key = (
        settings.livekit_url,
        settings.livekit_public_url,
        settings.livekit_api_key.get_secret_value() if settings.livekit_api_key else None,
    )
    p = _provider_cache.get(key)
    if p is None:
        p = _provider_cache[key] = LiveKitProvider(settings)
    return p
