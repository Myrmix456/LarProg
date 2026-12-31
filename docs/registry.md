# Versioned packages

The self-hosted driver resolves libraries from a static directory or an HTTPS
server. A project chooses its own registry. No central service or account
is required. Path dependencies continue to work in the same project.

## Try a local registry

From the repository root, create a library and an application in a fresh
directory. These commands use a POSIX shell and a built `larc` on PATH.

```sh
mkdir -p demo/repo/answers
larc new demo/answers --lib
mv demo/answers demo/repo/answers/0.1.0
```

The generated library exports `answer()`, which returns 42. Build
the index and create the consumer.

```sh
python scripts/registry.py demo/repo
python scripts/registry.py demo/repo --check
larc new demo/app
cd demo/app
```

In `demo/app/Lar.toml`, add `registry = "../repo"` under `[package]`.
Run `larc add "answers@^0.1.0"`. The resulting manifest should look like this.

```toml
[package]
name = "app"
version = "0.1.0"
kind = "bin"
registry = "../repo"

[dependencies]
answers = "^0.1.0"
```

Replace `src/main.larp` with the following code.

```larp
use answers;

task main() -> i64 {
    show answers::answer();
    give 0;
}
```

Run `larc run --locked --offline`. The output is `42`. Commit `Lar.toml` and
`Lar.lock` together. Keep the project's `.lar-cache/` directory out of version
control. A fresh checkout can populate it with `larc check --locked`.

## Specifying requirements

| Manifest entry | Selection |
|---|---|
| `codec = "1.2.3"` or `codec = "=1.2.3"` | Exactly 1.2.3 |
| `codec = "^1.2.3"` | At least 1.2.3 and below 2.0.0 |
| `codec = "^0.2.3"` | At least 0.2.3 and below 0.3.0 |
| `codec = "^0.0.3"` | Exactly 0.0.3 |
| `codec = "~1.2.3"` | At least 1.2.3 and below 1.3.0 |
| `codec = ">=1.2.0 <1.7.0"` | Intersection of the two comparisons |
| `codec = "*"` | Any stable version |
| `codec = ">=1.2.3-beta.2 <1.2.3"` | Previews of 1.2.3 from beta.2 through the last release candidate |
| `codec = "fast-codec@^1.0.0"` | Import package `fast-codec` as `codec` |
| `codec = "../vendor/codec"` | A path relative to the declaring manifest |

Use three decimal components from 0 to 2,147,483,647 without leading zeros.
An optional prerelease suffix begins with a hyphen. Separate nonempty
identifiers with dots. Use ASCII letters, digits and hyphens. Numeric
identifiers cannot have leading zeros. Compare them numerically, before
alphanumeric identifiers, which sort by ASCII. After an equal prefix the
shorter list sorts first. A stable release sorts above all previews of its
core version. Each dependency range must explicitly mention a preview
of that same major, minor and patch to allow it. For example, `^1.2.3-rc.1`
allows 1.2.3-rc.2 and 1.3.0 but excludes 1.3.0-rc.1.
The entire version is limited to 255 bytes. Build metadata with `+` is
unsupported. Comparisons accept
`<`, `<=`, `>`, `>=` and `=`. Separate comparisons with spaces. Use
`larc add codec "fast-codec@^1.0.0"` for an explicit alias. Quote ranges in
shells. Prefix version-like local filenames with `./`.

## Resolution and repeatable builds

The root manifest sets the registry for the entire graph. Registry packages
must be libraries. They can depend only on other registry packages and cannot
redirect the resolver to a different registry or local path. Aliases share a
namespace. Each registry package must have one compatible version across
the graph, even if imported under different aliases.

The resolver orders sibling dependencies by alias, tries compatible locked
releases first and considers new candidates in descending numeric order.
If two branches need incompatible versions of the same package, it retries
earlier decisions. Cycles, inconsistent metadata, unavailable resources and
checksum failures are reported. The limits are 127 dependencies, 256 versions
per index, 1,024 release attempts, 16 KiB per manifest and 4 MiB per source.

| Command | Behavior |
|---|---|
| `larc lock` | Resolve manifest changes, preserving compatible pins. |
| `larc update` | Re-evaluate the graph against current indexes and refresh the lock. |
| `larc build --locked` | Require the existing graph. Fetch missing pinned artifacts without index lookups. |
| `larc check --offline` | Disable network access. Local registry directories remain usable. |
| `larc run --locked --offline` | Use existing pins and local files only. |

Ordinary `build`, `run` and `check` can refresh an outdated lock. The driver
stages verified sources in a temporary directory. Resolution errors leave
the existing manifest and lock untouched. If a cache entry is corrupted,
remove that entry and rerun `larc check --locked` with the registry available.

## Hosting a registry

Serve the following layout as static files. Use the root URL without a
trailing slash, for example `registry = "https://packages.example.org/v1"`.
Plain HTTP is available only for loopback tests at `http://127.0.0.1:PORT`.
The driver uses the same direct HTTPS transport and certificate checks as
[`std.http`](../std/NETWORK.md). Redirects are rejected.

```text
answers/
  index.txt
  0.1.0/
    Lar.toml
    src/lib.larp
```

Generate each package index with [the indexing script](../scripts/registry.py).
Each line contains the version, SHA-256 of the manifest and SHA-256 of the
source, separated by single spaces. Both digests are 64 lowercase hex
characters. Hash the exact UTF-8 bytes served, including line endings.
Install releases at new version paths and publish indexes last. The script
writes indexes locally and makes no network requests.

`Lar.lock` records the registry, selected releases and both digests. The driver
checks cached and downloaded files against those digests using Windows CNG
or Linux libcrypto 3 or 1.1. Trust in a new release comes from the chosen
registry and the review of the lock change. Hashes alone do not authenticate
the publisher. See the [integration tests](../tests/integration/registry.py)
for diamonds, version conflicts, interrupted access and changed releases.

## Publishing a library

Run these commands in the library directory. The first command checks the
library and prints the proposed index line. The second publishes to a local
directory using a per-package lock, placing the release before replacing
the index.

```sh
larc publish ../repo --dry-run
larc publish ../repo
```

The [publisher](../scripts/publish.py) calls `larc check .`, which can resolve
dependencies and refresh the lock even during a dry run. A release contains
only a normalized `Lar.toml` and `src/lib.larp`. Declare a release or prerelease version and
use registry dependencies. Local paths are rejected. The consumer chooses
the registry, so the publisher removes the library's own registry setting.
Choose a new version for each release.

For remote publication, supply your registry's HTTPS base URL in place of
`../repo`. The client sends an optional `LAR_REGISTRY_TOKEN` as a bearer token
over HTTPS. Set it only for a trusted destination. A read-only static host
can serve releases but a publisher needs a service with conditional writes.

1. Return HTTP 404 for a missing package index or HTTP 200 with a strong
   ETag for the current index.
2. Accept PUT for each release file only with `If-None-Match: *`. On HTTP
   412 the client reads the existing file and proceeds only for identical
   bytes. This permits retries after an interrupted upload.
3. Accept the new index with `If-Match` on the original ETag or
   `If-None-Match: *` for the first version. If the index changed, review
   the current releases and retry.

The [publication tests](../tests/integration/publish.py) exercise a local
registry and a loopback HTTP server. Loopback requests never send the token.
