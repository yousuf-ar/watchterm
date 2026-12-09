# Releasing watchterm

Releases are automated by `.github/workflows/release.yml` and use PyPI
**Trusted Publishing (OIDC)**: GitHub authenticates to PyPI itself, so no API
token is stored anywhere in the repository.

Pipeline on every release:

```
build sdist + wheel  ->  twine check  ->  wheel smoke test on
Linux / macOS / Windows (Python 3.9 & 3.13)  ->  publish
```

## One-time setup (done once per PyPI account)

1. **PyPI** — <https://pypi.org/manage/account/publishing/> → *Add a new
   pending publisher* and fill in exactly:
   - PyPI project name: `watchterm`
   - Owner: `yousuf-ar`
   - Repository: `watchterm`
   - Workflow filename: `release.yml`
   - Environment name: `pypi`
2. **TestPyPI** — <https://test.pypi.org/manage/account/publishing/> → same
   as above, but Environment name: `testpypi`.
3. The GitHub environments `pypi` and `testpypi` are created automatically by
   the workflow on first use. Optionally protect `pypi`
   (*Settings → Environments → pypi → required reviewers*) if you want a human
   approval step before each real release.

## Release checklist

1. Bump `__version__` in `watchterm/_version.py` (the single source of truth;
   `pyproject.toml` reads it dynamically) and add a CHANGELOG entry.
2. Commit, then tag and push the tag:

   ```bash
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

   The workflow refuses to publish when the tag does not match
   `watchterm/_version.py`, so a mismatch fails fast instead of shipping a
   wrong version.

## Validating metadata on TestPyPI first

Trigger the workflow manually — *Actions → Release → Run workflow* — with
`target = testpypi`. The package then installs from TestPyPI:

```bash
pip install --index-url https://test.pypi.org/simple/ \
            --extra-index-url https://pypi.org/simple/ \
            watchterm
```

When the metadata looks right, tag the real version — PyPI publishing happens
automatically, and `pip install watchterm` works for everyone.
