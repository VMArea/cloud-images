# Contributing

- **Bugs and requests:** open an issue with the image name and date (for example `debian-13-20261223.12`).
- **New OS or version:** add `os/<distro>/<version>.yaml`, build it with `./build` and run `./test` on the result. For a new version, also add its support date with `automation/versions --write` and its package repositories to `automation/repos.yaml` when the system is new. Include the test summary in the pull request.
- **Every change:** run `automation/check`. The same check runs on each pull request.
- **Changes to `build` or `test`:** rebuild and test at least one image per package manager you touch.

Keep commits small, with messages like `feat(build): ...` or `fix(test): ...`.
