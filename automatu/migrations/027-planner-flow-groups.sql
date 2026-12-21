-- The groups a design's flows are kept in (t-97e9ccf5c9), each {"id", "name"}. A flow names
-- its group in "g"; a group can be there before any flow is in it (t-244b4087f4).
ALTER TABLE plan_design ADD COLUMN IF NOT EXISTS groups jsonb NOT NULL DEFAULT '[]';
