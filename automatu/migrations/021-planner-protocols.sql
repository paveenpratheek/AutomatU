-- The protocols a library card is joined through (t-9d737027b0), each
-- {"id", "kind": "MCP" or "A2A", "type", "tools", "bearer", "token"}. token is
-- where a bearer token is kept, never the token (t-15abc68b56). A design's
-- cards hold their own in plan_design.cards.
ALTER TABLE plan_card ADD COLUMN IF NOT EXISTS protocols jsonb NOT NULL DEFAULT '[]';
