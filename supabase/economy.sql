-- ============================================================================
-- Chilean Fantasy — Modelo de economía (Supabase / Postgres)
-- ----------------------------------------------------------------------------
-- Correr en el SQL editor de Supabase. Idempotente (se puede re-correr).
--
-- Arquitectura:
--   * Supabase  = datos de USUARIO (manager, plantel, caja, ledger) + auth.
--   * player_market / player_round_points = ESPEJO del feed del scraper
--     (lo upsertea el admin con la service key tras cada rebuild).
--   * El saldo SOLO cambia vía funciones (buy/sell/settle). Edición directa
--     del usuario está bloqueada por triggers (anti-trampa).
-- ============================================================================

create extension if not exists pgcrypto;

-- ── Config (tunables) ───────────────────────────────────────────────────────
create table if not exists public.economy_config (
  id                  int  primary key default 1,
  initial_budget_usd  bigint  not null default 12000000,   -- $12M
  rate_punto_usd      integer not null default 10000,       -- puntos→dinero
  squad_max           int     not null default 25,
  squad_min           int     not null default 15,
  clause_pct          numeric not null default 1.66,        -- cláusula = 166% del valor
  sell_rule           text    not null default 'market'     -- 'market' (Comunio) | 'fpl_50'
);
insert into public.economy_config (id) values (1) on conflict (id) do nothing;

-- ── Espejo del mercado (lo escribe el admin con service_role) ───────────────
create table if not exists public.player_market (
  player_id          bigint primary key,
  name               text,
  position           text,                 -- POR/DEF/MED/DEL
  team_name          text,
  current_price_usd  integer not null default 200000,
  last_round         integer,
  updated_at         timestamptz not null default now()
);
-- Puntos para mostrar en la app (se sincronizan junto al precio).
alter table public.player_market add column if not exists total_points integer not null default 0;
alter table public.player_market add column if not exists round_points integer[] not null default '{}';

-- Puntos por jugador y jornada (para el cierre puntos→dinero)
create table if not exists public.player_round_points (
  player_id bigint  not null,
  round     integer not null,
  points    integer not null default 0,
  primary key (player_id, round)
);

-- ── Tablas del manager ──────────────────────────────────────────────────────
create table if not exists public.manager_team (
  id                 uuid primary key default gen_random_uuid(),
  user_id            uuid not null references auth.users(id) on delete cascade,
  league_id          uuid,
  cash_usd           bigint  not null default 12000000,
  formation          text    not null default '4-4-2',
  captain_player_id  bigint,
  total_points       integer not null default 0,
  created_at         timestamptz not null default now(),
  unique (user_id, league_id)
);

create table if not exists public.squad_holding (
  id                  uuid primary key default gen_random_uuid(),
  manager_team_id     uuid not null references public.manager_team(id) on delete cascade,
  player_id           bigint  not null,
  purchase_price_usd  integer not null,
  purchased_round     integer,
  shield_extra_usd    integer not null default 0,
  slot                text,                 -- 'GK0','DEF1',...,'FWD2','BN0'..'BN3' o null
  created_at          timestamptz not null default now(),
  unique (manager_team_id, player_id)
);

create table if not exists public.ledger (
  id              uuid primary key default gen_random_uuid(),
  manager_team_id uuid not null references public.manager_team(id) on delete cascade,
  type            text not null,            -- buy/sell/clause_in/clause_out/points_income/shield
  player_id       bigint,
  amount_usd      bigint not null,          -- + entra, − sale
  round           integer,
  created_at      timestamptz not null default now()
);

create table if not exists public.round_settlement (
  round       integer primary key,
  settled_at  timestamptz not null default now(),
  managers    integer not null default 0
);

-- ── Triggers anti-trampa ────────────────────────────────────────────────────
-- En la creación, fuerza caja = presupuesto inicial y puntos = 0.
create or replace function public._mt_init() returns trigger
language plpgsql as $$
begin
  new.cash_usd     := (select initial_budget_usd from public.economy_config where id = 1);
  new.total_points := 0;
  return new;
end; $$;
drop trigger if exists mt_init on public.manager_team;
create trigger mt_init before insert on public.manager_team
  for each row execute function public._mt_init();

-- El usuario puede editar formacion/capitan, pero NO cash_usd ni total_points
-- (solo las funciones de economía, que setean el flag app.econ='1').
create or replace function public._mt_guard() returns trigger
language plpgsql as $$
begin
  if (new.cash_usd is distinct from old.cash_usd
      or new.total_points is distinct from old.total_points)
     and coalesce(current_setting('app.econ', true), '') <> '1' then
    raise exception 'cash_usd/total_points solo cambian vía funciones de economía';
  end if;
  return new;
