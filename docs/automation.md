# How the images look after themselves

| Workflow | When | What it does | May write |
|---|---|---|---|
| Check | Each pull request and push | Tests scripts, workflows and recipes. No secret | Nothing |
| Watch | Every hour | Compares the published images with the package repositories, starts builds, updates the status page | Start workflows, page, issues |
| Build | Started by Watch or by hand | Builds, boots and scans one image, compares it with the previous build, signs and publishes it | Releases, only in the `release` job |
| Withdraw | By hand | Marks a bad build and makes the one before it current again | Releases, page |
| Status page | After the others, or by hand | Builds [images.vmarea.com](https://images.vmarea.com) from the releases | Page |
| Versions | Every day | Refreshes support dates, marks ended versions as deprecated, reports new ones | A pull request and an issue |

## When an image is built

`automation/watch` reads the package list of the published image and the live package repositories. A newer package is an open update. Then it asks how urgent the update is:

| Urgency | Rule | Start | Target |
|---|---|---|---|
| exploited | The update closes a hole on [CISA's list of exploited holes](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) | At the next hourly check | 6 hours |
| critical | The distribution, or the AlmaLinux advisories for the same hole, rate it critical | At the next hourly check | 24 hours |
| normal | Any other update, or a change of our own | When the image is 7 days old | Weekly |
| monthly | Nothing changed | When the image is 28 days old | Monthly |

- **Limits of the data.** CentOS Stream publishes no advisories, so the AlmaLinux advisories for the same package names are used. Arch Linux has only a partial list, so new entries on CISA's list are also matched by product name. Debian, Ubuntu, Fedora and FreeBSD give no "critical" rating that we can use directly; the AlmaLinux rating of the same hole counts.
- **Unknown is not good news.** If a list of holes cannot be read for 6 hours and security updates wait, the image counts as critical. The other images go on.
- **Failed builds** are tried again after 1, 2, 4, 8 and then every 24 hours. Nothing is published, and an issue is opened.
- **A build that did not solve an update** does not start a loop: the same update asks again after a day, or after a week if it is normal.
- **Support dates** are in `automation/eol.json`. If the outside source is down, nothing stops.
- **A deprecated version** still gets a build when a fix appears. It only skips the monthly build. No workflow removes a version.

## What stops a release

`automation/gate` stops the build when

- the boot test failed twice, or belongs to another file,
- a fix for an exploited or critical hole exists but is not in the image,
- the image is 2 GiB or larger, the limit of GitHub for one file,
- packages vanished, the size changed by more than 25%, or new users, sudo rules, open ports, services or files with special rights appeared.

A person can accept only the last group: start **Build** by hand with "I looked at the comparison". The release notes then say so. There is no way to skip the others.

When a vendor drops or merges a package for good, add it with the reason to `automation/accepted.yaml`, for that image only. Every other missing package still stops the build. The release notes name what is gone.

The vulnerability scan is published with each image. Holes without a fix are listed there and do not stop a release.

## Pause

Set the repository variable `AUTOMATION_PAUSED` to `true` (Settings, Secrets and variables, Actions, Variables). No build starts and nothing is published. The hourly check goes on and the page says that builds are paused. Set it to `false` to continue. Withdraw works in both cases.

## Withdraw a build

Run **Withdraw** with the name of the release and a reason that everybody may read. Do not go back to a build with an exploited hole: withdraw that one too, and the page then offers no build of this system.

Tick "delete the files" only if the files are dangerous. The name can never be used again and the page no longer lists the build.

## Old builds

After each release, builds of the same image are deleted when three newer good ones exist and they are older than 30 days. Other images are not touched. The signed records of deleted builds stay in GitHub's attestation store.

## Files for machines

- `https://images.vmarea.com/index.json`: the current build of each image with links, checksum, support date, waiting updates and withdrawn builds.
- `https://images.vmarea.com/watch.json`: the last check in full. `checked_at` shows whether the checks still run.

## Try it on your own machine

```sh
automation/check
GH_TOKEN=... automation/watch --runs none --out /tmp/watch.json --starts /tmp/starts.json
publish/status /tmp/site --watch /tmp/watch.json
```

`GH_TOKEN` is optional and only raises the request limit. These commands change nothing on GitHub.
