import re
from dataclasses import dataclass

import httpx


def _norm(s: str) -> str:
    return (
        (s or "")
        .lower()
        .replace("ó", "o")
        .replace("í", "i")
        .replace("á", "a")
        .replace("é", "e")
        .replace("ú", "u")
        .strip()
    )


@dataclass(frozen=True)
class ApiSportsClient:
    api_key: str
    season: int
    league_id: int | None = None
    base_url: str = "https://v3.football.api-sports.io"

    def _headers(self) -> dict[str, str]:
        return {"x-apisports-key": self.api_key}

    async def _get(self, path: str, query: dict[str, str]):
        url = f"{self.base_url}/{path}"
        async with httpx.AsyncClient(timeout=20) as client:
            res = await client.get(url, params=query, headers=self._headers())
            res.raise_for_status()
            return res.json()

    async def resolve_chile_league_id(self) -> int:
        if self.league_id is not None:
            return self.league_id

        data = await self._get("leagues", {"country": "Chile"})
        candidates = []
        for item in data.get("response", []):
            league = item.get("league", {}) or {}
            typ = _norm(league.get("type") or "")
            name = _norm(league.get("name") or "")
            if typ != "league":
                continue
            # Preferimos Primera División (no Primera B, etc.)
            if "primera division" in name:
                seasons = item.get("seasons", []) or []
                years = {int(s.get("year")) for s in seasons if s.get("year")}
                candidates.append((league, years))

        # 1) Preferir league que tenga la temporada pedida
        for league, years in candidates:
            if self.season in years:
                return int(league["id"])
        # 2) Si no existe esa temporada, devolver el primero “Primera Division”
        if candidates:
            return int(candidates[0][0]["id"])

        raise RuntimeError("No se pudo resolver leagueId para Chile/Primera División.")

    async def leagues_chile(self):
        data = await self._get("leagues", {"country": "Chile"})
        out = []
        for item in data.get("response", []):
            league = item.get("league", {}) or {}
            seasons = item.get("seasons", []) or []
            years = sorted({int(s.get("year")) for s in seasons if s.get("year")})
            out.append(
                {
                    "id": league.get("id"),
                    "name": league.get("name"),
                    "type": league.get("type"),
                    "seasons": years,
                }
            )
        return out

    @staticmethod
    def _round_from_string(s: str | None) -> int:
        if not s:
            return 1
        m = re.findall(r"\d+", s)
        return int(m[0]) if m else 1

    async def teams(self):
        league_id = await self.resolve_chile_league_id()
        data = await self._get(
            "teams",
            {"league": str(league_id), "season": str(self.season)},
        )
        teams = []
        for item in data.get("response", []):
            t = item.get("team", {})
            teams.append(
                {
                    "id": str(t.get("id")),
                    "name": t.get("name"),
                    "shortName": (t.get("code") or "")[:4] or None,
                    "logoUrl": t.get("logo"),
                }
            )
        return teams

    async def standings(self):
        league_id = await self.resolve_chile_league_id()
        data = await self._get(
            "standings",
            {"league": str(league_id), "season": str(self.season)},
        )
        resp = data.get("response", [])
        if not resp:
            return []
        league = resp[0].get("league", {})
        standings = league.get("standings", [])
        if not standings:
            return []
        table = standings[0]
        rows = []
        for r in table:
            team = r.get("team", {})
            all_stats = r.get("all", {}) or {}
            goals = all_stats.get("goals", {}) or {}
            rows.append(
                {
                    "team": {
                        "id": str(team.get("id")),
                        "name": team.get("name"),
                        "shortName": (team.get("code") or "")[:4] or None,
                        "logoUrl": team.get("logo"),
                    },
                    "played": all_stats.get("played", 0),
                    "wins": all_stats.get("win", 0),
                    "draws": all_stats.get("draw", 0),
                    "losses": all_stats.get("lose", 0),
                    "goalsFor": (goals.get("for") or 0),
                    "goalsAgainst": (goals.get("against") or 0),
                    "points": r.get("points", 0),
                }
            )
        return rows

    async def fixtures(self, next_n: int = 20):
        league_id = await self.resolve_chile_league_id()
        data = await self._get(
            "fixtures",
            {"league": str(league_id), "season": str(self.season), "next": str(next_n)},
        )
        out = []
        for item in data.get("response", []):
            fx = item.get("fixture", {})
            teams = item.get("teams", {}) or {}
            goals = item.get("goals", {}) or {}
            league = item.get("league", {}) or {}
            out.append(
                {
                    "id": str(fx.get("id")),
                    "round": self._round_from_string(league.get("round")),
                    "kickoff": fx.get("date"),
                    "home": {
                        "id": str((teams.get("home") or {}).get("id")),
                        "name": (teams.get("home") or {}).get("name"),
                        "shortName": ((teams.get("home") or {}).get("code") or "")[:4] or None,
                        "logoUrl": (teams.get("home") or {}).get("logo"),
                    },
                    "away": {
                        "id": str((teams.get("away") or {}).get("id")),
                        "name": (teams.get("away") or {}).get("name"),
                        "shortName": ((teams.get("away") or {}).get("code") or "")[:4] or None,
                        "logoUrl": (teams.get("away") or {}).get("logo"),
                    },
                    "homeGoals": goals.get("home"),
                    "awayGoals": goals.get("away"),
                }
            )
        return out

    async def players(self, page: int = 1):
        league_id = await self.resolve_chile_league_id()
        data = await self._get(
            "players",
            {
                "league": str(league_id),
                "season": str(self.season),
                "page": str(page),
            },
        )
        out = []
        for item in data.get("response", []):
            p = item.get("player", {}) or {}
            stats_list = item.get("statistics", []) or []
            if not stats_list:
                continue
            stats = stats_list[0] or {}
            team = stats.get("team", {}) or {}
            games = stats.get("games", {}) or {}
            goals = stats.get("goals", {}) or {}
            cards = stats.get("cards", {}) or {}

            minutes = int(games.get("minutes") or 0)
            total_goals = int(goals.get("total") or 0)
            assists = int(goals.get("assists") or 0)
            yellow = int(cards.get("yellow") or 0)
            red = int(cards.get("red") or 0)
            points = total_goals * 5 + assists * 3 + (minutes // 90) - yellow - red * 3

            out.append(
                {
                    "id": str(p.get("id")),
                    "name": p.get("name"),
                    "team": {
                        "id": str(team.get("id")),
                        "name": team.get("name"),
                        "shortName": (team.get("code") or "")[:4] or None,
                        "logoUrl": team.get("logo"),
                    },
                    "position": games.get("position"),
                    "price": max(6, min(15, 6 + round(points / 8))),
                    "points": points,
                }
            )
        return out