end; $$;
drop trigger if exists mt_guard on public.manager_team;
create trigger mt_guard before update on public.manager_team
  for each row execute function public._mt_guard();

-- En holdings el usuario solo puede cambiar el slot (alineación); el resto y
-- los insert/delete van por funciones.
create or replace function public._holding_guard() returns trigger
language plpgsql as $$
begin
  if coalesce(current_setting('app.econ', true), '') = '1' then
    return new;
  end if;
  if new.player_id          is distinct from old.player_id
     or new.purchase_price_usd is distinct from old.purchase_price_usd
     or new.manager_team_id  is distinct from old.manager_team_id
     or new.shield_extra_usd is distinct from old.shield_extra_usd then
    raise exception 'Solo se puede cambiar el slot (alineación) directamente';
  end if;
  return new;
end; $$;
drop trigger if exists holding_guard on public.squad_holding;
create trigger holding_guard before update on public.squad_holding
  for each row execute function public._holding_guard();

-- ── RLS ─────────────────────────────────────────────────────────────────────
alter table public.player_market        enable row level security;
alter table public.player_round_points  enable row level security;
alter table public.economy_config        enable row level security;
alter table public.manager_team          enable row level security;
alter table public.squad_holding         enable row level security;
alter table public.ledger                enable row level security;
-- Interna: solo la función settle_round (security definer) la toca → sin policies.
alter table public.round_settlement      enable row level security;

-- Mercado y config: lectura pública; escritura solo service_role (bypassa RLS).
drop policy if exists pm_read  on public.player_market;
create policy pm_read  on public.player_market       for select using (true);
drop policy if exists prp_read on public.player_round_points;
create policy prp_read on public.player_round_points for select using (true);
drop policy if exists cfg_read on public.economy_config;
create policy cfg_read on public.economy_config      for select using (true);

-- manager_team: el dueño puede ver/crear/editar(formación,capitán)/borrar su equipo.
drop policy if exists mt_sel on public.manager_team;
create policy mt_sel on public.manager_team for select using (user_id = auth.uid());
drop policy if exists mt_ins on public.manager_team;
create policy mt_ins on public.manager_team for insert with check (user_id = auth.uid());
drop policy if exists mt_upd on public.manager_team;
create policy mt_upd on public.manager_team for update using (user_id = auth.uid());
drop policy if exists mt_del on public.manager_team;
create policy mt_del on public.manager_team for delete using (user_id = auth.uid());

-- squad_holding: SELECT y UPDATE(slot) del dueño. INSERT/DELETE solo por funciones.
drop policy if exists sh_sel on public.squad_holding;
create policy sh_sel on public.squad_holding for select
  using (exists (select 1 from public.manager_team m
                 where m.id = manager_team_id and m.user_id = auth.uid()));
drop policy if exists sh_upd on public.squad_holding;
create policy sh_upd on public.squad_holding for update
  using (exists (select 1 from public.manager_team m
                 where m.id = manager_team_id and m.user_id = auth.uid()));

-- ledger: solo lectura del dueño (lo escriben las funciones).
drop policy if exists lg_sel on public.ledger;
create policy lg_sel on public.ledger for select
  using (exists (select 1 from public.manager_team m
                 where m.id = manager_team_id and m.user_id = auth.uid()));

-- ── Helpers ─────────────────────────────────────────────────────────────────
-- Valor de venta según la regla configurada.
create or replace function public.sell_value(p_player bigint, p_purchase integer)
returns bigint language sql stable set search_path = public as $$
  select case (select sell_rule from economy_config where id = 1)
    when 'fpl_50' then
      p_purchase + floor(greatest(0,
        coalesce((select current_price_usd from player_market where player_id = p_player), p_purchase) - p_purchase) / 2)::bigint
    else
      coalesce((select current_price_usd from player_market where player_id = p_player), p_purchase)::bigint
  end;
$$;

-- Cláusula de un holding = valor_actual * clause_pct + blindaje (>= valor_actual).
create or replace function public.clause_usd(p_holding uuid)
returns bigint language sql stable set search_path = public as $$
  select greatest(pm.current_price_usd,
                  round(pm.current_price_usd * c.clause_pct)::bigint) + sh.shield_extra_usd
  from squad_holding sh
  join player_market pm on pm.player_id = sh.player_id
  cross join economy_config c
  where sh.id = p_holding and c.id = 1;
$$;

