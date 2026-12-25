# Known, and left as it is

What it is, when somebody meets it, and why it stays. None of it lets a token out.

| What | When | Why it stays |
|---|---|---|
| A document gets the quick job though nothing reads it | A script sorts changed files by `.endsWith(".md")`, or a name with a hole gives no folder | Minutes of a runner. The other way round a test would be skipped |
| A document gets `none` though something reads it | The reader is another markdown file, a lock file, a record such as `.csv`, or a program from outside the repository. [The whole list](../../tier/README.md#what-counts-as-a-document) | Today's version sees fewer readers than this one |
| `tier` run by hand always answers `standard` | Without a pull request | It has no list of changed files and no labels to go by |
| Commands in backticks inside backticks are not followed | A shell script that nests them | The script is named as not read, so nothing passes unseen. `$(..)` is followed |
| An install inside a script that a step calls is not judged | `run: ./setup.sh` | As today. The step itself is judged |
| A workflow or a package's manifest that is broken on purpose has no way past `check` | A fixture kept under `.github/workflows` | GitHub and Blood read these too |
| fallow leaves out what `.gitignore` and `.fallowrc.json` name | Always | As today: those are the repository's own choice |
| macOS and Windows get a warning in place of the checks | A job on such a runner | No caller has one |
| No planted mistake shows yet that two tests would notice: that a fetched pack arrives before its index, and that a clone's note of where it was cut off is copied for questions | Only when somebody changes `git_folder.blood` | Both tests exist and pass. The trial of them was not finished |
