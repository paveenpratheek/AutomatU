-- The tunnels of a design (t-deb71e8186), each {"id", "name", "ends": [{"x","y"},{"x","y"}]}.
-- A line through one names it in "t" and the end it goes in by in "e"; until it is
-- joined at the other, its "b" is empty and "n" tells it from others like it.
ALTER TABLE plan_design ADD COLUMN IF NOT EXISTS tunnels jsonb NOT NULL DEFAULT '[]';
