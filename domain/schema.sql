-- Current issue and immutable revision evidence.
CREATE TABLE postage_issues (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    country TEXT NOT NULL CHECK (length(country) BETWEEN 1 AND 500),
    period INTEGER NOT NULL CHECK (period BETWEEN 1800 AND 2100),
    face_value INTEGER NOT NULL CHECK (face_value BETWEEN 1 AND 100000),
    horizontal REAL NOT NULL CHECK (horizontal BETWEEN 5 AND 25),
    vertical REAL NOT NULL CHECK (vertical BETWEEN 5 AND 25),
    printing TEXT NOT NULL CHECK (printing IN ('铜版', '凹版', '石印')),
    reference TEXT NOT NULL CHECK (length(reference) BETWEEN 1 AND 500)
);
CREATE INDEX postage_issues_lookup
    ON postage_issues (country, withdrawn, code);
CREATE TABLE postage_issues_revisions (
    code TEXT NOT NULL
        REFERENCES postage_issues(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER postage_issues_revision_increments
BEFORE UPDATE ON postage_issues
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER postage_issues_no_restore_on_update
BEFORE UPDATE ON postage_issues
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
