-- Optional per-pass session unlock duration override in seconds; NULL falls
-- back to AUTOMATU_PASS_TTL_HOURS (default 1 hour / 3600 s).
ALTER TABLE demo_pass
  ADD COLUMN IF NOT EXISTS ttl_seconds integer CHECK (ttl_seconds IS NULL OR ttl_seconds >= 1);
