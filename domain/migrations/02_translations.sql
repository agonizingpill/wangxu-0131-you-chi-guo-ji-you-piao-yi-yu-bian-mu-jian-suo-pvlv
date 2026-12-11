-- Current translation and immutable revision evidence.
CREATE TABLE translations (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    left_name TEXT NOT NULL REFERENCES philatelic_names(code) CHECK (length(left_name) BETWEEN 1 AND 500),
    right_name TEXT NOT NULL REFERENCES philatelic_names(code) CHECK (length(right_name) BETWEEN 1 AND 500),
    decision TEXT NOT NULL CHECK (decision IN ('same', 'broad', 'rejected')),
    witness TEXT NOT NULL CHECK (length(witness) BETWEEN 1 AND 500),
    left_seen INTEGER NOT NULL CHECK (left_seen BETWEEN 1 AND 1000000),
    right_seen INTEGER NOT NULL CHECK (right_seen BETWEEN 1 AND 1000000)
);
CREATE INDEX translations_lookup
    ON translations (left_name, withdrawn, code);
CREATE TABLE translations_revisions (
    code TEXT NOT NULL
        REFERENCES translations(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER translations_revision_increments
BEFORE UPDATE ON translations
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER translations_no_restore_on_update
BEFORE UPDATE ON translations
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
