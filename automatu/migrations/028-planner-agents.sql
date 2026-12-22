-- A design made for agents to draw in (t-b863bda6fc). Every other one is the user's own, and
-- no agent changes it; those here before agents could draw are all the user's.
ALTER TABLE plan_design ADD COLUMN IF NOT EXISTS agents boolean NOT NULL DEFAULT false;
