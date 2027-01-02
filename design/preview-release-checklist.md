# Preview release checklist (SG-806)

On 2 January 2027 the maintainer authorized preview releases (`1.4.0-preview.N`, then release
candidates) after verified improvements pass all gates. The stable release still needs explicit
approval. Pushing a `v*` tag publishes to NuGet, so
nothing and nobody pushes one without that approval.

## How the version works

The release workflow takes the package version from the tag, prerelease suffixes included: tag
`v<version>-preview.1` gives package `<version>-preview.1`. NuGet treats it as a prerelease, so
existing users do not get it unless they opt in. The version number is the maintainer's choice.

## Before tagging

- `main` is green: build, documentation and sensitive data scan.
- `python tools/verify_package.py --all-sdks` passes (consumers, trimming, AOT, SDK matrix).
- `dotnet run --project ValueMapper/Benchmark -c Release -- verify` passes.
- `documentation/guides/upgrading.md` and `limitations.md` describe the release.
- Open gaps are listed in the release notes, including performance ones (#333).

## After publishing

- Install the preview into a clean project and run one generated and one runtime-only mapping.
- Collect reports during the validation period (SG-807).
