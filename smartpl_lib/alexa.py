"""Zero-dependency Alexa AudioPlayer Skill backend for zikPR (`POST /api/alexa`)."""

from __future__ import annotations

import base64
import datetime
import difflib
import os
import random
import re
import secrets
import sqlite3
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .auth import User, list_users
from .db import (
    Track,
    _row_to_track,
    get_playlist,
    list_playlists,
    normalize_search,
    record_play,
)
from .engine import (
    MOODS,
    camelot_transition_cost,
    generate_mood_playlist,
    generate_similar_playlist,
    order_tracks,
    search_artists,
    search_tracks,
    track_acoustic_distance,
)
from .extras import query_random_album
from .subsonic import _guess_track_number, log_play_event

MEDIA_TOKEN_TTL_SEC = 12 * 3600.0
MAX_MEDIA_TOKENS = 2500

# French spoken synonyms -> internal mood / quick-mix keys
_MOOD_SYNONYMS: Dict[str, str] = {
    "calme": "calme",
    "doux": "calme",
    "douce": "calme",
    "detente": "calme",
    "zen": "calme",
    "chill": "calme",
    "relax": "calme",
    "relaxant": "calme",
    "energique": "energique",
    "dynamique": "energique",
    "peche": "energique",
    "sport": "energique",
    "rock": "energique",
    "punchy": "energique",
    "soiree": "soiree",
    "fete": "soiree",
    "danse": "soiree",
    "party": "soiree",
    "nocturne": "nocturne",
    "nuit": "nocturne",
    "soir": "nocturne",
    "sombre": "nocturne",
    "focus": "focus",
    "concentration": "focus",
    "travail": "focus",
    "instrumental": "focus",
    "acoustique": "acoustique",
    "guitare": "acoustique",
    "folk": "acoustique",
    "favoris": "favorites",
    "favori": "favorites",
    "preferes": "favorites",
    "coups de coeur": "favorites",
    "oublies": "forgotten",
    "decouverte": "forgotten",
    "nouveautes": "recent_added",
    "recent": "recent_added",
    "recents": "recent_added",
}


