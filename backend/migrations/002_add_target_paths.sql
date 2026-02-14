-- Add support for multiple target paths in CI projects
-- This allows testing multiple paths (e.g., /signin, /signinbug, /signinsmall) in a single CI run

ALTER TABLE projects ADD COLUMN IF NOT EXISTS target_paths TEXT[];

-- Add index for target_paths queries
CREATE INDEX IF NOT EXISTS idx_projects_target_paths ON projects USING GIN (target_paths);

-- Backfill existing projects: convert single target_path to target_paths array
UPDATE projects 
SET target_paths = ARRAY[target_path]
WHERE target_paths IS NULL AND target_path IS NOT NULL;
