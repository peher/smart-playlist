"""Blind Test (Musical Quiz) engine for solo and synchronized multiplayer rooms."""

from __future__ import annotations

import difflib
import random
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .auth import User
from .db import normalize_search

QUIZ_TTL_SEC = 3600.0 * 2


def _clean_for_match(text: str, strip_parens: bool = True) -> str:
    s = str(text or "")
    if strip_parens:
        s = re.sub(r"\s*[\(\[].*?[\)\]]", " ", s)
    s = normalize_search(s)
    s = re.sub(r"\b(feat|ft|featuring)\b.*$", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    s = re.sub(r"^(the|le|la|les|l)\s+", "", s).strip()
    return s


def fuzzy_match_answer(guess_raw: str, target_raw: str) -> bool:
    """Forgiving French/English fuzzy match tolerant to accents, articles, and typos."""
    g = _clean_for_match(guess_raw, strip_parens=False)
    t = _clean_for_match(target_raw, strip_parens=True)
    if not g or not t or len(g) < 2:
        return False
    if g == t:
        return True
    # Substring check when target is reasonably distinctive (e.g. player typed "artist title")
    if len(t) >= 4 and (f" {t} " in f" {g} "):
        return True
    if difflib.SequenceMatcher(None, g, t).ratio() >= 0.78:
        return True
    # Sliding token window so typing "Daft Punk Around the World" matches both artist and title
    g_toks = g.split()
    t_toks = t.split()
    if len(g_toks) > len(t_toks) and len(t_toks) >= 1:
        win = len(t_toks)
        for i in range(len(g_toks) - win + 1):
            sub = " ".join(g_toks[i : i + win])
            if len(sub) >= 3 and difflib.SequenceMatcher(None, sub, t).ratio() >= 0.80:
                return True
    return False


def _player_id(user: Optional[User]) -> Tuple[str, str, str]:
    if user is None:
        return "solo", "local", "Local"
    return f"u:{user.id}", user.username, user.display_name or user.username


@dataclass
class QuizRound:
    index: int
    track: Dict[str, Any]
    clip_start: float
    started_at: float = 0.0
    revealed_at: float = 0.0
    # player_key -> {"artist": bool, "title": bool, "points": int}
    found: Dict[str, Dict[str, Any]] = field(default_factory=dict)


@dataclass
class QuizGame:
    id: str
    room_id: str  # "" for solo game
    host_key: str
    host_name: str
    clip_sec: int
    rounds: List[QuizRound]
    current_round: int = 0
    phase: str = "playing"  # "playing" | "reveal" | "finished"
    players: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    version: int = 1
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


class QuizManager:
    """Thread-safe Blind Test manager with anti-spoiler streaming and long-polling."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._games: Dict[str, QuizGame] = {}
        self._room_to_quiz: Dict[str, str] = {}

    def _bump(self, game: QuizGame, now: Optional[float] = None) -> None:
        game.version += 1
        game.updated_at = now if now is not None else time.time()
        self._cond.notify_all()

    def _cleanup(self, now: float) -> None:
        stale = [qid for qid, g in self._games.items() if (now - g.updated_at) > QUIZ_TTL_SEC]
        for qid in stale:
            g = self._games.pop(qid, None)
            if g and g.room_id and self._room_to_quiz.get(g.room_id) == qid:
                self._room_to_quiz.pop(g.room_id, None)

    def _touch_player(self, game: QuizGame, user: Optional[User]) -> str:
        pkey, uname, dname = _player_id(user)
        if pkey not in game.players:
            game.players[pkey] = {
                "key": pkey,
                "username": uname,
                "display_name": dname,
                "score": 0,
                "artists_found": 0,
                "titles_found": 0,
            }
        return pkey

    def _advance_timers(self, game: QuizGame, now: float) -> bool:
        if game.phase != "playing" or game.current_round >= len(game.rounds):
            return False
        rnd = game.rounds[game.current_round]
        elapsed = now - rnd.started_at
        if elapsed >= game.clip_sec:
            game.phase = "reveal"
            rnd.revealed_at = now
            self._bump(game, now)
            return True
        return False

    def _serialize(self, game: QuizGame, user: Optional[User], now: float) -> Dict[str, Any]:
        pkey, _, _ = _player_id(user)
        rnd = game.rounds[game.current_round] if 0 <= game.current_round < len(game.rounds) else None
        is_host = (user is None) or (user.role == "admin") or (pkey == game.host_key)

        leaderboard = sorted(
            [
                {
                    "username": p["username"],
                    "display_name": p["display_name"],
                    "score": p["score"],
                    "artists_found": p["artists_found"],
                    "titles_found": p["titles_found"],
                }
                for p in game.players.values()
            ],
            key=lambda x: (-x["score"], -x["titles_found"], x["username"]),
        )

        round_payload: Optional[Dict[str, Any]] = None
        if rnd is not None:
            my_found = rnd.found.get(pkey, {"artist": False, "title": False, "points": 0})
            elapsed = max(0.0, now - rnd.started_at) if game.phase == "playing" else float(game.clip_sec)
            rem = max(0.0, float(game.clip_sec) - elapsed) if game.phase == "playing" else 0.0
            round_payload = {
                "index": rnd.index,
                "total": len(game.rounds),
                "clip_start": rnd.clip_start,
                "clip_sec": game.clip_sec,
                "started_at": round(rnd.started_at, 3),
                "elapsed": round(elapsed, 2),
                "remaining": round(rem, 2),
                "audio_url": f"/api/quiz/{game.id}/audio/{rnd.index}",
                "my_found": {
                    "artist": bool(my_found.get("artist")),
                    "title": bool(my_found.get("title")),
                    "points": int(my_found.get("points") or 0),
                },
                "found_by": [
                    {
                        "display_name": game.players[pk]["display_name"],
                        "artist": bool(fv.get("artist")),
                        "title": bool(fv.get("title")),
                        "points": int(fv.get("points") or 0),
                    }
                    for pk, fv in rnd.found.items()
                    if pk in game.players and (fv.get("artist") or fv.get("title"))
                ],
                # Reveal answer strictly when round is in reveal/finished phase (never while playing!)
                "answer": rnd.track if game.phase in ("reveal", "finished") else None,
            }

        history = [
            {
                "index": r.index,
                "artist": r.track.get("artist", ""),
                "title": r.track.get("title", ""),
                "album": r.track.get("album", ""),
                "year": r.track.get("year"),
                "path": r.track.get("path", ""),
            }
            for r in game.rounds[: (game.current_round + 1 if game.phase in ("reveal", "finished") else game.current_round)]
        ]

        return {
            "id": game.id,
            "room_id": game.room_id,
            "host_name": game.host_name,
            "is_host": is_host,
            "phase": game.phase,
            "current_round": game.current_round,
            "total_rounds": len(game.rounds),
            "clip_sec": game.clip_sec,
            "round": round_payload,
            "leaderboard": leaderboard,
            "history": history,
            "version": game.version,
            "server_ts": round(now, 4),
        }

    def start_quiz(
        self,
        user: Optional[User],
        candidate_tracks: List[Dict[str, Any]],
        num_rounds: int = 10,
        clip_sec: int = 25,
        room_id: str = "",
    ) -> Tuple[int, Dict[str, Any]]:
        now = time.time()
        valid = [
            t
            for t in candidate_tracks
            if (t.get("artist") or "").strip()
            and (t.get("title") or "").strip()
            and float(t.get("duration") or 0.0) >= 20.0
        ]
        if len(valid) < 2:
            return 400, {"error": "Pas assez de morceaux valides pour lancer un Blind Test avec ces filtres."}

        rng = random.Random()
        rng.shuffle(valid)
        # Prefer artist diversity across rounds
        chosen: List[Dict[str, Any]] = []
        seen_art: set[str] = set()
        want = max(2, min(20, int(num_rounds)))
        c_sec = max(12, min(45, int(clip_sec)))
        for t in valid:
            ak = normalize_search(t.get("artist", ""))
            if ak in seen_art and len(valid) > want * 2:
                continue
            chosen.append(t)
            seen_art.add(ak)
            if len(chosen) >= want:
                break
        if len(chosen) < want:
            seen_p = {t["path"] for t in chosen}
            for t in valid:
                if t["path"] not in seen_p:
                    chosen.append(t)
                    if len(chosen) >= want:
                        break

        rounds: List[QuizRound] = []
        for idx, tr in enumerate(chosen):
            dur = float(tr.get("duration") or 120.0)
            max_start = max(0.0, dur - c_sec - 4.0)
            if max_start > 10.0:
                start_s = round(min(max_start, max(6.0, dur * rng.uniform(0.22, 0.52))), 1)
            else:
                start_s = 0.0
            rounds.append(QuizRound(index=idx, track=tr, clip_start=start_s))

        rounds[0].started_at = now
        pkey, _, dname = _player_id(user)
        qid = secrets.token_hex(4)
        with self._lock:
            self._cleanup(now)
            game = QuizGame(
                id=qid,
                room_id=(room_id or "").strip(),
                host_key=pkey,
                host_name=dname,
                clip_sec=c_sec,
                rounds=rounds,
                current_round=0,
                phase="playing",
                created_at=now,
                updated_at=now,
            )
            self._touch_player(game, user)
            self._games[qid] = game
            if game.room_id:
                self._room_to_quiz[game.room_id] = qid
            self._cond.notify_all()
            return 200, self._serialize(game, user, now)

    def get_room_quiz_id(self, room_id: str) -> Optional[str]:
        with self._lock:
            qid = self._room_to_quiz.get(room_id)
            if qid and qid in self._games:
                return qid
            return None

    def get_quiz(
        self,
        quiz_id: str,
        user: Optional[User],
        since_version: Optional[int] = None,
        wait_sec: float = 0.0,
    ) -> Optional[Dict[str, Any]]:
        with self._lock:
            game = self._games.get(quiz_id)
            if not game:
                return None
            now = time.time()
            self._touch_player(game, user)
            self._advance_timers(game, now)

            if since_version is not None and game.version <= since_version and wait_sec > 0:
                deadline = time.monotonic() + min(12.0, max(0.0, wait_sec))
                while True:
                    game = self._games.get(quiz_id)
                    if not game:
                        return None
                    now = time.time()
                    self._advance_timers(game, now)
                    if game.version > since_version:
                        break
                    rem = deadline - time.monotonic()
                    if rem <= 0:
                        break
                    step = min(rem, 1.5)
                    if game.phase == "playing" and game.current_round < len(game.rounds):
                        rnd = game.rounds[game.current_round]
                        to_end = max(0.2, game.clip_sec - (now - rnd.started_at) + 0.1)
                        step = min(step, to_end)
                    self._cond.wait(timeout=step)
                game = self._games.get(quiz_id)
                if not game:
                    return None
                now = time.time()
                self._advance_timers(game, now)

            return self._serialize(game, user, now)

    def get_round_audio_path(self, quiz_id: str, round_idx: int) -> Optional[str]:
        with self._lock:
            game = self._games.get(quiz_id)
            if not game:
                return None
            if round_idx < 0 or round_idx >= len(game.rounds):
                return None
            # Only serve current or already-played rounds (prevent peeking ahead!)
            if round_idx > game.current_round:
                return None
            return str(game.rounds[round_idx].track.get("path") or "") or None

    def submit_guess(self, quiz_id: str, user: Optional[User], guess_text: str) -> Tuple[int, Dict[str, Any]]:
        now = time.time()
        with self._lock:
            game = self._games.get(quiz_id)
            if not game:
                return 404, {"error": "Partie de Blind Test introuvable."}
            self._advance_timers(game, now)
            pkey = self._touch_player(game, user)
            if game.phase != "playing" or game.current_round >= len(game.rounds):
                return 200, {
                    "matched_artist": False,
                    "matched_title": False,
                    "points_added": 0,
                    "quiz": self._serialize(game, user, now),
                }

            rnd = game.rounds[game.current_round]
            rec = rnd.found.setdefault(pkey, {"artist": False, "title": False, "points": 0})
            tr = rnd.track
            new_artist = (not rec["artist"]) and fuzzy_match_answer(guess_text, tr.get("artist", ""))
            new_title = (not rec["title"]) and fuzzy_match_answer(guess_text, tr.get("title", ""))

            pts_added = 0
            rem_ratio = max(0.0, min(1.0, (game.clip_sec - (now - rnd.started_at)) / max(1.0, float(game.clip_sec))))
            speed_bonus = int(round(50 * rem_ratio))
            if new_artist:
                rec["artist"] = True
                pts_added += 100 + speed_bonus
                game.players[pkey]["artists_found"] += 1
            if new_title:
                rec["title"] = True
                pts_added += 100 + speed_bonus
                game.players[pkey]["titles_found"] += 1
            if (new_artist or new_title) and rec["artist"] and rec["title"]:
                # Combo bonus once both artist & title are found
                pts_added += 50

            if pts_added > 0:
                rec["points"] += pts_added
                game.players[pkey]["score"] += pts_added
                # If solo game (or all players found both), reveal immediately!
                if len(game.players) == 1 and rec["artist"] and rec["title"]:
                    game.phase = "reveal"
                    rnd.revealed_at = now
                elif len(game.players) > 1 and all(
                    rnd.found.get(pk, {}).get("artist") and rnd.found.get(pk, {}).get("title")
                    for pk in game.players
                ):
                    game.phase = "reveal"
                    rnd.revealed_at = now
                self._bump(game, now)

            return 200, {
                "matched_artist": new_artist,
                "matched_title": new_title,
                "points_added": pts_added,
                "quiz": self._serialize(game, user, now),
            }

    def reveal_or_next(self, quiz_id: str, user: Optional[User], action: str = "next") -> Tuple[int, Dict[str, Any]]:
        now = time.time()
        with self._lock:
            game = self._games.get(quiz_id)
            if not game:
                return 404, {"error": "Partie de Blind Test introuvable."}
            pkey = self._touch_player(game, user)
            is_host = (user is None) or (user.role == "admin") or (pkey == game.host_key)
            if not is_host:
                return 403, {"error": "Seul l'organisateur du Blind Test peut passer la manche."}

            if action == "reveal":
                if game.phase == "playing" and game.current_round < len(game.rounds):
                    game.phase = "reveal"
                    game.rounds[game.current_round].revealed_at = now
                    self._bump(game, now)
                return 200, self._serialize(game, user, now)

            # action == "next"
            if game.current_round + 1 < len(game.rounds):
                game.current_round += 1
                game.phase = "playing"
                game.rounds[game.current_round].started_at = now
            else:
                game.phase = "finished"
            self._bump(game, now)
            return 200, self._serialize(game, user, now)
