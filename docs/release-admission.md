# Release admission

The explicit Release workflow is the supported publication path; it creates
**prereleases**, not stable production attestations. Dispatch it on `master`
with `vMAJOR.MINOR.PATCH` equal to `[project].version` in that checkout.
The tag is passed as environment data, never shell source.

Admission refuses unless:

- The clean checkout, dispatch SHA and current remote master all match.
- Any existing tag resolves to that exact commit (lightweight or annotated).
- The most recent matching **master push** run of the active `ci.yml` workflow
  is complete and successful; PR success does not suffice.
- All five expected jobs exist exactly once in the current run attempt and
  have successful GitHub Actions check runs for the same SHA and check suite.
  The required test, installed-wheel, smoke, bridge, Worker and strict Linux M1
  proof steps must each be present and successful. This includes the required real Chromium mobile and sandboxed dashboard readiness step.
- The current attempt's Python 3.12 job uploaded its tested wheel and GitHub
  supplies the digest of the unexpired artifact archive. A partial rerun is
  not sufficient; rerun **all jobs**. If the artifact expired, rerun CI.
- The downloaded artifact ZIP matches its GitHub-reported digest and contains
  exactly one appropriately versioned wheel. The source ZIP is generated
  directly from the admitted Git commit.
- The qualification state remains unchanged before tag/draft creation and
  immediately before publication. An existing release or draft for that tag,
  an incomplete API response, or an unexpected asset name/digest is refused.

The draft receives the tested wheel, source ZIP and
`qualification-manifest.json`. The manifest binds repository, commit, tag,
version, CI workflow/run/attempt/check-suite IDs, mandatory job/check identities
and successful step names, the original CI artifact digest and each released
artifact's SHA-256 and size. GitHub's release-asset digests are verified before
publishing the draft and checked again afterward. The manifest's own digest is
also checked against its GitHub release asset. Manifest data reflects the
authenticated API responses obtained by the runner; SHA-256 is not a
third-party signature. The source archive is a Git tree projection, not a
separate tested executable.

A refusal after preparing the tag or draft leaves that non-published staging
state for human inspection; it does not delete tags or drafts automatically.
Do not bypass the gate by manually releasing a draft. The bounded release
inventory deliberately refuses when a complete single-page result cannot
be established; maintainers must review and update the policy if the
repository grows to that limit.

## Assurance limits

The policy has offline adversarial tests with synthetic API responses.
An actual GitHub release dispatch still requires separate platform
authorization and real end-to-end validation. It trusts GitHub Actions,
the pinned-by-tag actions already in the workflow, the repository's source and
CI policy, and GitHub's job/check/archive/asset APIs. It does not prove the
application as a whole, independently certify the proof checker or independently
attest human authorization. API checks and publication are distinct network
operations; they are not an atomic GitHub transaction. A privileged actor
changing master, tags, CI or assets concurrently or publishing through a
different interface is outside this script's authority. Repository tag
protection, branch policy, restricted release credentials/environment approvals
and immutable releases are separate platform administration controls.

Official API references:
- https://docs.github.com/en/rest/actions/workflow-runs
- https://docs.github.com/en/rest/actions/workflow-jobs
- https://docs.github.com/en/rest/checks/runs
- https://docs.github.com/en/rest/actions/artifacts
- https://docs.github.com/en/rest/releases/releases