-- ── Función: comprar jugador (a valor de mercado) ───────────────────────────
create or replace function public.buy_player(p_manager uuid, p_player bigint, p_slot text default null)
returns void language plpgsql security definer set search_path = public as $$
declare v_price integer; v_round integer; v_cash bigint; v_size int;
begin
  if not exists (select 1 from manager_team m where m.id = p_manager and m.user_id = auth.uid()) then
    raise exception 'No autorizado';
  end if;
  select current_price_usd, last_round into v_price, v_round from player_market where player_id = p_player;
  if v_price is null then raise exception 'Jugador sin precio en el mercado'; end if;
  if exists (select 1 from squad_holding where manager_team_id = p_manager and player_id = p_player) then
    raise exception 'Ya tienes a ese jugador';
  end if;
  select cash_usd into v_cash from manager_team where id = p_manager for update;
  if v_cash < v_price then raise exception 'Saldo insuficiente'; end if;
  select count(*) into v_size from squad_holding where manager_team_id = p_manager;
  if v_size >= (select squad_max from economy_config where id = 1) then
    raise exception 'Plantel lleno';
  end if;

  perform set_config('app.econ', '1', true);
  insert into squad_holding (manager_team_id, player_id, purchase_price_usd, purchased_round, slot)
    values (p_manager, p_player, v_price, v_round, p_slot);
  update manager_team set cash_usd = cash_usd - v_price where id = p_manager;
  insert into ledger (manager_team_id, type, player_id, amount_usd, round)
    values (p_manager, 'buy', p_player, -v_price, v_round);
end; $$;

-- ── Función: vender jugador ─────────────────────────────────────────────────
create or replace function public.sell_player(p_holding uuid)
returns void language plpgsql security definer set search_path = public as $$
declare v_mgr uuid; v_player bigint; v_purchase integer; v_value bigint; v_round integer;
begin
  select sh.manager_team_id, sh.player_id, sh.purchase_price_usd
    into v_mgr, v_player, v_purchase
  from squad_holding sh where sh.id = p_holding;
  if v_mgr is null then raise exception 'Holding inexistente'; end if;
  if not exists (select 1 from manager_team m where m.id = v_mgr and m.user_id = auth.uid()) then
    raise exception 'No autorizado';
  end if;
  v_value := public.sell_value(v_player, v_purchase);
  select last_round into v_round from player_market where player_id = v_player;

  perform set_config('app.econ', '1', true);
  update manager_team
     set cash_usd          = cash_usd + v_value,
         captain_player_id  = nullif(captain_player_id, v_player)
   where id = v_mgr;
  delete from squad_holding where id = p_holding;
  insert into ledger (manager_team_id, type, player_id, amount_usd, round)
    values (v_mgr, 'sell', v_player, v_value, v_round);
end; $$;

-- ── Función: cierre de jornada (puntos→dinero) — SOLO service_role ──────────
create or replace function public.settle_round(p_round integer)
returns integer language plpgsql security definer set search_path = public as $$
declare v_rate integer; v_n int := 0; r record;
begin
  if coalesce(auth.role(), '') <> 'service_role' then
    raise exception 'Solo service_role puede cerrar jornada';
  end if;
  if exists (select 1 from round_settlement where round = p_round) then
    raise exception 'La jornada % ya fue cerrada', p_round;
  end if;
  select rate_punto_usd into v_rate from economy_config where id = 1;

  perform set_config('app.econ', '1', true);
  for r in
    select m.id as mgr,
           coalesce(sum(prp.points
             * case when sh.player_id = m.captain_player_id then 2 else 1 end), 0) as pts
    from manager_team m
    join squad_holding sh
      on sh.manager_team_id = m.id and sh.slot is not null and sh.slot not like 'BN%'
    join player_round_points prp
      on prp.player_id = sh.player_id and prp.round = p_round
    group by m.id
  loop
    update manager_team
       set cash_usd     = cash_usd + r.pts * v_rate,
           total_points = total_points + r.pts
     where id = r.mgr;
    insert into ledger (manager_team_id, type, amount_usd, round)
      values (r.mgr, 'points_income', r.pts * v_rate, p_round);
    v_n := v_n + 1;
  end loop;

  insert into round_settlement (round, managers) values (p_round, v_n);
  return v_n;
end; $$;

-- ── Función: draft inicial 100% server-side (anti-cheat) ────────────────────
-- Arma y persiste un 15 (2 POR/5 DEF/5 MED/3 DEL) dentro del presupuesto. La
-- SELECCIÓN y el control de saldo ocurren en el servidor: la app solo la llama.
-- Solo corre si el equipo está vacío.
create or replace function public.draft_team(p_manager uuid)
returns integer language plpgsql security definer set search_path = public as $$
declare
  v_cash       bigint;
  v_round      integer;
  v_slots_left int := 15;
  v_plan       text[] := array['POR','POR','DEF','DEF','DEF','DEF','DEF',
                               'MED','MED','MED','MED','MED','DEL','DEL','DEL'];
  v_pos        text;
  v_target     bigint;
  v_pid        bigint;
  v_price      integer;
  v_count      int := 0;
