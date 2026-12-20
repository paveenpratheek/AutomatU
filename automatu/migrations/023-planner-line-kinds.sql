-- The kinds of line a design has (t-b21c8e1989), each {"id", "name", "color",
-- "dash"}: its name is what a line of it means. A line names its kind by id, in "k".
ALTER TABLE plan_design ADD COLUMN IF NOT EXISTS kinds jsonb NOT NULL DEFAULT '[]';
