-- One-time demo passes for cloud showcase mode (t-e19876826c, t-b4091b773e):
-- anyone can browse the read-only hexagon maps, while running live queries
-- requires a pass code with a run cap and sends the user an email alert.
CREATE TABLE IF NOT EXISTS demo_pass (
  code_hash     text PRIMARY KEY,
  hint          text NOT NULL,
  label         text NOT NULL,
  max_runs      integer NOT NULL DEFAULT 3 CHECK (max_runs >= 1),
  used_runs     integer NOT NULL DEFAULT 0 CHECK (used_runs >= 0),
  session_hash  text,
  created_at    timestamptz NOT NULL DEFAULT now(),
  first_used_at timestamptz,
  last_used_at  timestamptz,
  revoked_at    timestamptz
);

CREATE INDEX IF NOT EXISTS demo_pass_session_idx
  ON demo_pass (session_hash)
  WHERE session_hash IS NOT NULL;
