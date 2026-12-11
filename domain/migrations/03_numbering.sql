-- Current catalog-leaf and immutable revision evidence.
CREATE TABLE numbering (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    bridge TEXT NOT NULL REFERENCES translations(code) CHECK (length(bridge) BETWEEN 1 AND 500),
    publisher TEXT NOT NULL CHECK (length(publisher) BETWEEN 1 AND 500),
    serial TEXT NOT NULL CHECK (length(serial) BETWEEN 1 AND 500),
    edition INTEGER NOT NULL CHECK (edition BETWEEN 1 AND 99),
    page INTEGER NOT NULL CHECK (page BETWEEN 1 AND 3000),
    bridge_seen INTEGER NOT NULL CHECK (bridge_seen BETWEEN 1 AND 1000000),
    valid_from INTEGER NOT NULL CHECK (valid_from BETWEEN 19000101 AND 21000101)
);
CREATE INDEX numbering_lookup
    ON numbering (bridge, withdrawn, code);
CREATE TABLE numbering_revisions (
    code TEXT NOT NULL
        REFERENCES numbering(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER numbering_revision_increments
BEFORE UPDATE ON numbering
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER numbering_no_restore_on_update
BEFORE UPDATE ON numbering
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
