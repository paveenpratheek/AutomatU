-- The plan boxes that cards now gone from a design cited (t-35a46c4980), so a card
-- the user brings back with undo can have its own again, and no page can make one up.
ALTER TABLE plan_design ADD COLUMN IF NOT EXISTS once jsonb NOT NULL DEFAULT '[]';
