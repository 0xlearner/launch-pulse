-- Can legitimately be empty, and Evidence can't store a 0-row source: an all-null placeholder row is
-- appended. Pages filter it out (key column is null).
select * from read_parquet('snapshot/marts/fct_term_emergence.parquet')
union all by name
select null as _placeholder
