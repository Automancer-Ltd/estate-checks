# Words

**Caller**: a repository whose CI uses one of these actions.

**Finding**: one thing a check reports, on one line. It is a warning unless the caller, or the install gate, says otherwise.

**Could not run**: the check has no answer. Always said, never shown as a clean result.

**Install gate**: the one check that fails a job by itself: an install with no time limit.

**Base**: the commit a pull request is compared with.

**Tier**: how much testing a change needs. `none`: nothing. `core`: quick checks and the direct tests. `standard`: everything.

**Direct tests**: the tests that name the changed code, and the changed tests. Not every test that reaches it through another file.

**Reference key**: a path or module name by which a test names a file, such as `lib/cost`. A Convex module also has its generated name.

**Tested tree**: the exact content that a passing run tested. A push of the same content may use that pass again.

**Engine**: oxlint or fallow, somebody else's program that this one fetches, checks and runs.

**Release commit**: a commit on top of its source that holds the action's files and the built programs, and nothing else.
