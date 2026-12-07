-- sign-in codes (hashed), one live code per email
CREATE TABLE codes (email TEXT PRIMARY KEY, hash TEXT NOT NULL, expires INTEGER NOT NULL, tries INTEGER NOT NULL DEFAULT 0, sent_at INTEGER NOT NULL);
-- code requests per IP, for rate limiting; pruned after a day
CREATE TABLE sends (ip TEXT NOT NULL, at INTEGER NOT NULL);
CREATE INDEX sends_ip_at ON sends (ip, at);
-- signed-in visitors (times in ms since epoch)
CREATE TABLE visitors (email TEXT PRIMARY KEY, first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL, visits INTEGER NOT NULL DEFAULT 1,
  country TEXT, user_agent TEXT);
-- offers of old maps from the "Punya peta lama?" form
CREATE TABLE contributions (id INTEGER PRIMARY KEY AUTOINCREMENT, created INTEGER NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL,
  org TEXT, city TEXT, year TEXT, source TEXT, message TEXT, visitor TEXT);
