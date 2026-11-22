-- The cloud showcase (t-0e91824235): the answers the page reads, as AutomatU
-- worked them out on the user's PC for the canvases the user chose, scrubbed,
-- and loaded by automatu ingest-showcase. A cloud AutomatU in showcase mode
-- answers from here, since NoteX, git and GitX are not there. One snapshot at a
-- time: an ingest replaces every row. The key '_meta' says what it is of.
CREATE TABLE IF NOT EXISTS showcase_answer (
  key       text PRIMARY KEY,          -- e.g. 'canvases', 'code|Project AutomatU'
  body      jsonb NOT NULL,
  loaded_at timestamptz NOT NULL DEFAULT now()
);
