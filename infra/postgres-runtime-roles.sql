\getenv database PGDATABASE
\getenv api_password OCR_API_DB_PASSWORD
\getenv relay_password OCR_RELAY_DB_PASSWORD
\getenv worker_password OCR_WORKER_DB_PASSWORD

BEGIN;

SELECT format('CREATE ROLE %I LOGIN', name)
  FROM (VALUES ('ocr_api'), ('ocr_relay'), ('ocr_worker')) AS roles(name)
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = roles.name)
\gexec

SELECT format(
    'ALTER ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT PASSWORD %L',
    name, password
  )
  FROM (VALUES
    ('ocr_api', :'api_password'),
    ('ocr_relay', :'relay_password'),
    ('ocr_worker', :'worker_password')
  ) AS roles(name, password)
\gexec

REVOKE CONNECT ON DATABASE :"database" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"database" TO ocr_api, ocr_relay, ocr_worker;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO ocr_api, ocr_relay, ocr_worker;

GRANT SELECT, INSERT, UPDATE ON public.documents TO ocr_api;
REVOKE INSERT, UPDATE ON public.pages FROM ocr_api;
GRANT SELECT ON public.pages TO ocr_api;
GRANT INSERT (document_id, number) ON public.pages TO ocr_api;
GRANT UPDATE (items, checked, status) ON public.pages TO ocr_api;
GRANT SELECT, INSERT ON public.ocr_outbox, public.review_audit, public.exports TO ocr_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.review_drafts TO ocr_api;

GRANT SELECT ON public.ocr_outbox TO ocr_relay;
GRANT UPDATE (published_at) ON public.ocr_outbox TO ocr_relay;

GRANT SELECT ON public.documents, public.pages TO ocr_worker;
GRANT UPDATE (status, error) ON public.documents TO ocr_worker;
GRANT UPDATE (status, items, observed_items, rejected, cost_usd) ON public.pages TO ocr_worker;
GRANT INSERT, SELECT (number) ON public.page_attempts TO ocr_worker;
GRANT INSERT, SELECT (id, at) ON public.review_audit TO ocr_worker;

GRANT USAGE ON SEQUENCE public.review_audit_id_seq TO ocr_api, ocr_worker;

COMMIT;
