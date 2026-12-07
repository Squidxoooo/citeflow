# Running and publishing CiteFlow

## Local Docker

From the repository root run `docker compose up --build -d`. Open `http://localhost:7860`. Use `docker compose logs app` for startup progress. The app seeds missing demonstration PDFs into PostgreSQL and loads the CPU models on demand. The first query builds the in-memory indexes. Subsequent queries reuse them until the collection changes. The image includes the two pinned models, static frontend and licensed corpus. The default Compose password is for the isolated local database. Compose exposes the app only on loopback.

## Public free-tier configuration

Use a public Hugging Face Docker Space with CPU Basic hardware and a dedicated Neon Free PostgreSQL database. Account creation and provisioning are owner actions. A free Space can sleep when idle and a free database can suspend. Expect cold starts and account-specific quotas. No paid inference provider is required.

1. Create the Neon database. In the Space's **Settings → Variables and secrets**, set the secret `DATABASE_URL` to its PostgreSQL connection string with TLS enabled. Use a dedicated database whose role can create tables. Set `CITEFLOW_UPLOADS=0`, the default, to serve the curated library to public visitors. Use a separate database from any private local library.
2. Create a fine-grained Hugging Face token with write access to this Space. In GitHub **Settings → Secrets and variables → Actions**, add `HF_TOKEN` as a repository secret and `HF_SPACE` as a repository **variable** with the value `owner/space-name`. The workflow publishes only to that configured Space.
3. Once the workflow is on the default branch, use **Actions → Publish to Hugging Face Space → Run workflow**. To deploy a verified feature-branch commit before merging it, push a release tag beginning with `space-v` at that commit. Pushes to main also publish when `HF_SPACE` is configured. The job adds Docker Space metadata to the deployment copy of the README and uploads the tracked application inputs. The Space builds the image asynchronously.
4. Wait for the Space to report **Running**. At its live app origin, check `/api/health`, `/api/library`, and `/api/evaluation`. Ask the GLOSH question, open its citation and verify the page highlight. Check that saving new library papers is disabled. A temporary summarization should return excerpts and leave the five-paper public collection intact. Add the verified live URL to the GitHub README.

[Create a Space](https://huggingface.co/new-space) · [Free Spaces overview](https://huggingface.co/docs/hub/spaces-overview) · [Neon console](https://console.neon.tech/) · [Repository settings](https://github.com/Squidxoooo/citeflow/settings/secrets/actions)

## Native development

Use the README's uv and frontend build commands. Set `DATABASE_URL` and run `uv run uvicorn citeflow.api:app --port 7860` from the repo root. FastAPI serves the built React assets. For a frontend development loop, use `npm --prefix frontend run dev` alongside the API. Vite forwards `/api` requests to port 7860.

| Setting | Meaning |
| --- | --- |
| DATABASE_URL | Required PostgreSQL connection string for the API |
| CITEFLOW_MODELS | Directory containing minilm/ and flan-t5-small/. Default models/ |
| CITEFLOW_SEED | Set to 1 to seed missing public papers at startup, the default |
| CITEFLOW_UPLOADS | Set to 1 to allow PDF imports into the shared database. Default 0 |
| CITEFLOW_STATIC | Built web directory, default frontend/dist |
| CITEFLOW_EVALUATION | Corpus and reports directory, default evaluation |

The local CLI writes files only. Importing in the app writes to the shared database. Public deployment is intended for the fixed demonstration corpus. One application process serializes model generation to bound CPU and memory use. Service health checks the database connection. The search and answer checks also exercise the actual model files.
