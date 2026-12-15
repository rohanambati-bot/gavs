-- A worker and every job or event referring to that worker belong to the same shop.
ALTER TABLE karigars ADD CONSTRAINT uq_karigars_shop_id UNIQUE (shop_id, id);
ALTER TABLE jobs ADD CONSTRAINT fk_jobs_worker
    FOREIGN KEY (shop_id, karigar_id) REFERENCES karigars (shop_id, id);
ALTER TABLE jobs ADD CONSTRAINT uq_jobs_shop_worker_id UNIQUE (shop_id, karigar_id, id);
ALTER TABLE events ADD CONSTRAINT fk_events_worker
    FOREIGN KEY (shop_id, karigar_id) REFERENCES karigars (shop_id, id);
-- The issue event is inserted before its projection in the same transaction.
ALTER TABLE events ADD CONSTRAINT fk_events_job
    FOREIGN KEY (shop_id, karigar_id, job_id) REFERENCES jobs (shop_id, karigar_id, id)
    DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE events ADD CONSTRAINT ck_events_job_has_worker CHECK (job_id IS NULL OR karigar_id IS NOT NULL);