class AlexaSignatureVerifier:
    """Verifies Amazon Alexa HTTPS request signatures using system `openssl`."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cert_cache: Dict[str, Tuple[bytes, float]] = {}

    @staticmethod
    def _validate_cert_url(url: str) -> bool:
        try:
            p = urllib.parse.urlparse(url)
        except Exception:
            return False
        if p.scheme.lower() != "https":
            return False
        if (p.hostname or "").lower() != "s3.amazonaws.com":
            return False
        if p.port not in (None, 443):
            return False
        norm_path = os.path.normpath(p.path or "")
        return norm_path.startswith("/echo.api/")

    @staticmethod
    def _build_ssl_context() -> ssl.SSLContext:
        """Construit un contexte TLS avec le bundle CA système (Fedora/Debian/custom Python)."""
        candidates: List[str] = []
        env_ca = (os.environ.get("SSL_CERT_FILE") or "").strip()
        if env_ca:
            candidates.append(env_ca)
        defaults = ssl.get_default_verify_paths()
        if defaults.cafile:
            candidates.append(defaults.cafile)
        try:
            import certifi  # type: ignore

            candidates.append(certifi.where())
        except Exception:
            pass
        candidates.extend(
            [
                "/etc/pki/tls/certs/ca-bundle.crt",
                "/etc/ssl/certs/ca-certificates.crt",
                "/etc/ssl/ca-bundle.pem",
                "/etc/ssl/cert.pem",
            ]
        )
        for path in candidates:
            if path and os.path.isfile(path):
                return ssl.create_default_context(cafile=path)
        return ssl.create_default_context()

    def _fetch_cert_pem(self, url: str) -> bytes:
        now = time.time()
        with self._lock:
            cached = self._cert_cache.get(url)
            if cached and (now - cached[1]) < 3600.0:
                return cached[0]
        req = urllib.request.Request(url, headers={"User-Agent": "zikPR-Alexa/1.0"})
        ctx = self._build_ssl_context()
        with urllib.request.urlopen(req, timeout=5.0, context=ctx) as resp:
            if resp.status != 200:
                raise ValueError(f"HTTP {resp.status} lors du téléchargement du certificat Alexa.")
            pem = resp.read(65536)
        with self._lock:
            self._cert_cache[url] = (pem, now)
        return pem

    def verify(self, headers: Any, raw_body: bytes, body_json: Dict[str, Any]) -> Tuple[bool, str]:
        if os.environ.get("SMARTPL_ALEXA_SKIP_VERIFY", "0") == "1":
            return True, ""

        # 1. Optional Skill App ID check
        expected_app = (os.environ.get("SMARTPL_ALEXA_SKILL_ID") or "").strip()
        if expected_app:
            app_id = (
                ((body_json.get("session") or {}).get("application") or {}).get("applicationId")
                or (((body_json.get("context") or {}).get("System") or {}).get("application") or {}).get("applicationId")
                or ""
            )
            if app_id != expected_app:
                return False, "ApplicationId Alexa non autorisé."

        # 2. Timestamp replay protection (+/- 150s per Amazon spec)
        ts_str = ((body_json.get("request") or {}).get("timestamp") or "").strip()
        if ts_str:
            try:
                dt = datetime.datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                age = abs(time.time() - dt.timestamp())
                if age > 150.0:
                    return False, "Horodatage de la requête Alexa expiré."
            except Exception:
                return False, "Horodatage Alexa invalide."

        # 3. Certificate chain URL & signature headers
        cert_url = (headers.get("SignatureCertChainUrl") or "").strip()
        sig_256 = (headers.get("Signature-256") or "").strip()
        sig_1 = (headers.get("Signature") or "").strip()
        sig_b64 = sig_256 or sig_1
        digest_flag = "-sha256" if sig_256 else "-sha1"

        if not cert_url or not sig_b64:
            return False, "En-têtes de signature Alexa manquants."
        if not self._validate_cert_url(cert_url):
            return False, "URL de certificat Alexa invalide."

        try:
            pem = self._fetch_cert_pem(cert_url)
            sig_bytes = base64.b64decode(sig_b64)
        except Exception as exc:
            return False, f"Erreur certificat/signature Alexa : {exc}"

        # 4. Validate certificate SAN & expiry, extract pubkey, verify signature via openssl
        try:
            with tempfile.TemporaryDirectory(prefix="zikpr_alexa_") as td:
                cert_path = os.path.join(td, "cert.pem")
                pub_path = os.path.join(td, "pub.pem")
                sig_path = os.path.join(td, "sig.bin")
                body_path = os.path.join(td, "body.bin")
                open(cert_path, "wb").write(pem)
                open(sig_path, "wb").write(sig_bytes)
                open(body_path, "wb").write(raw_body)

                chk = subprocess.run(
                    ["openssl", "x509", "-in", cert_path, "-noout", "-checkend", "0", "-text"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if chk.returncode != 0 or "echo-api.amazon.com" not in chk.stdout:
                    return False, "Certificat Alexa invalide ou expiré."

                pub = subprocess.run(
                    ["openssl", "x509", "-in", cert_path, "-pubkey", "-noout"],
                    capture_output=True,
                    timeout=5,
                )
                if pub.returncode != 0 or not pub.stdout:
                    return False, "Impossible d'extraire la clé publique Alexa."
                open(pub_path, "wb").write(pub.stdout)

                ver = subprocess.run(
                    ["openssl", "dgst", digest_flag, "-verify", pub_path, "-signature", sig_path, body_path],
                    capture_output=True,
                    timeout=5,
                )
                if ver.returncode != 0:
                    return False, "Signature cryptographique Alexa invalide."
        except FileNotFoundError:
            return False, "OpenSSL introuvable sur le serveur pour vérifier la signature Alexa."
        except Exception as exc:
            return False, f"Échec de vérification Alexa : {exc}"

        return True, ""


@dataclass
class AlexaDeviceState:
    device_id: str
    queue: List[Track] = field(default_factory=list)
    index: int = -1
    offset_ms: int = 0
    shuffle: bool = False
    loop: bool = False
    auto_dj: bool = False
    current_token: str = ""
    enqueued_token: str = ""
    updated_at: float = field(default_factory=time.time)


class AlexaSkillManager:
    """Manages per-Echo playback queues, media tokens, and ASK AudioPlayer directives."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._devices: Dict[str, AlexaDeviceState] = {}
        # media_token -> (track_path, expires_at)
        self._media_tokens: Dict[str, Tuple[str, float]] = {}
        # play_token -> (device_id, track_index, track_path)
        self._play_tokens: Dict[str, Tuple[str, int, str]] = {}
        # File d'attente télécommandée depuis music.peher.fr -> Alexa
        self._staged_queue: List[Track] = []
        self._staged_label: str = ""
        self._staged_at: float = 0.0
        self._staged_by: str = ""
        self._staged_consumed: bool = False
        self._staged_auto_dj: bool = False
        self.verifier = AlexaSignatureVerifier()

    def stage_remote_queue(
        self,
        tracks: List[Track],
        label: str = "",
        username: str = "",
        auto_dj: bool = False,
    ) -> Dict[str, Any]:
        """Prépare une file de lecture envoyée depuis l'interface web pour Alexa."""
        clean = list(tracks[:200])
        now = time.time()
        lbl = (label or "").strip()
        if not lbl and clean:
            if len(clean) == 1:
                lbl = f"{clean[0].title} — {clean[0].artist}"
            else:
                lbl = f"Sélection ({len(clean)} titres)"
        with self._lock:
            self._staged_queue = clean
            self._staged_label = lbl
            self._staged_at = now
            self._staged_by = username or ""
            self._staged_consumed = False
            self._staged_auto_dj = bool(auto_dj)
            # Si un Echo est déjà en cours de lecture, on insère la nouvelle file juste après
            # le titre en cours : un simple « Alexa, suivant » (ou la fin du titre) y bascule !
            for d in self._devices.values():
                if d.queue and 0 <= d.index < len(d.queue):
                    d.queue = d.queue[: d.index + 1] + list(clean)
                    d.enqueued_token = ""
        return self._staged_summary()

    def _staged_summary(self) -> Dict[str, Any]:
        with self._lock:
            preview = [
                {
                    "title": t.title or os.path.basename(t.path),
                    "artist": t.artist or "",
                    "album": t.album or "",
                    "duration": round(float(t.duration or 0.0), 1),
                }
                for t in self._staged_queue[:6]
            ]
            return {
                "label": self._staged_label,
                "track_count": len(self._staged_queue),
                "staged_at": self._staged_at,
                "staged_by": self._staged_by,
                "consumed": self._staged_consumed,
                "preview": preview,
            }

    def get_remote_state(self) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            staged = self._staged_summary()
            devices: List[Dict[str, Any]] = []
            for d in sorted(self._devices.values(), key=lambda x: x.updated_at, reverse=True):
                if (now - d.updated_at) > 24 * 3600:
                    continue
                cur = d.queue[d.index] if 0 <= d.index < len(d.queue) else None
                devices.append(
                    {
                        "device_id_short": (d.device_id[-8:] if len(d.device_id) > 8 else d.device_id),
                        "queue_len": len(d.queue),
                        "index": d.index,
                        "updated_at": d.updated_at,
                        "current_track": (
                            {
                                "title": cur.title or os.path.basename(cur.path),
                                "artist": cur.artist or "",
                                "album": cur.album or "",
                            }
                            if cur
                            else None
                        ),
                    }
                )
        return {"staged": staged, "active_devices": devices[:6]}

    def trigger_speaker_webhook(self, speaker: Dict[str, Any]) -> Tuple[bool, int, str]:
        """Déclenche un webhook Voice Monkey / Home Assistant / personnalisé pour lancer Alexa."""
        url = str(speaker.get("webhook_url") or "").strip()
        method = str(speaker.get("method") or "GET").strip().upper()
        body_str = str(speaker.get("body_json") or "").strip()
        try:
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
                return False, 0, "URL de webhook invalide (http:// ou https:// requis)."
        except Exception:
            return False, 0, "URL de webhook invalide."

        data: Optional[bytes] = None
        headers = {"User-Agent": "zikPR-AlexaRemote/1.0"}
        if method == "POST":
            if body_str:
                data = body_str.encode("utf-8")
                headers["Content-Type"] = "application/json; charset=utf-8"
            else:
                data = b"{}"
                headers["Content-Type"] = "application/json; charset=utf-8"
        else:
            method = "GET"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        ctx = self.verifier._build_ssl_context() if url.lower().startswith("https://") else None
        try:
            with urllib.request.urlopen(req, timeout=6.0, context=ctx) as resp:
                code = int(getattr(resp, "status", 200) or 200)
                return (200 <= code < 300), code, f"HTTP {code}"
        except urllib.error.HTTPError as exc:
            return False, int(exc.code or 0), f"HTTP {exc.code} ({exc.reason})"
        except Exception as exc:
            return False, 0, str(exc)

    def _start_staged_queue(self, dev: AlexaDeviceState, base_url: str, announce: bool = True) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self._staged_queue:
                return None
            tracks = list(self._staged_queue)
            label = self._staged_label
            auto_dj = self._staged_auto_dj
            self._staged_consumed = True
        first = tracks[0]
        if not announce:
            speech = ""
        elif len(tracks) == 1:
            speech = f"Je lance {first.title} de {first.artist}."
        elif label:
            speech = f"Je lance {label} sur zikPR."
        else:
            speech = f"Je lance votre sélection : {first.title} de {first.artist}."
        return self._start_queue(
            dev,
            tracks,
            base_url,
            speech,
            auto_dj=auto_dj,
            card_title=label or f"{first.artist} — {first.title}",
        )

    def _get_device(self, device_id: str) -> AlexaDeviceState:
        did = device_id or "default"
        st = self._devices.get(did)
        if st is None:
            st = AlexaDeviceState(device_id=did)
            self._devices[did] = st
        st.updated_at = time.time()
        return st

    def issue_media_token(self, track_path: str) -> str:
        now = time.time()
        tok = secrets.token_urlsafe(18)
        with self._lock:
            if len(self._media_tokens) > MAX_MEDIA_TOKENS:
                expired = [k for k, (_p, exp) in self._media_tokens.items() if exp <= now]
                for k in expired:
                    self._media_tokens.pop(k, None)
                if len(self._media_tokens) > MAX_MEDIA_TOKENS:
                    # Drop oldest half
                    drop = sorted(self._media_tokens.items(), key=lambda kv: kv[1][1])[: MAX_MEDIA_TOKENS // 2]
                    for k, _ in drop:
                        self._media_tokens.pop(k, None)
            self._media_tokens[tok] = (track_path, now + MEDIA_TOKEN_TTL_SEC)
        return tok

    def resolve_media_token(self, token: str) -> Optional[str]:
        now = time.time()
        with self._lock:
            entry = self._media_tokens.get(token)
            if not entry:
                return None
            path, exp = entry
            if exp <= now:
                self._media_tokens.pop(token, None)
                return None
            return path

    @staticmethod
    def _resolve_target_user(conn: sqlite3.Connection) -> Optional[User]:
        target_name = (os.environ.get("SMARTPL_ALEXA_USER") or "Pat").strip().lower()
        users = list_users(conn)
        for u in users:
            if u.is_active and u.username.strip().lower() == target_name:
                return u
        for u in users:
            if u.is_active and u.role == "admin":
                return u
        return users[0] if users else None

    @staticmethod
    def _speech_response(
        speech: str,
        end_session: bool = True,
        reprompt: Optional[str] = None,
        directives: Optional[List[Dict[str, Any]]] = None,
        card_title: Optional[str] = None,
        card_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp: Dict[str, Any] = {
            "shouldEndSession": end_session,
        }
        if speech:
            resp["outputSpeech"] = {"type": "PlainText", "text": speech}
        if reprompt and not end_session:
            resp["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": reprompt}}
        if directives:
            resp["directives"] = directives
        if card_title:
            resp["card"] = {
                "type": "Simple",
                "title": card_title,
                "content": card_text or speech,
            }
        return {"version": "1.0", "response": resp}

    def _build_play_directive(
        self,
        dev: AlexaDeviceState,
        track_idx: int,
        base_url: str,
        behavior: str = "REPLACE_ALL",
        offset_ms: int = 0,
        expected_prev_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        tr = dev.queue[track_idx]
        mtok = self.issue_media_token(tr.path)
        play_tok = f"zpr:{secrets.token_hex(8)}"
        with self._lock:
            self._play_tokens[play_tok] = (dev.device_id, track_idx, tr.path)
            if len(self._play_tokens) > MAX_MEDIA_TOKENS:
                for k in list(self._play_tokens.keys())[:500]:
                    self._play_tokens.pop(k, None)
            if behavior == "REPLACE_ALL":
                dev.current_token = play_tok
                dev.enqueued_token = ""
            else:
                dev.enqueued_token = play_tok

        audio_url = f"{base_url}/api/alexa/audio/{mtok}"
        cover_url = f"{base_url}/api/alexa/cover/{mtok}"

        stream_obj: Dict[str, Any] = {
            "token": play_tok,
            "url": audio_url,
            "offsetInMilliseconds": max(0, int(offset_ms)),
        }
        if behavior == "ENQUEUE" and expected_prev_token:
            stream_obj["expectedPreviousToken"] = expected_prev_token

        subtitle = tr.artist or "Artiste inconnu"
        if tr.album:
            subtitle = f"{subtitle} — {tr.album}"

        return {
            "type": "AudioPlayer.Play",
            "playBehavior": behavior,
            "audioItem": {
                "stream": stream_obj,
                "metadata": {
                    "title": tr.title or os.path.basename(tr.path),
                    "subtitle": subtitle,
                    "art": {
                        "contentDescription": tr.album or tr.title or "zikPR",
                        "sources": [{"url": cover_url}],
                    },
                    "backgroundImage": {
                        "contentDescription": "zikPR",
                        "sources": [{"url": cover_url}],
                    },
                },
            },
        }

    def _append_autodj_track(
        self,
        dev: AlexaDeviceState,
        analyzed_tracks: List[Track],
    ) -> bool:
        if not dev.queue or not analyzed_tracks:
            return False
        anchor = dev.queue[dev.index] if 0 <= dev.index < len(dev.queue) else dev.queue[-1]
        if not anchor.analyzed:
            return False
        excl = {t.path for t in dev.queue[-45:]}
        recent_art = {normalize_search(t.artist) for t in dev.queue[-5:] if t.artist}
        scored: List[Tuple[float, Track]] = []
        for t in analyzed_tracks:
            if t.path in excl or not t.analyzed:
                continue
            d = track_acoustic_distance(anchor, t) + camelot_transition_cost(anchor, t) * 0.28
            if normalize_search(t.artist) in recent_art:
                d += 0.35
            scored.append((d, t))
        if not scored:
            return False
        scored.sort(key=lambda x: x[0])
        pool = scored[: min(10, len(scored))]
        chosen = random.choice(pool)[1]
        dev.queue.append(chosen)
        return True

    def _start_queue(
        self,
        dev: AlexaDeviceState,
        tracks: List[Track],
        base_url: str,
        speech: str,
        auto_dj: bool = False,
        card_title: str = "zikPR",
    ) -> Dict[str, Any]:
        if not tracks:
            return self._speech_response("Je n'ai trouvé aucun morceau correspondant dans votre bibliothèque.", end_session=True)
        with self._lock:
            dev.queue = list(tracks[:200])
            dev.index = 0
            dev.offset_ms = 0
            dev.auto_dj = bool(auto_dj)
            directive = self._build_play_directive(dev, 0, base_url, behavior="REPLACE_ALL", offset_ms=0)
        return self._speech_response(speech, end_session=True, directives=[directive], card_title=card_title)

    @staticmethod
    def _slot_val(intent: Dict[str, Any], name: str) -> str:
        slots = intent.get("slots") or {}
        s = slots.get(name) or {}
        return str(s.get("value") or "").strip()

    def _find_best_album_tracks(self, conn: sqlite3.Connection, albums_base: List[Dict[str, Any]], query: str) -> Tuple[str, str, List[Track]]:
        nq = normalize_search(query)
        if not nq:
            return "", "", []
        best_rec: Optional[Dict[str, Any]] = None
        best_score = 0.0
        for rec in albums_base:
            d = rec["data"]
            nalb = normalize_search(d.get("album") or "")
            nhay = rec.get("hay") or normalize_search(f"{d.get('artist','')} {d.get('album','')}")
            if not nalb:
                continue
            if nalb == nq:
                best_rec = d
                best_score = 10.0
                break
            if nq in nalb:
                sc = 3.0 + len(nq) / max(1.0, float(len(nalb)))
            elif all(tok in nhay for tok in nq.split()):
                sc = 2.0 + len(nq) / max(1.0, float(len(nhay)))
            else:
                sc = difflib.SequenceMatcher(None, nq, nalb).ratio()
                if sc < 0.62:
                    continue
            if sc > best_score:
                best_score = sc
                best_rec = d
        if not best_rec:
            return "", "", []
        art, alb = best_rec["artist"], best_rec["album"]
        rows = conn.execute(
            """
            SELECT * FROM tracks
            WHERE (CASE WHEN artist = '' THEN 'Artiste inconnu' ELSE artist END) = ?
              AND (CASE WHEN album = '' THEN 'Album inconnu' ELSE album END) = ?
            ORDER BY path ASC
            """,
            (art, alb),
        ).fetchall()
        trs = [_row_to_track(r) for r in rows]
        trs.sort(key=lambda t: (_guess_track_number(t.path) or 9999, t.path))
        return art, alb, trs

    def _find_best_playlist(
        self,
        conn: sqlite3.Connection,
        user: Optional[User],
        query: str,
        resolve_playlist_fn: Callable[..., List[Track]],
    ) -> Tuple[str, List[Track]]:
        nq = normalize_search(query)
        if not nq:
            return "", []
        pls = list_playlists(conn)
        visible = [
            p for p in pls
            if (user is None or user.role == "admin" or p.is_public or p.owner_id == user.id)
        ]
        best_pl = None
        best_sc = 0.0
        for p in visible:
            np = normalize_search(p.name)
            if np == nq:
                best_pl = p
                best_sc = 10.0
                break
            if nq in np:
                sc = 3.0 + len(nq) / max(1.0, float(len(np)))
            else:
                sc = difflib.SequenceMatcher(None, nq, np).ratio()
                if sc < 0.55:
                    continue
            if sc > best_sc:
                best_sc = sc
                best_pl = p
        if not best_pl:
            return "", []
        pl_obj, static_trs = get_playlist(conn, best_pl.id)
        if not pl_obj:
            return "", []
        resolved = resolve_playlist_fn(conn, pl_obj, static_trs, user=user)
        return pl_obj.name, resolved

    def handle_request(
        self,
        conn: sqlite3.Connection,
        body: Dict[str, Any],
        base_url: str,
        cache: Any,
        subsonic: Any,
        rooms: Any,
        resolve_playlist_fn: Callable[..., List[Track]],
        quick_mix_fn: Callable[..., Dict[str, Any]],
        track_to_dict_fn: Callable[[Track], Dict[str, Any]],
    ) -> Dict[str, Any]:
        req = body.get("request") or {}
        req_type = str(req.get("type") or "")
        ctx_sys = ((body.get("context") or {}).get("System") or {})
        device_id = str(((ctx_sys.get("device") or {}).get("deviceId")) or "default")
        audio_ctx = (body.get("context") or {}).get("AudioPlayer") or {}

        with self._lock:
            dev = self._get_device(device_id)

        user = self._resolve_target_user(conn)

        # --- 1. AudioPlayer & PlaybackController lifecycle events ---
        if req_type == "AudioPlayer.PlaybackStarted":
            tok = str(req.get("token") or "")
            with self._lock:
                info = self._play_tokens.get(tok)
                if info and info[0] == dev.device_id:
                    _, tidx, tpath = info
                    if 0 <= tidx < len(dev.queue) and dev.queue[tidx].path == tpath:
                        dev.index = tidx
                        dev.current_token = tok
                        dev.offset_ms = int(req.get("offsetInMilliseconds") or 0)
                        tr = dev.queue[tidx]
                    else:
                        tr = None
                else:
                    tr = dev.queue[dev.index] if 0 <= dev.index < len(dev.queue) else None
            if tr is not None:
                if record_play(conn, tr.path, user_id=user.id if user else None, client="Alexa", dedupe_seconds=15.0):
                    log_play_event(user.username if user else "local", "Alexa", tr)
                subsonic.catalog.record_now_playing(user, tr, client="Alexa")
            return {"version": "1.0", "response": {}}

        if req_type == "AudioPlayer.PlaybackNearlyFinished":
            tok = str(req.get("token") or dev.current_token)
            with self._lock:
                cur_idx = dev.index
                info = self._play_tokens.get(tok)
                if info and info[0] == dev.device_id:
                    cur_idx = info[1]
                nxt_idx = -1
                if dev.loop and 0 <= cur_idx < len(dev.queue):
                    nxt_idx = cur_idx
                elif cur_idx + 1 < len(dev.queue):
                    nxt_idx = cur_idx + 1
                elif dev.auto_dj:
                    if self._append_autodj_track(dev, cache.get_analyzed_tracks(conn)):
                        nxt_idx = len(dev.queue) - 1
                if nxt_idx >= 0:
                    directive = self._build_play_directive(
                        dev,
                        nxt_idx,
                        base_url,
                        behavior="ENQUEUE",
                        offset_ms=0,
                        expected_prev_token=tok,
                    )
                    return {"version": "1.0", "response": {"directives": [directive]}}
            return {"version": "1.0", "response": {}}

        if req_type == "AudioPlayer.PlaybackStopped":
            with self._lock:
                dev.offset_ms = max(0, int(req.get("offsetInMilliseconds") or 0))
            return {"version": "1.0", "response": {}}

        if req_type in ("AudioPlayer.PlaybackFinished", "AudioPlayer.PlaybackFailed"):
            if req_type == "AudioPlayer.PlaybackFailed":
                with self._lock:
                    if dev.index + 1 < len(dev.queue):
                        dev.index += 1
                        directive = self._build_play_directive(dev, dev.index, base_url, behavior="REPLACE_ALL", offset_ms=0)
                        return {"version": "1.0", "response": {"directives": [directive]}}
            return {"version": "1.0", "response": {}}

        if req_type == "PlaybackController.NextCommandIssued":
            return self._handle_next(conn, dev, base_url, cache, silent=True)
        if req_type == "PlaybackController.PreviousCommandIssued":
            return self._handle_prev(dev, base_url, silent=True)
        if req_type == "PlaybackController.PlayCommandIssued":
            return self._handle_resume(dev, base_url, audio_ctx, silent=True)
        if req_type == "PlaybackController.PauseCommandIssued":
            return self._handle_pause(dev, audio_ctx, silent=True)

        if req_type == "SessionEndedRequest":
            return {"version": "1.0", "response": {}}

        # --- 2. LaunchRequest ---
        if req_type == "LaunchRequest":
            # Si une sélection vient d'être envoyée depuis music.peher.fr (< 10 min, non encore lancée),
            # un simple « Alexa, ouvre ma platine » (ou une routine Voice Monkey) la démarre tout de suite !
            should_autoplay = False
            with self._lock:
                if self._staged_queue and (not self._staged_consumed) and (time.time() - self._staged_at) < 600.0:
                    should_autoplay = True
            if should_autoplay:
                res = self._start_staged_queue(dev, base_url, announce=True)
                if res is not None:
                    return res
            return self._speech_response(
                "Bienvenue sur zikPR ! Que souhaitez-vous écouter ? Un artiste, un album, une playlist, une ambiance calme ou soirée, vos favoris, ou un album surprise ?",
                end_session=False,
                reprompt="Dites par exemple : joue Daft Punk, lance une ambiance calme, ou mets un album surprise.",
                card_title="zikPR",
            )

        # --- 3. IntentRequest ---
        if req_type != "IntentRequest":
            return self._speech_response("Désolé, je n'ai pas compris cette commande.", end_session=True)

        intent = req.get("intent") or {}
        iname = str(intent.get("name") or "")

        if iname in ("AMAZON.HelpIntent",):
            return self._speech_response(
                "Avec zikPR, vous pouvez dire : joue Daft Punk, lance l'album Discovery, mets la playlist soirée, lance une ambiance calme, mets mes favoris, un album surprise, ou des titres similaires.",
                end_session=False,
                reprompt="Que voulez-vous écouter ?",
            )

        if iname in ("AMAZON.PauseIntent", "AMAZON.StopIntent", "AMAZON.CancelIntent"):
            return self._handle_pause(dev, audio_ctx, silent=(iname == "AMAZON.PauseIntent"))

        if iname == "AMAZON.ResumeIntent":
            return self._handle_resume(dev, base_url, audio_ctx, silent=True)

        if iname == "AMAZON.NextIntent":
            return self._handle_next(conn, dev, base_url, cache, silent=True)

        if iname == "AMAZON.PreviousIntent":
            return self._handle_prev(dev, base_url, silent=True)

        if iname == "AMAZON.StartOverIntent":
            with self._lock:
                if 0 <= dev.index < len(dev.queue):
                    dev.offset_ms = 0
                    d = self._build_play_directive(dev, dev.index, base_url, behavior="REPLACE_ALL", offset_ms=0)
                    return self._speech_response("", end_session=True, directives=[d])
            return self._speech_response("Aucun morceau n'est en cours de lecture.", end_session=True)

        if iname == "AMAZON.ShuffleOnIntent":
            with self._lock:
                dev.shuffle = True
                if 0 <= dev.index < len(dev.queue) - 2:
                    tail = dev.queue[dev.index + 1 :]
                    random.shuffle(tail)
                    dev.queue = dev.queue[: dev.index + 1] + tail
            return self._speech_response("Lecture aléatoire activée.", end_session=True)

        if iname == "AMAZON.ShuffleOffIntent":
            with self._lock:
                dev.shuffle = False
            return self._speech_response("Lecture aléatoire désactivée.", end_session=True)

        if iname == "AMAZON.LoopOnIntent":
            with self._lock:
                dev.loop = True
            return self._speech_response("Répétition activée.", end_session=True)

        if iname == "AMAZON.LoopOffIntent":
            with self._lock:
                dev.loop = False
            return self._speech_response("Répétition désactivée.", end_session=True)

        if iname == "PlayQueueIntent":
            res = self._start_staged_queue(dev, base_url, announce=True)
            if res is not None:
                return res
            if dev.queue:
                return self._handle_resume(dev, base_url, audio_ctx, silent=False)
            return self._speech_response(
                "Aucune sélection n'a été envoyée depuis zikPR pour le moment. Cliquez sur Envoyer vers Alexa sur le site, puis relancez-moi.",
                end_session=True,
            )

        if iname == "WhatsPlayingIntent":
            with self._lock:
                tr = dev.queue[dev.index] if 0 <= dev.index < len(dev.queue) else None
            if not tr:
                return self._speech_response("Aucun morceau n'est actuellement en lecture sur zikPR.", end_session=True)
            alb_part = f", de l'album {tr.album}" if tr.album else ""
            return self._speech_response(f"Vous écoutez {tr.title}, par {tr.artist}{alb_part}.", end_session=True)

        if iname == "PlayArtistIntent":
            q = self._slot_val(intent, "artist") or self._slot_val(intent, "query")
            if not q:
                return self._speech_response("Quel artiste souhaitez-vous écouter ?", end_session=False)
            all_rows = conn.execute("SELECT * FROM tracks").fetchall()
            all_trs = [_row_to_track(r) for r in all_rows]
            matches = search_artists(all_trs, q, limit=1)
            if not matches:
                # Fallback to track search if user said a song title
                t_matches = search_tracks(all_trs, q, limit=1)
                if t_matches:
                    seed = t_matches[0]
                    analyzed = cache.get_analyzed_tracks(conn)
                    pl = generate_similar_playlist(analyzed, [seed], target_minutes=None, target_count=25, max_per_artist=2, include_seeds=True) if seed.analyzed else [seed]
                    return self._start_queue(dev, pl or [seed], base_url, f"Je lance {seed.title} de {seed.artist}.", auto_dj=True)
                return self._speech_response(f"Je n'ai pas trouvé {q} dans votre bibliothèque.", end_session=True)
            art_name, art_tracks = matches[0]
            random.shuffle(art_tracks)
            analyzed_sub = [t for t in art_tracks[:40] if t.analyzed]
            other_sub = [t for t in art_tracks[:40] if not t.analyzed]
            ordered = (order_tracks(analyzed_sub, mode="flow") if len(analyzed_sub) >= 3 else analyzed_sub) + other_sub
            return self._start_queue(
                dev, ordered, base_url, f"Je lance {art_name} sur zikPR.", auto_dj=True, card_title=art_name
            )

        if iname == "PlayAlbumIntent":
            q = self._slot_val(intent, "album")
            if not q:
                return self._speech_response("Quel album voulez-vous écouter ?", end_session=False)
            art, alb, trs = self._find_best_album_tracks(conn, cache.get_albums_base(conn), q)
            if not trs:
                return self._speech_response(f"Je n'ai pas trouvé l'album {q}.", end_session=True)
            return self._start_queue(
                dev, trs, base_url, f"Je lance l'album {alb} de {art}.", auto_dj=False, card_title=f"{art} — {alb}"
            )

        if iname == "PlayTrackIntent":
            q = self._slot_val(intent, "query")
            if not q:
                return self._speech_response("Quel morceau voulez-vous écouter ?", end_session=False)
            all_rows = conn.execute("SELECT * FROM tracks").fetchall()
            all_trs = [_row_to_track(r) for r in all_rows]
            t_matches = search_tracks(all_trs, q, limit=1)
            if not t_matches:
                # Fallback to artist match
                a_matches = search_artists(all_trs, q, limit=1)
                if a_matches:
                    art_name, art_trs = a_matches[0]
                    random.shuffle(art_trs)
                    return self._start_queue(dev, art_trs[:40], base_url, f"Je lance {art_name}.", auto_dj=True)
                return self._speech_response(f"Je n'ai pas trouvé le morceau {q}.", end_session=True)
            seed = t_matches[0]
            analyzed = cache.get_analyzed_tracks(conn)
            queue = [seed]
            if seed.analyzed:
                sim = generate_similar_playlist(
                    analyzed, [seed], target_minutes=None, target_count=20, max_per_artist=2, include_seeds=False
                )
                queue.extend([t for t in sim if t.path != seed.path])
            return self._start_queue(
                dev, queue, base_url, f"Je lance {seed.title} de {seed.artist}.", auto_dj=True, card_title=f"{seed.artist} — {seed.title}"
            )

        if iname == "PlayPlaylistIntent":
            q = self._slot_val(intent, "playlist")
            if not q:
                return self._speech_response("Quelle playlist voulez-vous lancer ?", end_session=False)
            pname, trs = self._find_best_playlist(conn, user, q, resolve_playlist_fn)
            if not trs:
                return self._speech_response(f"Je n'ai pas trouvé la playlist {q}.", end_session=True)
            return self._start_queue(
                dev, trs, base_url, f"Je lance la playlist {pname}.", auto_dj=False, card_title=f"Playlist : {pname}"
            )

        if iname == "PlayMoodIntent":
            raw_mood = self._slot_val(intent, "mood")
            nm = normalize_search(raw_mood)
            kind = _MOOD_SYNONYMS.get(nm)
            if not kind:
                for k, v in _MOOD_SYNONYMS.items():
                    if k in nm or nm in k:
                        kind = v
                        break
            if not kind:
                kind = "calme"
            qm = quick_mix_fn(conn, kind, count=30, user=user, analyzed_tracks=cache.get_analyzed_tracks(conn))
            td_list = qm.get("tracks") or []
            if not td_list:
                return self._speech_response("Je n'ai pas trouvé assez de titres pour cette ambiance.", end_session=True)
            paths = [d["path"] for d in td_list]
            ph = ",".join("?" for _ in paths)
            by_p = {r["path"]: _row_to_track(r) for r in conn.execute(f"SELECT * FROM tracks WHERE path IN ({ph})", tuple(paths)).fetchall()}
            trs = [by_p[p] for p in paths if p in by_p]
            lbl = qm.get("label") or raw_mood or kind
            return self._start_queue(dev, trs, base_url, f"Je lance {lbl} sur zikPR.", auto_dj=True, card_title=lbl)

        if iname == "PlayFavoritesIntent":
            qm = quick_mix_fn(conn, "favorites", count=40, user=user, analyzed_tracks=cache.get_analyzed_tracks(conn))
            td_list = qm.get("tracks") or []
            if not td_list:
                return self._speech_response("Vous n'avez pas encore de morceaux favoris enregistrés.", end_session=True)
            paths = [d["path"] for d in td_list]
            ph = ",".join("?" for _ in paths)
            by_p = {r["path"]: _row_to_track(r) for r in conn.execute(f"SELECT * FROM tracks WHERE path IN ({ph})", tuple(paths)).fetchall()}
            trs = [by_p[p] for p in paths if p in by_p]
            return self._start_queue(dev, trs, base_url, "Je lance vos morceaux favoris.", auto_dj=True, card_title="Favoris zikPR")

        if iname == "SurpriseAlbumIntent":
            alb = query_random_album(conn, cache.get_albums_base(conn), user=user)
            if not alb or not alb.get("tracks"):
                return self._speech_response("Impossible de choisir un album surprise pour le moment.", end_session=True)
            paths = [d["path"] for d in alb["tracks"]]
            ph = ",".join("?" for _ in paths)
            by_p = {r["path"]: _row_to_track(r) for r in conn.execute(f"SELECT * FROM tracks WHERE path IN ({ph})", tuple(paths)).fetchall()}
            trs = [by_p[p] for p in paths if p in by_p]
            return self._start_queue(
                dev,
                trs,
                base_url,
                f"Album surprise ! Je lance {alb['album']} de {alb['artist']}.",
                auto_dj=False,
                card_title=f"🎲 {alb['artist']} — {alb['album']}",
            )

        if iname == "PlaySimilarIntent":
            with self._lock:
                cur = dev.queue[dev.index] if 0 <= dev.index < len(dev.queue) else None
            if not cur or not cur.analyzed:
                return self._speech_response("Lancez d'abord un morceau pour démarrer une radio similaire.", end_session=True)
            sim = generate_similar_playlist(
                cache.get_analyzed_tracks(conn), [cur], target_minutes=None, target_count=25, max_per_artist=2, include_seeds=False
            )
            if not sim:
                return self._speech_response("Je n'ai pas trouvé de morceaux similaires.", end_session=True)
            return self._start_queue(
                dev, sim, base_url, f"Je lance une radio similaire à {cur.title} de {cur.artist}.", auto_dj=True, card_title="Radio similaire"
            )

        return self._speech_response("Désolé, je ne connais pas encore cette commande sur zikPR.", end_session=True)

    def _handle_pause(self, dev: AlexaDeviceState, audio_ctx: Dict[str, Any], silent: bool = True) -> Dict[str, Any]:
        with self._lock:
            if audio_ctx.get("offsetInMilliseconds") is not None:
                dev.offset_ms = max(0, int(audio_ctx["offsetInMilliseconds"]))
        return self._speech_response("" if silent else "Lecture arrêtée.", end_session=True, directives=[{"type": "AudioPlayer.Stop"}])

    def _handle_resume(self, dev: AlexaDeviceState, base_url: str, audio_ctx: Dict[str, Any], silent: bool = True) -> Dict[str, Any]:
        # Si une file fraîche vient d'être envoyée depuis le web, « reprendre » la démarre directement
        with self._lock:
            fresh_staged = bool(
                self._staged_queue and (not self._staged_consumed) and (time.time() - self._staged_at) < 3600.0
            )
            no_dev_queue = not dev.queue or dev.index < 0 or dev.index >= len(dev.queue)
        if fresh_staged or (no_dev_queue and self._staged_queue):
            res = self._start_staged_queue(dev, base_url, announce=not silent)
            if res is not None:
                return res
        with self._lock:
            if not dev.queue or dev.index < 0 or dev.index >= len(dev.queue):
                return self._speech_response("Aucun morceau à reprendre sur zikPR.", end_session=True)
            off = dev.offset_ms
            if audio_ctx.get("offsetInMilliseconds") is not None:
                off = max(0, int(audio_ctx["offsetInMilliseconds"]))
            d = self._build_play_directive(dev, dev.index, base_url, behavior="REPLACE_ALL", offset_ms=off)
        return self._speech_response("" if silent else "Reprise de la lecture.", end_session=True, directives=[d])

    def _handle_next(
        self,
        conn: sqlite3.Connection,
        dev: AlexaDeviceState,
        base_url: str,
        cache: Any,
        silent: bool = True,
    ) -> Dict[str, Any]:
        with self._lock:
            if not dev.queue:
                return self._speech_response("La file de lecture est vide.", end_session=True)
            if dev.index + 1 < len(dev.queue):
                dev.index += 1
            elif dev.auto_dj and self._append_autodj_track(dev, cache.get_analyzed_tracks(conn)):
                dev.index = len(dev.queue) - 1
            elif dev.loop:
                dev.index = 0
            else:
                return self._speech_response("Fin de la file de lecture atteinte.", end_session=True, directives=[{"type": "AudioPlayer.Stop"}])
            dev.offset_ms = 0
            d = self._build_play_directive(dev, dev.index, base_url, behavior="REPLACE_ALL", offset_ms=0)
        return self._speech_response("" if silent else "", end_session=True, directives=[d])

    def _handle_prev(self, dev: AlexaDeviceState, base_url: str, silent: bool = True) -> Dict[str, Any]:
        with self._lock:
            if not dev.queue:
                return self._speech_response("La file de lecture est vide.", end_session=True)
            if dev.index > 0:
                dev.index -= 1
            dev.offset_ms = 0
            d = self._build_play_directive(dev, dev.index, base_url, behavior="REPLACE_ALL", offset_ms=0)
        return self._speech_response("" if silent else "", end_session=True, directives=[d])
