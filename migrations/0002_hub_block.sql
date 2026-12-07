-- geoai.id (the GEOAI back-office) can block a signed-in address through the hub API (src/hub.js).
-- While blocked_at is set the address cannot ask for or verify a code, and its pass reads as signed out.
ALTER TABLE visitors ADD COLUMN blocked_at INTEGER;
ALTER TABLE visitors ADD COLUMN blocked_reason TEXT;
-- contributions is an outbox for the hub: geoai.id pulls them oldest first and the ack deletes them.
CREATE INDEX contributions_created ON contributions (created, id);
CREATE INDEX contributions_email ON contributions (email);
