-- ============================================================================
-- Chilean Fantasy — Modelo de LIGAS (Supabase)
-- ----------------------------------------------------------------------------
-- Correr en el SQL editor DESPUÉS de economy.sql. Idempotente.
-- Una liga agrupa managers; el equipo, la caja y el mercado viven DENTRO de
-- una liga (manager_team.league_id). El mercado diario (daily_market) ya usa
-- la liga para dar 12 distintos y excluir los ya fichados en esa liga.
-- ============================================================================

create extension if not exists pgcrypto;

create table if not exists public.leagues (
  id         uuid primary key default gen_random_uuid(),
  name       text not null,
  owner_id   uuid not null references auth.users(id) on delete cascade,
  join_code  text not null unique,
  created_at timestamptz not null default now()
);

create table if not exists public.league_member (
  league_id uuid not null references public.leagues(id) on delete cascade,
  user_id   uuid not null references auth.users(id) on delete cascade,
  joined_at timestamptz not null default now(),
  primary key (league_id, user_id)
);

-- Atar el equipo a una liga (FK; league_id ya existía como columna nullable).
do $$
begin
  if not exists (
    select 1 from pg_constraint where conname = 'manager_team_league_fk'
  ) then
    alter table public.manager_team
      add constraint manager_team_league_fk
      foreign key (league_id) references public.leagues(id) on delete cascade;
  end if;
end $$;

-- ── RLS ─────────────────────────────────────────────────────────────────────
alter table public.leagues       enable row level security;
alter table public.league_member enable row level security;

-- Ves una liga si sos miembro.
drop policy if exists lg_sel on public.leagues;
create policy lg_sel on public.leagues for select
  using (exists (select 1 from public.league_member m
                 where m.league_id = id and m.user_id = auth.uid()));
-- El dueño puede editar/borrar.
drop policy if exists lg_upd on public.leagues;
create policy lg_upd on public.leagues for update using (owner_id = auth.uid());
drop policy if exists lg_del on public.leagues;
create policy lg_del on public.leagues for delete using (owner_id = auth.uid());

-- Ves la membresía de las ligas en las que estás.
drop policy if exists lm_sel on public.league_member;
create policy lm_sel on public.league_member for select
  using (exists (select 1 from public.league_member m2
                 where m2.league_id = league_id and m2.user_id = auth.uid()));

-- ── Funciones ───────────────────────────────────────────────────────────────
-- Crear liga: genera un código único, agrega al creador como miembro.
create or replace function public.create_league(p_name text)
returns public.leagues language plpgsql security definer set search_path = public as $$
declare v_code text; v_row public.leagues;
begin
  if coalesce(trim(p_name), '') = '' then
    raise exception 'El nombre de la liga es obligatorio';
  end if;
  loop
    v_code := upper(substr(md5(gen_random_uuid()::text), 1, 6));
    exit when not exists (select 1 from leagues where join_code = v_code);
  end loop;
  insert into leagues (name, owner_id, join_code)
    values (trim(p_name), auth.uid(), v_code)
    returning * into v_row;
  insert into league_member (league_id, user_id) values (v_row.id, auth.uid());
  return v_row;
end; $$;

-- Unirse a una liga por código.
create or replace function public.join_league(p_code text)
returns public.leagues language plpgsql security definer set search_path = public as $$
declare v_row public.leagues;
begin
  select * into v_row from leagues where join_code = upper(trim(p_code));
  if v_row.id is null then
    raise exception 'Código de liga inválido';
  end if;
  insert into league_member (league_id, user_id)
    values (v_row.id, auth.uid())
    on conflict do nothing;
  return v_row;
end; $$;

-- Mis ligas (las que soy miembro).
create or replace function public.my_leagues()
returns setof public.leagues language sql stable set search_path = public as $$
  select l.* from leagues l
  join league_member m on m.league_id = l.id
  where m.user_id = auth.uid()
  order by l.created_at desc;
$$;

grant execute on function public.create_league(text) to authenticated;
grant execute on function public.join_league(text)   to authenticated;
grant execute on function public.my_leagues()         to authenticated;
