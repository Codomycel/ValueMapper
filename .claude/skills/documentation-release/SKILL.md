---
name: documentation-release
description: Use when changing the public API or documentation, adding examples, or publishing a ValueMapper release to NuGet.
---

# Documentation and release

## Documentation

- A public API change needs: XML docs, the member's page in `documentation/api-guide/`, an example in
  `ValueMapper/Examples/`, and the package README if it lists the feature.
- Examples: one file per topic with `#region full`, namespace `Examples.<Name>`, a static `Example.Run()`.
  Regenerate expected output with `dotnet run --project ValueMapper/Examples -- update` and read the diff.
- Pages include example files; do not paste code into pages. Do not document planned features as available.
- Feature comparison: state versions and date; mark anything not checked as Unverified.

## Release

1. `main` is green; library source equals what was benchmarked (otherwise re-benchmark).
2. `python tools/security_scan.py`; pack locally and run it with `--packages <dir>`.
3. Set `<Version>`; write the upgrade notes for any changed behaviour.
4. Tag `vX.Y.Z` on `main` and push the tag; `release.yml` tests, packs and publishes.
5. Verify: workflow success, the version on nuget.org, and a clean consumer project that installs it.
6. Create the GitHub release.
