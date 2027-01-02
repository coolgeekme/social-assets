-- Film is shrunk on the family's device first, and they can cut the ends off.
-- start_s is where the part we got begins in their own copy, so every time we show matches the file they kept.
alter table films add column start_s real not null default 0 check (start_s >= 0);
