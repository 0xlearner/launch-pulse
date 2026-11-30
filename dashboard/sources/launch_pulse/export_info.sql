select exported_at::timestamptz as exported_at, pipeline_run_id from read_json('snapshot/_export.json')
