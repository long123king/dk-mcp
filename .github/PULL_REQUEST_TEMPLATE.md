# Pull request

Thanks for your contribution! Please fill in the sections below so reviewers
can understand the change quickly.

## Summary

- One-line description of what this PR does.

## Type of change

- [ ] Bug fix (non-breaking change that fixes an issue)
- [ ] New feature (non-breaking change that adds capability)
- [ ] Breaking change (fix or feature that changes existing behavior)
- [ ] Documentation only
- [ ] Tooling / CI

## Tier impact

If this PR adds, removes, re-tiers, or renames a `dk_*` tool, list the
affected tools and their new tier. Otherwise write "none".

- `dk_xxx` — old: structured, new: ttd_mutating (rationale)

## Checklist

- [ ] I have run `pytest` locally and all tests pass
- [ ] I have added or updated tests for new / changed behavior
- [ ] I have updated `CHANGELOG.md` under `[Unreleased]`
- [ ] I have updated `dk/mcp/README.md` and the top-level `README.md`
      if the change is user-facing
- [ ] If this PR changes the public tool surface, I have updated
      `dk/tests/test_tiers.py` and any tests asserting on tool count
- [ ] I have read [`CONTRIBUTING.md`](CONTRIBUTING.md)

## Related issues

Closes #xxx, fixes #yyy.
