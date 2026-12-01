-- A binding names a plan as well as, or instead of, one plan totem: every
-- totem labelled <Totem plan="..."> with that name is part of the plan, and
-- code is placed under all of them as one (t-6270f1ab54; NoteX 48e41d3).
ALTER TABLE binding ADD COLUMN IF NOT EXISTS plan text;
ALTER TABLE binding_log ADD COLUMN IF NOT EXISTS plan text;