begin
  if not exists (select 1 from manager_team m where m.id = p_manager and m.user_id = auth.uid()) then
    raise exception 'No autorizado';
  end if;
  if exists (select 1 from squad_holding where manager_team_id = p_manager) then
    raise exception 'El equipo ya tiene jugadores';
  end if;
  select cash_usd into v_cash from manager_team where id = p_manager for update;
  select max(last_round) into v_round from player_market;

  perform set_config('app.econ', '1', true);
  foreach v_pos in array v_plan loop
    v_pid := null;
    v_target := v_cash / greatest(v_slots_left, 1);
    -- entre los 5 jugadores de esa posición más cercanos al precio objetivo
    -- (asequibles y no fichados), elegir uno al azar.
    select c.player_id, c.current_price_usd into v_pid, v_price
    from (
      select pm.player_id, pm.current_price_usd
      from player_market pm
      where pm.position = v_pos
        and pm.current_price_usd <= v_cash
        and not exists (select 1 from squad_holding sh
                        where sh.manager_team_id = p_manager and sh.player_id = pm.player_id)
      order by abs(pm.current_price_usd - v_target)
      limit 5
    ) c
    order by random()
    limit 1;

    if v_pid is null then
      continue;  -- sin opción asequible para esa posición
    end if;

    insert into squad_holding (manager_team_id, player_id, purchase_price_usd, purchased_round)
      values (p_manager, v_pid, v_price, v_round);
    update manager_team set cash_usd = cash_usd - v_price where id = p_manager;
    insert into ledger (manager_team_id, type, player_id, amount_usd, round)
      values (p_manager, 'buy', v_pid, -v_price, v_round);

    v_cash := v_cash - v_price;
    v_slots_left := v_slots_left - 1;
    v_count := v_count + 1;
  end loop;
  return v_count;
end; $$;

-- ── Mercado diario rotativo (random pero heterogéneo) ──────────────────────────
-- 12 jugadores por día: cuotas por posición y por rango de precio (tier alto/medio/
-- bajo dentro de cada posición), con semilla estable por fecha. Mismos 12 para todos
-- ese día; cambian al día siguiente. (Matias 2026-06-05)
create or replace function public.daily_market(
  p_date date default current_date,
  p_league uuid default null
)
returns table (
  player_id         bigint,
  name              text,
  "position"        text,
  team_name         text,
  current_price_usd integer,
  total_points      integer
) language plpgsql as $$
begin
  -- semilla en [0,1) estable por día Y por liga (cada liga sus propios 12)
  perform setseed(
    (abs(extract(epoch from p_date)::bigint + hashtext(coalesce(p_league::text, 'global')))
       % 100000)::double precision / 100000.0);
  return query
  with ranked as (
    select pm.player_id, pm.name, pm.position, pm.team_name,
           pm.current_price_usd, pm.total_points,
           ntile(3) over (partition by pm.position order by pm.current_price_usd) as tier
    from public.player_market pm
    -- en una liga, solo libres: excluir jugadores ya fichados por managers de esa liga
    where p_league is null or not exists (
      select 1 from public.squad_holding sh
      join public.manager_team mt on mt.id = sh.manager_team_id
      where sh.player_id = pm.player_id and mt.league_id = p_league
    )
  ),
  plan(pos, tier, n) as (
    values ('POR',3,1),('POR',1,1),
           ('DEF',3,1),('DEF',2,2),('DEF',1,1),
           ('MED',3,1),('MED',2,2),('MED',1,1),
           ('DEL',3,1),('DEL',1,1)
  ),
  picks as (
    select r.player_id, r.name, r.position, r.team_name, r.current_price_usd,
           r.total_points, r.tier,
           row_number() over (partition by r.position, r.tier order by random()) as rn
    from ranked r
  )
  select p.player_id, p.name, p.position, p.team_name, p.current_price_usd, p.total_points
  from picks p
  join plan pl on pl.pos = p.position and pl.tier = p.tier and p.rn <= pl.n;
end; $$;

-- Permisos sobre las funciones
revoke all on function public.settle_round(integer) from public, anon, authenticated;
grant execute on function public.draft_team(uuid) to authenticated;
grant execute on function public.daily_market(date) to authenticated, anon;
grant execute on function public.buy_player(uuid, bigint, text) to authenticated;
grant execute on function public.sell_player(uuid)             to authenticated;
grant execute on function public.sell_value(bigint, integer)   to authenticated;
grant execute on function public.clause_usd(uuid)              to authenticated;
