-- Versus.AI CI/CD Platform — Database Schema
-- Run this in Supabase SQL Editor to create the required tables.

-- Users (via GitHub OAuth)
CREATE TABLE IF NOT EXISTS users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  github_id BIGINT UNIQUE NOT NULL,
  github_username TEXT NOT NULL,
  github_avatar_url TEXT,
  github_access_token TEXT,
  email TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- Projects (each linked to a GitHub repo)
CREATE TABLE IF NOT EXISTS projects (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  github_repo TEXT NOT NULL,
  github_webhook_secret TEXT,
  github_webhook_id BIGINT,
  default_test_config JSONB,
  target_path TEXT DEFAULT '/',
  targets JSONB,
  control_target_id TEXT,
  build_command TEXT,
  start_command TEXT,
  enabled_persona_ids TEXT[],
  trigger_on_push BOOLEAN DEFAULT true,
  trigger_on_pr BOOLEAN DEFAULT true,
  trigger_on_release BOOLEAN DEFAULT true,
  trigger_branches TEXT[] DEFAULT ARRAY['main', 'master'],
  created_at TIMESTAMPTZ DEFAULT now()
);

-- CI/CD Test Runs (persisted history)
CREATE TABLE IF NOT EXISTS ci_runs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects(id) ON DELETE CASCADE,
  test_id TEXT,
  github_event TEXT,
  github_ref TEXT,
  github_sha TEXT,
  github_pr_number INTEGER,
  status TEXT DEFAULT 'queued',
  build_log TEXT,
  target_results JSONB,
  control_target_id TEXT,
  root_causes JSONB,
  agent_results JSONB,
  github_check_id BIGINT,
  github_comment_id BIGINT,
  started_at TIMESTAMPTZ DEFAULT now(),
  completed_at TIMESTAMPTZ,
  error_message TEXT
);

-- Visual baselines for regression detection (Feature 18)
CREATE TABLE IF NOT EXISTS visual_baselines (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects(id) ON DELETE CASCADE,
  persona_name TEXT NOT NULL,
  step_number INTEGER NOT NULL,
  page_url TEXT,
  screenshot_b64 TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT now(),
  UNIQUE(project_id, persona_name, step_number)
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_projects_user_id ON projects(user_id);
CREATE INDEX IF NOT EXISTS idx_ci_runs_project_id ON ci_runs(project_id);
CREATE INDEX IF NOT EXISTS idx_ci_runs_status ON ci_runs(status);
CREATE INDEX IF NOT EXISTS idx_ci_runs_github_sha ON ci_runs(github_sha);
CREATE INDEX IF NOT EXISTS idx_visual_baselines_project ON visual_baselines(project_id, persona_name);

-- RLS (Row Level Security) policies
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE ci_runs ENABLE ROW LEVEL SECURITY;

-- Service role can do everything (backend uses service key)
CREATE POLICY "Service role full access on users" ON users FOR ALL USING (true);
CREATE POLICY "Service role full access on projects" ON projects FOR ALL USING (true);
CREATE POLICY "Service role full access on ci_runs" ON ci_runs FOR ALL USING (true);
CREATE POLICY "Service role full access on visual_baselines" ON visual_baselines FOR ALL USING (true);
