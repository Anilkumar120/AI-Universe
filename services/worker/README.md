# GPU Worker (next implementation stage)

The API currently stores jobs in an in-memory development store. Before production,
replace it with Redis Queue/Celery + PostgreSQL persistence.

Worker execution pipeline planned:
1. Claim queued job with a lease.
2. Validate prompt and referenced upload IDs.
3. Route `image` to a self-hosted image workflow.
4. Route `video` / `cartoon` to a self-hosted video or Blender pipeline.
5. Persist progress, logs, artifacts and failure state.
6. Publish status updates to the dashboard.

Do not run untrusted uploaded files or user-provided shell/code on the host.


For the no-GPU starter mode, the API includes a synchronous Pillow + FFmpeg CPU renderer. It creates procedural PNGs and configurable 2.5D MP4 clips up to 10 minutes, with optional soundtrack muxing, through a serialized in-process CPU worker. It does not require this worker. For longer production jobs, move rendering to a persistent queue/worker and use PostgreSQL/object storage.
