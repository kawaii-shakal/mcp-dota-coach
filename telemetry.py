import math
import statistics
import time
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field


class Fields(BaseModel):
    model_config = ConfigDict(strict=True)


class Map(Fields):
    clock_time: int = Field(ge=-3600, le=86400)
    matchid: int | str = Field()
    game_state: str = ""


class Player(Fields):
    last_hits: int | None = Field(None, ge=0, le=100000)


class Hero(Fields):
    name: str = Field(pattern=r"^npc_dota_hero_[a-z0-9_]{1,64}$")


class Packet(Fields):
    map: Map
    player: Player
    hero: Hero


@dataclass
class Observation:
    t: int
    hits: int | None
    received: float
    version: int = 1


@dataclass
class Match:
    id: str
    hero: str
    source: str
    points: list[Observation] = field(default_factory=list)
    items: dict[str, int] = field(default_factory=dict)
    complete: bool = False
    last_seen: float = float("-inf")

    profile: str | None = None
    _counts: dict | None = field(default=None, init=False, repr=False)

    def counts(self):
        if self._counts is None:
            self._counts = {
                t: r["after"] - r["before"] for t, r in self.series().items()
            }
        return self._counts

    def ingest(self, packet, items=(), now=None):
        t = packet.map.clock_time
        if self.complete or (self.points and t < self.points[-1].t):
            return False
        self._counts = None
        self.last_seen = time.monotonic() if now is None else now
        if self.points and t == self.points[-1].t:
            self.points.pop()
        self.points.append(Observation(t, packet.player.last_hits, time.time()))
        for name in items:
            self.items.setdefault(name, t)
        self.complete = packet.map.game_state == "DOTA_GAMERULES_STATE_POST_GAME"
        return True

    def info(self):
        return {
            "session_id": self.id,
            "hero": self.hero,
            "source": self.source,
            "clock": self.points[-1].t,
            "role": None,
            "complete": self.complete,
        }

    def series(self):
        # Keep only the continuous, valid suffix up to each sample.
        left = 0
        out = {}
        for i, p in enumerate(self.points):
            prev = self.points[i - 1] if i else p
            if (
                p.t < 0
                or p.hits is None
                or prev.hits is None
                or p.hits < prev.hits
                or p.t - prev.t > 30
            ):
                left = i
            while self.points[left].t < p.t - 180:
                left += 1
            a = self.points[left]
            if a.t >= 0 and p.t - a.t == 180 and a.hits is not None:
                out[p.t] = {
                    "start": a.t,
                    "end": p.t,
                    "before": a.hits,
                    "after": p.hits,
                    "rate": round((p.hits - a.hits) / 3, 2),
                    "samples": i - left + 1,
                }
        return out


def replay(end):
    match = Match("demo", "juggernaut", "synthetic")
    for t in range(0, end + 1, 10):
        hits = (
            min(t, 720) * 7 // 60
            + max(0, min(t, 900) - 720) // 15
            + max(0, t - 900) * 8 // 60
        )
        packet = Packet.model_validate(
            {
                "map": {"clock_time": t, "matchid": 0},
                "hero": {"name": "npc_dota_hero_juggernaut"},
                "player": {"last_hits": hits},
            }
        )
        match.ingest(packet, ["item_phase_boots"] if t >= 420 else [])
    return match


def analyze(match, history, window=300, now=None):
    if not match:
        return {"status": "no_active_match"}
    end = match.points[-1].t
    demo = match.source == "synthetic"
    age = (time.monotonic() if now is None else now) - match.last_seen
    stale = not demo and not match.complete and age > 10
    cohort = [
        m.counts()
        for m in history
        if m.complete
        and m.id != match.id
        and m.profile == match.profile
        and m.hero == match.hero
        and m.source == "live"
    ]
    rows = []
    for t, row in match.series().items():
        if t < end - max(window, 600):
            continue
        values = [s[t] for s in cohort if t in s]
        target = 18 if demo else statistics.median(values) if len(values) >= 3 else None
        delta = row["after"] - row["before"] - target if target is not None else None
        deficit = round(-100 * delta / target) if target else None
        rows.append(
            dict(
                **row,
                median=round(target / 3, 2) if target is not None else None,
                target=math.ceil(target) if target is not None else None,
                difference=delta,
                n=None if demo else len(values),
                deficit=deficit,
            )
        )
    current = rows[-1] if rows and rows[-1]["end"] == end else None
    worst = max(
        (r for r in rows if r["start"] >= end - window and (r["deficit"] or 0) > 0),
        key=lambda r: r["deficit"],
        default=None,
    )
    if stale:
        status = "stale"
    elif not current:
        status = "insufficient_data"
    elif current["median"] is None:
        status = "insufficient_baseline"
    elif current["difference"] < 0:
        status = "below"
    else:
        status = (
            "recovered"
            if any((r["deficit"] or 0) > 0 for r in rows if r["end"] >= end - window)
            else "on_target"
        )
    return dict(
        **match.info(),
        status=status,
        hits=match.points[-1].hits,
        age=None if demo or match.complete or age == float("inf") else round(age, 1),
        current=current,
        worst=worst,
        chart=rows,
        unit="LH/min",
        cause=None,
        baseline="synthetic median" if demo else "completed matches, same hero",
    )
