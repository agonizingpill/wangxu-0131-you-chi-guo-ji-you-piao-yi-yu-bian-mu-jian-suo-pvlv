-- Current collector-name and immutable revision evidence.
CREATE TABLE philatelic_names (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    issue TEXT NOT NULL REFERENCES postage_issues(code) CHECK (length(issue) BETWEEN 1 AND 500),
    locale TEXT NOT NULL CHECK (locale IN ('fr', 'de', 'en', 'zh')),
    phrase TEXT NOT NULL CHECK (length(phrase) BETWEEN 1 AND 500),
    source TEXT NOT NULL CHECK (length(source) BETWEEN 1 AND 500),
    certainty REAL NOT NULL CHECK (certainty BETWEEN 0 AND 1),
    scope TEXT NOT NULL CHECK (scope IN ('issue', 'series'))
);
CREATE INDEX philatelic_names_lookup
    ON philatelic_names (issue, withdrawn, code);
CREATE TABLE philatelic_names_revisions (
    code TEXT NOT NULL
        REFERENCES philatelic_names(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER philatelic_names_revision_increments
BEFORE UPDATE ON philatelic_names
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER philatelic_names_no_restore_on_update
BEFORE UPDATE ON philatelic_names
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
