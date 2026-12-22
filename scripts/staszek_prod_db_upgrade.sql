-- One-time migration for staszek._prod.db.
-- Back up the database before running this script.
BEGIN IMMEDIATE;

ALTER TABLE channel ADD COLUMN pfolder TEXT;
ALTER TABLE friends ADD COLUMN pfolder TEXT;

CREATE TABLE photos (
    channel TEXT,
    file TEXT,
    count INTEGER,
    CONSTRAINT photos_pk PRIMARY KEY (channel, file)
);


COMMIT;
