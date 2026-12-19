-- The regions of a design (t-f38685b4c8): named areas behind its cards, each
-- {"id", "name", "x", "y", "w", "h"}. Which cards are in one is not kept: it is
-- told by where they lie (t-e521152d53).
ALTER TABLE plan_design ADD COLUMN IF NOT EXISTS regions jsonb NOT NULL DEFAULT '[]';
