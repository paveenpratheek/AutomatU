-- Independent budgets for Cloud Hex Agents and remote showcase MCP on demo passes,
-- plus ephemeral per-session hex chat state (t-ae91ac2916, t-1c7ca5ec95).
ALTER TABLE demo_pass
  ADD COLUMN IF NOT EXISTS max_agent_runs integer NOT NULL DEFAULT 3 CHECK (max_agent_runs >= 0);
ALTER TABLE demo_pass
  ADD COLUMN IF NOT EXISTS used_agent_runs integer NOT NULL DEFAULT 0 CHECK (used_agent_runs >= 0);
ALTER TABLE demo_pass
  ADD COLUMN IF NOT EXISTS max_mcp_calls integer NOT NULL DEFAULT 5 CHECK (max_mcp_calls >= 0);
ALTER TABLE demo_pass
  ADD COLUMN IF NOT EXISTS used_mcp_calls integer NOT NULL DEFAULT 0 CHECK (used_mcp_calls >= 0);
ALTER TABLE demo_pass
  ADD COLUMN IF NOT EXISTS max_mcp_chars integer NOT NULL DEFAULT 6000 CHECK (max_mcp_chars >= 0);
ALTER TABLE demo_pass
  ADD COLUMN IF NOT EXISTS used_mcp_chars integer NOT NULL DEFAULT 0 CHECK (used_mcp_chars >= 0);

CREATE TABLE IF NOT EXISTS cloud_hex_chat (
  session_hash text NOT NULL,
  canvas       text NOT NULL,
  agent        text NOT NULL,
  model        text NOT NULL,
  chosen_at    timestamptz NOT NULL DEFAULT now(),
  messages     jsonb NOT NULL DEFAULT '[]'::jsonb,
  updated_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (session_hash, canvas)
);
