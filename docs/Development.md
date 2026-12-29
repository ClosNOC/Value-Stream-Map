# Working on the program

You need [uv](https://docs.astral.sh/uv/) and Node.js 24. uv fetches Python 3.13 itself.

```sh
cd backend  && uv sync --extra mcp
cd frontend && npm ci && npm run build
```

`./start.sh` or the Windows start file then runs the program. To see changes to the pages at once, run the two halves apart, on data of your own:

```sh
cd backend  && VSM_DATA_DIR=../private/dev uv run uvicorn vsm.api.main:app --port 8000   # no access key: development only
cd frontend && npm run dev                                                                # http://localhost:5173
```

## Tests

| What | Command |
|---|---|
| Calculations, API, storage, security | `cd backend && uv run --extra mcp pytest` |
| Module boundaries | `cd backend && uv run lint-imports` |
| Pages | `cd frontend && npm run typecheck && npm test` |
| The whole program in a browser | `cd frontend && npx playwright install chromium && npm run build && npm run e2e` |

## Rules

- Every calculation lives in the Python back end. The pages only show results.
- No metric without a definition in [MetricDictionary](MetricDictionary.md), with its unit and its tag.
- The activity ratio is not a value-added ratio.
- The program must work without any AI assistant.
- After changing a back-end model: `cd backend && uv run python ../scripts/generate-types.py`, then `cd frontend && npm run generate-types`.
- Never use a real company's data in a test or an example.

## Making a release

`python scripts/make-release.py 0.1.0` writes the zip file and its checksum to `release/`. It packs only committed files plus the built pages, and uploads nothing.
