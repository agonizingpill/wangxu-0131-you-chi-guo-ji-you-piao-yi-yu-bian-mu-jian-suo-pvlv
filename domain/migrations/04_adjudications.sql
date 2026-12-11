-- Current inspection-receipt and immutable revision evidence.
CREATE TABLE adjudications (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    leaf TEXT NOT NULL REFERENCES numbering(code) CHECK (length(leaf) BETWEEN 1 AND 500),
    issue TEXT NOT NULL REFERENCES postage_issues(code) CHECK (length(issue) BETWEEN 1 AND 500),
    leaf_seen INTEGER NOT NULL CHECK (leaf_seen BETWEEN 1 AND 1000000),
    issue_seen INTEGER NOT NULL CHECK (issue_seen BETWEEN 1 AND 1000000),
    h REAL NOT NULL CHECK (h BETWEEN 5 AND 25),
    v REAL NOT NULL CHECK (v BETWEEN 5 AND 25),
    buyer_alias TEXT NOT NULL CHECK (length(buyer_alias) BETWEEN 1 AND 500)
);
CREATE INDEX adjudications_lookup
    ON adjudications (leaf, withdrawn, code);
CREATE TABLE adjudications_revisions (
    code TEXT NOT NULL
        REFERENCES adjudications(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER adjudications_revision_increments
BEFORE UPDATE ON adjudications
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER adjudications_no_restore_on_update
BEFORE UPDATE ON adjudications
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
