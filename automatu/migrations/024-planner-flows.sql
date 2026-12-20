-- The flows of a design (t-acf6c49c3e): layers, each {"id", "name"}. Which lines
-- are in one, and at which step, is kept on each line, in "f" (t-9e689d8498).
ALTER TABLE plan_design ADD COLUMN IF NOT EXISTS flows jsonb NOT NULL DEFAULT '[]';
