# Synthetic LLM log migration study

This study uses fixed synthetic rows to exercise the SQLite migration sequence from [Simon Willison's LLM](https://github.com/simonw/llm). It constructs the older responses schema using the upstream migration functions, runs the pinned migrations through m013_usage, and checks row preservation, repeatability, and SQLite filtering and ordering. Echo responses are generated in memory.

## Run locally

Use Python 3.10+ with a SQLite build that supports FTS5. Prepare a local LLM checkout at `aebaca27f9acb6cc56ba4b33ab81e08d6dcb3bc3` and install the dependencies listed in `requirements.txt` into your Python environment. Once prepared, the checks run offline using in-memory databases.

```sh
LLM_UPSTREAM=/path/to/pinned/llm python -B -m unittest discover -s tests -v
```

In PowerShell, set `$env:LLM_UPSTREAM` to the checkout path before running the Python command.

The test verifies the pinned migration module's SHA-256 before loading it directly. The checks cover the migration module and fixed SQLite queries. See [upstream attribution and license](UPSTREAM.md).
