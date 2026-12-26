# Security

Please report vulnerabilities privately to **security@vmarea.com**, or use "Report a vulnerability" on the [Security tab](https://github.com/VMArea/cloud-images/security) when it is shown there. Do not open a public issue.

We reply within 3 working days.

## How fast we rebuild

The clock starts when the distribution ships a fix for a package in our image. These are our targets:

| Hole | New image |
|---|---|
| Already used in attacks, listed by [CISA](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) | about 6 hours |
| Rated critical | 24 hours |
| Everything else | in the next weekly build |

A failed check stops a release, also an urgent one. The previous image then stays available and [images.vmarea.com](https://images.vmarea.com) shows which updates it misses.

A bad build is marked as withdrawn on its release page and on [images.vmarea.com](https://images.vmarea.com), and the build before it becomes the current one again.

A new image does not change servers that already run.
