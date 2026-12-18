-- The Build Planner (t-4350e5719a): the architecture of built projects as
-- cards, and the designs the user makes from them. A card holds its names, a
-- few words on what it takes and gives, and the hex refs of the plan boxes
-- behind it - never their words, which stay on the canvas (t-3b259a0e93).
CREATE TABLE IF NOT EXISTS plan_card (
  id        bigserial PRIMARY KEY,
  project   text NOT NULL,
  job       text NOT NULL,
  method    text NOT NULL,
  tools     text NOT NULL DEFAULT '',
  works_on  text NOT NULL DEFAULT '',            -- database tables, documents, code
  takes     jsonb NOT NULL DEFAULT '[]',         -- ["clean tables"]
  gives     jsonb NOT NULL DEFAULT '[]',
  finds     jsonb NOT NULL DEFAULT '[]',         -- what someone looking for it would say
  boxes     jsonb NOT NULL DEFAULT '[]',         -- ["h:SpeakSQL/tm-.../6. Parse, resolve and decide"]
  added_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (project, job, method, tools)
);

-- A design keeps its own copy of every card placed in it, so a change there
-- never reaches the card it came from (t-9b763d34c1). rev goes up with every
-- save, and a save made on an older one is refused.
CREATE TABLE IF NOT EXISTS plan_design (
  id          bigserial PRIMARY KEY,
  name        text NOT NULL,
  cards       jsonb NOT NULL DEFAULT '[]',
  lines       jsonb NOT NULL DEFAULT '[]',
  rev         integer NOT NULL DEFAULT 1,
  made_at     timestamptz NOT NULL DEFAULT now(),
  saved_at    timestamptz NOT NULL DEFAULT now(),
  removed_at  timestamptz                        -- taken off the list, kept in the store
);
CREATE UNIQUE INDEX IF NOT EXISTS plan_design_name ON plan_design (lower(name)) WHERE removed_at IS NULL;
