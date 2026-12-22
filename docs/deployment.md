# Running and publishing CiteFlow

## Local Docker

From the repository root run `docker compose up --build -d`. Open `http://localhost:7860`. Use `docker compose logs app` for startup progress. The app seeds missing demonstration PDFs into PostgreSQL and loads the CPU models on demand. The first query builds the in-memory indexes. Subsequent queries reuse them until the collection changes. The image includes the two pinned models, static frontend and licensed corpus. The default Compose password is for the isolated local database. Compose exposes the app only on loopback.

## Public beta on Render

[Open the Render deployment](https://render.com/deploy?repo=https://github.com/Squidxoooo/citeflow). Check that the proposed service uses the Free plan. The [blueprint](../render.yaml) describes one Docker web service with a bundled, read-only library, a health check and low-memory inference. It requires no separate database, persistent disk or API token. Review the [free tier limits](https://render.com/docs/free) before enabling a public service. The instance sleeps after 15 idle minutes. A free instance is suitable for an occasional demo. Test your expected load before relying on it for sustained traffic.

Check the service URL after the build. Run `python scripts/smoke_demo.py https://YOUR-SERVICE.onrender.com` to verify a real answer and its highlighted page. Try a non-sensitive PDF in the reader, inspect a citation, and verify that the shared Library still contains only the five samples.

### Memory and reproducibility

In a local CPU check, a single test process started the bundled app, asked the sample question and then summarized and queried the ArviZ and HDBSCAN uploads. Peak resident memory was about 338 MiB with the blueprint settings, compared with 472 MiB in the original configuration. These figures describe a small sequential workload. They do not guarantee memory use on larger PDFs or under concurrent traffic.

The default and low-memory configurations returned identical claims on the 13 held-out questions when rerun on the same host. Both had token F1 of 0.320. One answer (q8) differed from the earlier saved run shown in Evaluation (0.333). Use the saved file as a record of that run. To compare on a new host, run `uv run python evaluation/run.py --split test --output /tmp/default.json` and repeat with `CITEFLOW_LOW_MEMORY=1` and a different output path.

## Temporary uploads and sample papers

The standalone Docker image runs in `bundled` mode. It verifies the five PDFs against the SHA-256 manifest and builds the page and passage records in memory on startup. The same API serves search, citations, summaries and source PDFs. Visitors can summarize, ask about and search their temporary PDF. Only the five bundled papers appear in the shared library. Use public, non-sensitive sample papers when demonstrating this feature. For temporary PDFs of at least 1 MiB, browsers with Web Crypto and PDF.js send extracted page text, filename, title and a file fingerprint to the server. Smaller files or failures in the browser parser use server extraction. The server deletes the temporary working copy after processing. The browser holds the extracted pages and sends their text with subsequent queries. Temporary inputs are limited to 50 MiB, 500 pages and 1,000,000 extracted characters. For server extraction, the server hashes the upload in blocks and reads from the same spooled file. Full-text queries rebuild a temporary index, so longer papers take more time. A second PDF opened in Compare always uses the temporary processing path. The browser releases its object URL when the selection changes or the reader closes.

This mode needs no database, external inference key or persistent disk. [Spaces networking](https://huggingface.co/docs/hub/spaces-overview#networking) limits outbound ports, which rules out relying on a direct PostgreSQL connection on 5432. Keep the writable Compose stack separate.

### Verify the public image locally

Run from the project root. Use a different port if 7861 is occupied.

```sh
docker build -t citeflow-demo .
docker run --rm -d --name citeflow-demo -p 127.0.0.1:7861:7860 citeflow-demo
curl -fsS --retry 20 --retry-all-errors --retry-delay 2 --max-time 5 http://127.0.0.1:7861/api/health
python scripts/smoke_demo.py http://127.0.0.1:7861
docker stop citeflow-demo
```

### Alternative hosting on Hugging Face Spaces

[Hugging Face requires a paid plan to create Docker Spaces](https://huggingface.co/docs/hub/spaces-overview). CPU Basic has no additional hourly charge. GitHub skips this optional publish job when the Space ID is unset.

1. Create a Docker Space and choose CPU hardware. Set the audience you intend to serve. Keep the default port 7860 and the image's `CITEFLOW_LIBRARY=bundled`. Leave database credentials unset. A sleeping Space may need time to start.
2. Create a Hugging Face token with write access restricted to this Space. In [GitHub Actions settings](https://github.com/Squidxoooo/citeflow/settings/secrets/actions), store it as the repository secret `HF_TOKEN`. Set the repository **variable** `HF_SPACE` to the Space ID, for example `owner/citeflow`. Never commit the token.
3. After the release passes checks, merge to main. If the Space is already configured, this triggers publication. Otherwise configure it and run **Actions → Publish to Hugging Face Space → Run workflow** on main. Publishing uploads the tracked source to the Space. Its Docker build happens separately.
4. Wait until the Space reports Running. Use the direct app origin from the Space, not the Hub page, with `python scripts/smoke_demo.py https://YOUR-SPACE.hf.space`. Confirm the library shows five papers, the answer links to GLOSH on page 1, and temporary summaries and questions leave the collection unchanged. Add the verified URL to the README.

[Create a Space](https://huggingface.co/new-space) · [Docker Spaces](https://huggingface.co/docs/hub/spaces-sdks-docker)

## Native development

Use the README's uv and frontend build commands. Set `CITEFLOW_LIBRARY=bundled` for a demo or provide `DATABASE_URL` for PostgreSQL. Run `uv run uvicorn citeflow.api:app --port 7860` from the repo root. FastAPI serves the built React assets. For a frontend development loop, use `npm --prefix frontend run dev` alongside the API. Vite forwards `/api` requests to port 7860.

| Setting | Meaning |
| --- | --- |
| CITEFLOW_LOW_MEMORY | Set to 1 for on-demand inference buffers, smaller embedding batches and serialized heavy requests on small CPU hosts. |
| CITEFLOW_LIBRARY | postgres for native runs and Compose, bundled in the standalone Docker image |
| DATABASE_URL | PostgreSQL connection string, required only in postgres mode |
| CITEFLOW_MODELS | Directory containing minilm/ and flan-t5-small/. Default models/ |
| CITEFLOW_SEED | In postgres mode, set to 1 to seed missing public papers at startup, the default |
| CITEFLOW_UPLOADS | In postgres mode, set to 1 to allow PDF imports into the shared database. Default 0 |
| CITEFLOW_STATIC | Built web directory, default frontend/dist |
| CITEFLOW_EVALUATION | Corpus and reports directory, default evaluation |

The local CLI writes files only. Importing in the app writes to the shared database. Public deployment is intended for the fixed demonstration corpus. One application process serializes model generation to bound CPU and memory use. Health checks the database in postgres mode. The bundled app completes corpus validation before accepting requests. The search and answer checks also exercise the actual model files.
