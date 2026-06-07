# Chilean Fantasy — Handoff de estado (para retomar)

> Léeme primero al empezar una sesión nueva. Resume qué está hecho, qué falta y los "gotchas".

## Arquitectura
- **Supabase** = auth + datos de usuario (economía, ligas). La app usa `supabase_flutter` (cliente directo + RPC).
- **Backend FastAPI (Render, repo `backend/`)** = feed de solo-lectura del scraper (precios, puntos, posiciones). Auto-deploy desde GitHub `main`.
- **scraper_bot/** = scraper 365scores + admin Flask (localhost:5050) + scripts (rebuild, sync).
- **lib/** = app Flutter.

## Hecho y funcionando
### Backend / scraper
- Precios + `round_points` publicados J10–J14 en producción.
- `rebuild_snapshots.py --up-to N --push --push-from 10 --admin-key <K> --backend-url <url>` (redondea a int para evitar 422).
- Catchup actualiza **planteles antes** de re-scrapear (detecta canteranos).
- Página Equipos: columna **Pts/jug. Top 11**.

### Supabase (correr en SQL editor; idempotentes)
- `supabase/economy.sql`: tablas `manager_team`, `squad_holding`, `ledger`, `player_market`, `player_round_points`, `economy_config`, `round_settlement`. RLS + triggers anti-trampa. Funciones: `buy_player`, `sell_player`, `settle_round` (service_role), `draft_team` (server-side, anti-cheat), `daily_market(p_date, p_league)` (12/día heterogéneo: cuotas por posición + tiers de precio; por liga excluye fichados de esa liga).
- `supabase/leagues.sql`: `leagues` + `league_members` (uuid/auth), `create_league`, `join_league`, `my_leagues`; FK `manager_team.league_id → leagues`.
- **Sync:** `scraper_bot/supabase_sync.py all` (upsert player_market + round_points) y `settle <jornada>`. Requiere env `SUPABASE_URL` + `SUPABASE_SERVICE_KEY` (la *secret* `sb_secret_...`).

### App (Flutter, pusheado)
- Equipo real persistido: **auto-draft server-side** (`draft_team`) de 15 (2/5/5/3) dentro de $12M.
- Tira **Caja / Patrimonio / Plantel** (real desde Supabase) en pestaña Equipo.
- Holdings muestran precio + **puntos + forma reciente** (player_market.total_points/round_points).
- **11 formaciones** en **dropdown** (Alineación + 11 Ideal).
- Mercado e 11-Ideal ordenan por **precio**; "Jugadores destacados" = top 5 por **variación de precio en 5 fechas** (`price_change_5`).
- **Tienda de la liga** (pestaña Mercado): `daily_market` 12/día + botón **Fichar** (`mgr.buy`).
- Repo/controller listos para ligas: `createLeague/joinLeague/myLeagues`, `setLeague(id)`, `getOrCreateTeam`/`dailyMarket` scoped por liga.

## PENDIENTE (próximo: wiring de pantallas de ligas)
La economía YA es por-liga en el backbone, pero la app aún crea el equipo **sin liga** (league_id null = modo global). Falta:
1. Pantallas crear/unirse (`lib/src/features/leagues/create_league_screen.dart`, `add_league_screen.dart` — WIP) → llamar `repo.createLeague(nombre)` / `joinLeague(código)`; listar con `myLeagues()`.
2. Pasar el **UUID de la liga** al `LeagueHomeScreen` (hoy `LeagueHomeArgs` solo lleva `leagueName`).
3. Al entrar a una liga → **`context.read<ManagerController>().setLeague(uuid)`** → equipo, caja, draft y mercado quedan atados a esa liga.

### Otros pendientes
- Botón **Vender** en el plantel (`mgr.sell(holdingId)` ya existe).
- **Persistir la alineación** (slots/capitán/formación a Supabase; `mgr.setSlot/setCaptain/setFormation` ya existen; falta enchufar la cancha, hoy es estado local).
- Automatizar el sync (`supabase_sync.py all` + `settle N`) en el catchup.

## Gotchas / aprendizajes
- **Supabase nuevo proyecto:** hay que **prender "Enable Data API"** (Settings → Integrations → Data API), si no, PostgREST da `PGRST002`/503.
- `position` es palabra reservada → en `returns table` va con comillas `"position"`.
- `create_league/join_league` usan `auth.uid()` → **funcionan desde la app** (logueado), NO desde el SQL editor.
- daily_market sin `p_league` = global; con liga = por liga.
- Llamadas RPC con default params: pasar el arg explícito (ej. `daily_market` con `p_date`) evita PGRST202.
- `manager_team`/`squad_holding`: el saldo solo cambia vía funciones (triggers anti-trampa).
- Orden de SQL: `economy.sql` antes que `leagues.sql`; y el sync DESPUÉS de crear las columnas.

## Comandos clave
```powershell
# sync a Supabase (env SUPABASE_URL + SUPABASE_SERVICE_KEY)
cd scraper_bot; .\.venv\Scripts\python.exe supabase_sync.py all
.\.venv\Scripts\python.exe supabase_sync.py settle 14
```
```bash
# republicar snapshots a producción (admin key del backend)
python rebuild_snapshots.py --up-to 14 --push --push-from 10 --admin-key <K> --backend-url https://chilean-fantasy.onrender.com
```
