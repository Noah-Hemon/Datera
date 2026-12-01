-- project/db/02_date_parsing.sql
-- Strict parser for the date formats documented by the data steward.
-- Unknown or impossible dates return NULL.

CREATE OR REPLACE FUNCTION governance.safe_date(text)
RETURNS date
LANGUAGE plpgsql
IMMUTABLE
STRICT
AS $$
DECLARE
    value text;
    match text[];
    year integer;
    month integer;
    day integer;
    hour integer;
    minute integer;
BEGIN
    IF $1 IS NULL THEN
        RETURN NULL;
    END IF;

    value := btrim($1);
    IF value = '' THEN
        RETURN NULL;
    END IF;

    -- YYYY-MM-DD
    IF value ~ '^\d{4}-\d{2}-\d{2}$' THEN
        year := substr(value, 1, 4)::integer;
        month := substr(value, 6, 2)::integer;
        day := substr(value, 9, 2)::integer;
        BEGIN
            RETURN make_date(year, month, day);
        EXCEPTION WHEN others THEN
            RETURN NULL;
        END;
    END IF;

    -- YYYY-MM-DDTHH:MM (only the calendar day is retained)
    IF value ~ '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$' THEN
        year := substr(value, 1, 4)::integer;
        month := substr(value, 6, 2)::integer;
        day := substr(value, 9, 2)::integer;
        hour := substr(value, 12, 2)::integer;
        minute := substr(value, 15, 2)::integer;
        IF hour > 23 OR minute > 59 THEN
            RETURN NULL;
        END IF;
        BEGIN
            RETURN make_date(year, month, day);
        EXCEPTION WHEN others THEN
            RETURN NULL;
        END;
    END IF;

    -- YYYY/MM/DD
    IF value ~ '^\d{4}/\d{2}/\d{2}$' THEN
        year := substr(value, 1, 4)::integer;
        month := substr(value, 6, 2)::integer;
        day := substr(value, 9, 2)::integer;
        BEGIN
            RETURN make_date(year, month, day);
        EXCEPTION WHEN others THEN
            RETURN NULL;
        END;
    END IF;

    -- DD/MM/YYYY (slash means day first)
    IF value ~ '^\d{2}/\d{2}/\d{4}$' THEN
        day := substr(value, 1, 2)::integer;
        month := substr(value, 4, 2)::integer;
        year := substr(value, 7, 4)::integer;
        BEGIN
            RETURN make_date(year, month, day);
        EXCEPTION WHEN others THEN
            RETURN NULL;
        END;
    END IF;

    -- MM-DD-YYYY (dash means month first)
    IF value ~ '^\d{2}-\d{2}-\d{4}$' THEN
        month := substr(value, 1, 2)::integer;
        day := substr(value, 4, 2)::integer;
        year := substr(value, 7, 4)::integer;
        BEGIN
            RETURN make_date(year, month, day);
        EXCEPTION WHEN others THEN
            RETURN NULL;
        END;
    END IF;

    RETURN NULL;
END;
$$;
