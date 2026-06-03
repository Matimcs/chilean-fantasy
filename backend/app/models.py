from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, Boolean, JSON, Enum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # UUID del usuario en Supabase Auth (se rellena al primer login)
    supabase_uid: Mapped[str | None] = mapped_column(String(36), unique=True, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )

    leagues_owned: Mapped[list["League"]] = relationship(back_populates="owner")


class League(Base):
    __tablename__ = "leagues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )

    owner_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    owner: Mapped["User"] = relationship(back_populates="leagues_owned")

    members: Mapped[list["LeagueMember"]] = relationship(back_populates="league")


class LeagueMember(Base):
    __tablename__ = "league_members"
    __table_args__ = (UniqueConstraint("league_id", "user_id", name="uq_league_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    league_id: Mapped[int] = mapped_column(ForeignKey("leagues.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    role: Mapped[str] = mapped_column(String(20), default="member")  # owner/member

    league: Mapped["League"] = relationship(back_populates="members")


class Entitlement(Base):
    __tablename__ = "entitlements"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_user_entitlement"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    key: Mapped[str] = mapped_column(String(40))  # e.g. "premium"
    source: Mapped[str] = mapped_column(String(20), default="iap")  # iap/admin/test
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


# ----------------------------
# Datos "oficiales" (persistidos)
# ----------------------------


class Season(Base):
    __tablename__ = "seasons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, unique=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class TeamOfficial(Base):
    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("provider", "provider_team_id", name="uq_team_provider_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(
        Enum("apisports", "365scores", name="data_provider", native_enum=True, create_constraint=False),
        default="apisports",
    )
    provider_team_id: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    short_name: Mapped[str | None] = mapped_column(String(8), nullable=True)

    # Para reemplazar logos: color por equipo
    primary_color: Mapped[str | None] = mapped_column(String(16), nullable=True)
    secondary_color: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Para testing (scrape): guardar logo oficial si viene
    logo_url: Mapped[str | None] = mapped_column(String(800), nullable=True)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class PlayerOfficial(Base):
    __tablename__ = "players"
    __table_args__ = (
        UniqueConstraint("provider", "provider_player_id", name="uq_player_provider_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(
        Enum("apisports", "365scores", name="data_provider", native_enum=True, create_constraint=False),
        default="apisports",
    )
    provider_player_id: Mapped[str] = mapped_column(String(40))

    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    position: Mapped[str | None] = mapped_column(String(10), nullable=True)  # ARQ/DEF/VOL/DEL o proveedor
    nationality: Mapped[str | None] = mapped_column(String(60), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class FixtureOfficial(Base):
    __tablename__ = "fixtures"
    __table_args__ = (
        UniqueConstraint("provider", "provider_fixture_id", name="uq_fixture_provider_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(
        Enum("apisports", "365scores", name="data_provider", native_enum=True, create_constraint=False),
        default="apisports",
    )
    provider_fixture_id: Mapped[str] = mapped_column(String(40))

    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id"))
    round: Mapped[int] = mapped_column(Integer, default=1)
    kickoff: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))

    home_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    away_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))

    home_goals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    away_goals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class PlayerFixtureStat(Base):
    __tablename__ = "player_fixture_stats"
    __table_args__ = (UniqueConstraint("fixture_id", "player_id", name="uq_fixture_player"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fixture_id: Mapped[int] = mapped_column(ForeignKey("fixtures.id"))
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"))

    minutes: Mapped[int] = mapped_column(Integer, default=0)
    goals: Mapped[int] = mapped_column(Integer, default=0)
    assists: Mapped[int] = mapped_column(Integer, default=0)
    yellow: Mapped[int] = mapped_column(Integer, default=0)
    red: Mapped[int] = mapped_column(Integer, default=0)

    points_fantasy: Mapped[int] = mapped_column(Integer, default=0)
    raw: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class PlayerPrice(Base):
    __tablename__ = "player_prices"
    __table_args__ = (UniqueConstraint("player_id", "season_id", "round", name="uq_price"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"))
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id"))
    round: Mapped[int] = mapped_column(Integer)
    price: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class StandingsSnapshot(Base):
    __tablename__ = "standings_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id"))
    round: Mapped[int | None] = mapped_column(Integer, nullable=True)
    as_of: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class StandingsRow(Base):
    __tablename__ = "standings_rows"
    __table_args__ = (UniqueConstraint("snapshot_id", "team_id", name="uq_snapshot_team"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("standings_snapshots.id"))
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))

    rank: Mapped[int] = mapped_column(Integer)
    played: Mapped[int] = mapped_column(Integer, default=0)
    wins: Mapped[int] = mapped_column(Integer, default=0)
    draws: Mapped[int] = mapped_column(Integer, default=0)
    losses: Mapped[int] = mapped_column(Integer, default=0)
    goals_for: Mapped[int] = mapped_column(Integer, default=0)
    goals_against: Mapped[int] = mapped_column(Integer, default=0)
    points: Mapped[int] = mapped_column(Integer, default=0)


# ----------------------------
# Scrapes 365Scores (guardar "tal cual")
# ----------------------------


class Scores365StandingsSnapshot(Base):
    __tablename__ = "scores365_standings_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    url: Mapped[str] = mapped_column(String(500))
    as_of: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class Scores365StandingsRow(Base):
    __tablename__ = "scores365_standings_rows"
    __table_args__ = (UniqueConstraint("snapshot_id", "rank", name="uq_scores365_snapshot_rank"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("scores365_standings_snapshots.id"))

    rank: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(160))
    logo_url: Mapped[str | None] = mapped_column(String(800), nullable=True)

    played: Mapped[int | None] = mapped_column(Integer, nullable=True)
    goals: Mapped[str | None] = mapped_column(String(40), nullable=True)  # ej: "12:8"
    goal_diff: Mapped[str | None] = mapped_column(String(20), nullable=True)  # ej: "+4"
    points: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wins: Mapped[int | None] = mapped_column(Integer, nullable=True)
    draws: Mapped[int | None] = mapped_column(Integer, nullable=True)
    losses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    next_opponent_logo_url: Mapped[str | None] = mapped_column(String(800), nullable=True)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class Scores365SquadsSnapshot(Base):
    __tablename__ = "scores365_squads_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    standings_url: Mapped[str] = mapped_column(String(500))
    round_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    as_of: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class Scores365Player(Base):
    __tablename__ = "scores365_players"
    __table_args__ = (
        UniqueConstraint("snapshot_id", "team_provider_id", "name", "shirt_number", name="uq_squad_player"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("scores365_squads_snapshots.id"))

    team_provider_id: Mapped[str] = mapped_column(String(40))  # competitor id (del team url)
    team_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    squad_url: Mapped[str | None] = mapped_column(String(520), nullable=True)
    player_url: Mapped[str | None] = mapped_column(String(520), nullable=True)
    player_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # ID numérico de 365scores

    photo_url: Mapped[str | None] = mapped_column(String(800), nullable=True)
    name: Mapped[str] = mapped_column(String(160))
    nationality: Mapped[str | None] = mapped_column(String(80), nullable=True)
    position_group: Mapped[str | None] = mapped_column(String(8), nullable=True)  # ARQ/DEF/VOL/DEL
    position_detail: Mapped[str | None] = mapped_column(String(120), nullable=True)
    shirt_number: Mapped[str | None] = mapped_column(String(10), nullable=True)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class Scores365PlayerPrice(Base):
    __tablename__ = "scores365_player_prices"
    __table_args__ = (
        UniqueConstraint("snapshot_id", "round", "player_key", name="uq_scores365_price"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("scores365_squads_snapshots.id"))
    round: Mapped[int] = mapped_column(Integer, default=1)

    # Clave estable dentro del snapshot: team_id + nombre + dorsal (si existe)
    player_key: Mapped[str] = mapped_column(String(320))

    team_provider_id: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(160))
    shirt_number: Mapped[str | None] = mapped_column(String(10), nullable=True)

    source: Mapped[str] = mapped_column(String(40), default="transfermarkt")
    market_value_text: Mapped[str | None] = mapped_column(String(80), nullable=True)
    market_value_eur: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tm_club: Mapped[str | None] = mapped_column(String(200), nullable=True)
    tm_player_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


# ----------------------------
# 365Scores — standings "tal cual" v2 (con payload JSON completo)
# ----------------------------


class Scores365PlayerRanking(Base):
    """Puntos y precio calculado por el scraper de minutos (sin Transfermarkt)."""
    __tablename__ = "scores365_player_rankings"
    __table_args__ = (UniqueConstraint("player_name", name="uq_ranking_player_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_name: Mapped[str] = mapped_column(String(160))
    player_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # ID numérico de 365scores
    pos: Mapped[str | None] = mapped_column(String(8), nullable=True)   # POR/DEF/MED/DEL
    points_total: Mapped[int] = mapped_column(Integer, default=0)
    market_price_usd: Mapped[int] = mapped_column(Integer, default=200000)
    prev_market_price_usd: Mapped[int | None] = mapped_column(Integer, nullable=True)  # precio jornada anterior
    matches_count: Mapped[int] = mapped_column(Integer, default=0)
    round_number: Mapped[int | None] = mapped_column(Integer, nullable=True)  # jornada a la que corresponden los datos
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class Scores365RoundSnapshot(Base):
    """Foto del ranking completo en el momento de publicar una jornada.
    Permite ver precios/puntos históricos y calcular varianzas reales."""
    __tablename__ = "scores365_round_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    player_name: Mapped[str] = mapped_column(String(160))
    pos: Mapped[str | None] = mapped_column(String(8), nullable=True)
    points_total: Mapped[int] = mapped_column(Integer, default=0)
    market_price_usd: Mapped[int] = mapped_column(Integer, default=200000)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class Scores365FixtureRow(Base):
    """
    Partido de Primera Division chilena (365scores).
    Se upsertea por game_id cada vez que el admin server empuja fixtures.
    """
    __tablename__ = "scores365_fixture_rows"
    __table_args__ = (UniqueConstraint("game_id", name="uq_fixture_game_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[str] = mapped_column(String(40))
    round_num: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kickoff: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    home_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    home_name: Mapped[str] = mapped_column(String(160), default="")
    away_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    away_name: Mapped[str] = mapped_column(String(160), default="")
    home_goals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    away_goals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class Standings365ScoresSnapshot(Base):
    __tablename__ = "standings_365scores_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    url: Mapped[str] = mapped_column(String(500))
    as_of: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # JSON completo (opcional)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.datetime.now(dt.UTC)
    )


class Standings365ScoresRow(Base):
    __tablename__ = "standings_365scores_rows"
    __table_args__ = (
        UniqueConstraint("snapshot_id", "rank", name="uq_365scores_snapshot_rank"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("standings_365scores_snapshots.id"))

    rank: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(160))
    logo_url: Mapped[str | None] = mapped_column(String(800), nullable=True)
    played: Mapped[int | None] = mapped_column(Integer, nullable=True)
    goals: Mapped[str | None] = mapped_column(String(40), nullable=True)  # ej: "0:0"
    goal_diff: Mapped[str | None] = mapped_column(String(20), nullable=True)
    points: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wins: Mapped[int | None] = mapped_column(Integer, nullable=True)
    draws: Mapped[int | None] = mapped_column(Integer, nullable=True)
    losses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    next_opponent_logo_url: Mapped[str | None] = mapped_column(String(800), nullable=True)

