#!/usr/bin/env bash
set -eu

MODE="${1:-weekly}"
DAYS="${2:-7}"
INFRA_DIR="${DROPPY_INFRA_DIR:-/opt/droppy/infra}"

case "$DAYS" in
  ''|*[!0-9]*)
    echo "DAYS must be a positive integer" >&2
    exit 2
    ;;
esac

cd "$INFRA_DIR"

run_psql() {
  docker compose exec -T postgres psql -X -U droppy -d droppy
}

case "$MODE" in
  events)
    run_psql <<SQL
\\pset pager off
\\echo Droppy analytics: latest events
select
  created_at,
  user_id,
  event_name,
  source,
  product_id,
  metadata
from analytics_events
order by created_at desc
limit 50;
SQL
    ;;

  funnel)
    run_psql <<SQL
\\pset pager off
\\echo Droppy analytics: funnel, last $DAYS days
select
  event_name,
  count(*) as events,
  count(distinct user_id) filter (where user_id is not null) as users
from analytics_events
where created_at >= now() - interval '$DAYS days'
group by event_name
order by users desc, events desc, event_name;
SQL
    ;;

  daily)
    run_psql <<SQL
\\pset pager off
\\echo Droppy analytics: daily, last $DAYS days
select
  date_trunc('day', created_at)::date as day,
  count(*) as events,
  count(distinct user_id) filter (where user_id is not null) as active_users,
  count(distinct user_id) filter (where event_name = 'bot_start') as bot_starts,
  count(distinct user_id) filter (where event_name = 'miniapp_open') as miniapp_users,
  count(*) filter (where event_name = 'product_add') as products_added,
  count(*) filter (where event_name = 'target_set') as targets_set,
  count(*) filter (where event_name = 'product_delete') as products_deleted
from analytics_events
where created_at >= now() - interval '$DAYS days'
group by 1
order by 1;
SQL
    ;;

  weekly)
    run_psql <<SQL
\\pset pager off
\\echo Droppy analytics: summary, last $DAYS days
\\o /dev/null
create temp table period_events as
  select *
  from analytics_events
  where created_at >= now() - interval '$DAYS days';
\\o

with
started as (
  select distinct user_id from period_events where event_name = 'bot_start' and user_id is not null
),
opened as (
  select distinct user_id from period_events where event_name = 'miniapp_open' and user_id is not null
),
added as (
  select distinct user_id from period_events where event_name = 'product_add' and user_id is not null
),
targeted as (
  select distinct user_id from period_events where event_name = 'target_set' and user_id is not null
)
select
  (select count(distinct user_id) from period_events where user_id is not null) as active_users,
  (select count(*) from users where created_at >= now() - interval '$DAYS days') as new_users,
  (select count(*) from started) as bot_start_users,
  (select count(*) from opened) as miniapp_open_users,
  (select count(*) from added) as product_add_users,
  (select count(*) from targeted) as target_set_users,
  case when (select count(*) from started) = 0 then null
       else round((select count(*) from opened)::numeric * 100 / (select count(*) from started), 1)
  end as start_to_open_pct,
  case when (select count(*) from started) = 0 then null
       else round((select count(*) from added)::numeric * 100 / (select count(*) from started), 1)
  end as start_to_add_pct;

\\echo
\\echo Event breakdown
select
  event_name,
  count(*) as events,
  count(distinct user_id) filter (where user_id is not null) as users
from period_events
group by event_name
order by users desc, events desc, event_name;
SQL
    ;;

  retention)
    run_psql <<SQL
\\pset pager off
\\echo Droppy analytics: weekly retention
with first_seen as (
  select
    user_id,
    date_trunc('week', min(created_at)) as cohort_week
  from analytics_events
  where user_id is not null
  group by user_id
),
weekly_activity as (
  select distinct
    user_id,
    date_trunc('week', created_at) as active_week
  from analytics_events
  where user_id is not null
),
retention as (
  select
    f.cohort_week::date as cohort_week,
    (extract(epoch from (w.active_week - f.cohort_week)) / 604800)::int as week_number,
    count(distinct f.user_id) as active_users
  from first_seen f
  join weekly_activity w on w.user_id = f.user_id
  where w.active_week >= f.cohort_week
  group by 1, 2
)
select *
from retention
order by cohort_week, week_number;
SQL
    ;;

  *)
    echo "Usage: $0 [events|funnel|daily|weekly|retention] [days]" >&2
    exit 2
    ;;
esac
