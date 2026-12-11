-- Sealed print-run index. Entries are frozen at submission so the paper page
-- (or its missing-page mark) can always be recovered by run.
CREATE TABLE print_runs (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    publisher TEXT NOT NULL CHECK (length(publisher) BETWEEN 1 AND 500),
    use_on INTEGER NOT NULL CHECK (use_on BETWEEN 19000101 AND 21000101),
    shift TEXT NOT NULL CHECK (shift IN ('early', 'noon')),
    serial_count INTEGER NOT NULL CHECK (serial_count >= 0),
    page_count INTEGER NOT NULL CHECK (page_count >= 0),
    missing_count INTEGER NOT NULL CHECK (missing_count >= 0),
    pending_count INTEGER NOT NULL CHECK (pending_count >= 0)
);
CREATE TABLE print_run_entries (
    run TEXT NOT NULL
        REFERENCES print_runs(code),
    ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
    serial TEXT NOT NULL CHECK (length(serial) BETWEEN 1 AND 500),
    state TEXT NOT NULL CHECK (state IN ('page', 'missing')),
    leaf TEXT REFERENCES numbering(code),
    edition INTEGER CHECK (edition BETWEEN 1 AND 99),
    page INTEGER CHECK (page BETWEEN 1 AND 3000),
    pending_supplement INTEGER NOT NULL DEFAULT 0
        CHECK (pending_supplement IN (0, 1)),
    PRIMARY KEY (run, serial),
    CHECK (
        (state = 'page' AND leaf IS NOT NULL AND edition IS NOT NULL AND page IS NOT NULL)
        OR (state = 'missing' AND leaf IS NULL AND edition IS NULL AND page IS NULL)
    )
);
CREATE INDEX print_run_entries_serial
    ON print_run_entries (serial, run);
