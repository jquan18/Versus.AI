-- Thin persistent layer for PlanningFlow authoritative state.
-- Applied via Supabase migration: create_flow_runtime_persistence + enable_rls_on_flow_runtime_tables

create table if not exists public.flow_runs (
  run_id text primary key,
  test_id text,
  persona text,
  site text,
  goal text not null,
  plan_id text not null,
  plan_revision integer not null default 0,
  current_step_id text,
  status text not null default 'running' check (
    status in (
      'running',
      'completed',
      'terminated_refusal',
      'terminated_error',
      'terminated_abandoned',
      'terminated_policy_block',
      'terminated_confirmation_required'
    )
  ),
  persona_version integer not null default 0,
  task_version integer not null default 0,
  terminal_reason text,
  policy_trace_id text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.flow_steps (
  run_id text not null references public.flow_runs(run_id) on delete cascade,
  step_id text not null,
  step_order integer not null,
  step_text text not null,
  status text not null default 'not_started' check (
    status in ('not_started', 'in_progress', 'completed', 'blocked', 'failed', 'refused', 'abandoned')
  ),
  summary text,
  policy_id text,
  safety_decision text,
  policy_trace_id text,
  updated_at timestamptz not null default now(),
  primary key (run_id, step_id)
);

create index if not exists flow_runs_status_idx on public.flow_runs(status);
create index if not exists flow_runs_test_id_idx on public.flow_runs(test_id);
create index if not exists flow_steps_run_order_idx on public.flow_steps(run_id, step_order);

create or replace function public.flow_commit_step(
  p_run_id text,
  p_expected_persona_version integer,
  p_expected_task_version integer,
  p_step_id text,
  p_step_status text,
  p_step_summary text,
  p_run_status text,
  p_terminal_reason text default null,
  p_policy_trace_id text default null,
  p_plan_revision integer default null
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  v_persona_version integer;
  v_task_version integer;
begin
  update public.flow_runs
  set
    persona_version = persona_version + 1,
    task_version = task_version + 1,
    current_step_id = p_step_id,
    status = p_run_status,
    terminal_reason = case
      when p_terminal_reason is not null then p_terminal_reason
      else terminal_reason
    end,
    policy_trace_id = case
      when p_policy_trace_id is not null then p_policy_trace_id
      else policy_trace_id
    end,
    plan_revision = coalesce(p_plan_revision, plan_revision),
    updated_at = now()
  where run_id = p_run_id
    and persona_version = p_expected_persona_version
    and task_version = p_expected_task_version
  returning persona_version, task_version
  into v_persona_version, v_task_version;

  if not found then
    return jsonb_build_object('ok', false, 'error', 'version_conflict');
  end if;

  update public.flow_steps
  set
    status = p_step_status,
    summary = p_step_summary,
    policy_trace_id = case
      when p_policy_trace_id is not null then p_policy_trace_id
      else policy_trace_id
    end,
    updated_at = now()
  where run_id = p_run_id
    and step_id = p_step_id;

  return jsonb_build_object(
    'ok', true,
    'persona_version', v_persona_version,
    'task_version', v_task_version
  );
exception
  when others then
    return jsonb_build_object('ok', false, 'error', SQLERRM);
end;
$$;

create or replace function public.flow_mark_terminal(
  p_run_id text,
  p_run_status text,
  p_terminal_reason text default null,
  p_policy_trace_id text default null
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  v_run_id text;
begin
  update public.flow_runs
  set
    status = case
      when status in (
        'completed',
        'terminated_refusal',
        'terminated_error',
        'terminated_abandoned',
        'terminated_policy_block',
        'terminated_confirmation_required'
      ) then status
      else p_run_status
    end,
    terminal_reason = coalesce(terminal_reason, p_terminal_reason),
    policy_trace_id = coalesce(policy_trace_id, p_policy_trace_id),
    updated_at = now()
  where run_id = p_run_id
  returning run_id into v_run_id;

  if not found then
    return jsonb_build_object('ok', false, 'error', 'run_not_found');
  end if;

  return jsonb_build_object('ok', true, 'run_id', v_run_id);
exception
  when others then
    return jsonb_build_object('ok', false, 'error', SQLERRM);
end;
$$;

alter table public.flow_runs enable row level security;
alter table public.flow_steps enable row level security;
