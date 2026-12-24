# What the owner must click on GitHub

Do these steps in this order. Steps 1 to 5 come **before** the automation is merged, because the hourly check starts by itself after the merge.

1. **Pause first.** Settings, Secrets and variables, Actions, tab Variables, New repository variable: name `AUTOMATION_PAUSED`, value `true`.
2. **Limit Actions.** Settings, Actions, General:
   - Actions permissions: allow only actions created by GitHub, and tick "Require actions to be pinned to a full-length commit SHA".
   - Approval for running fork pull request workflows: "Require approval for all external contributors".
   - Workflow permissions: "Read repository contents and packages permissions".
   - Tick "Allow GitHub Actions to create and approve pull requests". If it is grey, allow it in the settings of the organization first. It is only used for support dates.
3. **Environment for publishing.** Settings, Environments, New environment, name `release`. Deployment branches: selected branches, only `main`. Untick "Allow administrators to bypass". Add no required reviewer, because releases are automatic.
4. **Status page.** Settings, Pages, Source: change "Deploy from a branch" to "GitHub Actions". Check that the custom domain is still `images.vmarea.com`. The page stays as it is until the first run. In Settings, Environments, `github-pages`, allow only `main`.
5. **Private reports.** Settings, Advanced Security, Private vulnerability reporting: Enable. Until then the "Report a vulnerability" button does not exist and only the email address works.
6. **Protect `main`.** Settings, Rules, Rulesets, New branch ruleset for `main`: block force pushes and block deletion. If changes come by pull request, also require the check `check`.
7. **Merge** the automation.
8. **Messages.** On the page of the repository: Watch, Custom, tick Releases and Issues. GitHub then sends an email for each new image and each stopped build.
9. **First pilot, publishes nothing.** Actions, Build, Run workflow: image `debian-13`, untick "Release the image". It must end green. Look at the free disk, the time and the KVM line in the log. Repeat with `rocky-8`, the largest one, and `freebsd-14.5`. Then open Settings, Billing of the organization and look at the used Actions storage.
10. **First release.** Set `AUTOMATION_PAUSED` to `false`. The next hourly check starts all images with an exploited hole at once, and fills up to 6 builds per hour with the others, until every image has a build of its own. To release only one image first: set it to `false` just after minute 17, start Build by hand for `debian-13`, and set it back to `true` when the release is done, before the next minute 17.
11. **Verify it as a stranger would.** Follow [signing.md](signing.md) with the new Debian image on another machine.
12. **Immutable releases.** When step 11 works: Settings, General, Releases, "Enable release immutability". Files and tags of later releases can then no longer be changed.
13. **Old release.** When every system has a new build, run Withdraw for `2026.11.03` with a reason. Leave "delete the files" empty.
14. **Watchdog.** Create the GitHub App and start the watchdog and the private builder: see [private-builder.md](private-builder.md).

Passkeys or app-based two-step sign-in should be on for every account that can push.

## Not proven yet

These parts can only be tested on GitHub. Until the steps above are done, treat them as untested: KVM, disk space and time on hosted runners; artifact storage for this repository; signing and attestations; the release, status page and withdraw jobs; issues and emails; restarting the check from outside.
