# Private builder and watchdog

Two small services that run outside GitHub, on machines of your own. They only fetch. GitHub cannot send them work. **Never register these machines as a runner of this repository:** a pull request from a stranger could then run code on them.

- **Builder** (`private/build-cycle`, every 15 minutes): builds the images that we do not publish, Ubuntu and Windows Server, with the same scripts, urgency rules and checks.
- **Watchdog** (`private/watchdog`, every 30 minutes): notices when the hourly check stops.

## Builder

Needs Ubuntu 24.04 with KVM, 4 CPUs, 16 GB memory and 200 GB disk. Allow no connection from the internet to it.

1. Create the user and get the scripts:

   ```sh
   useradd --system --create-home --home-dir /var/lib/cloud-images --groups kvm cloud-images
   git clone https://github.com/VMArea/cloud-images /opt/cloud-images
   chown -R cloud-images: /opt/cloud-images
   apt-get install -y ovmf swtpm freerdp3-x11 xvfb jq
   /opt/cloud-images/automation/setup-runner
   PUBLISH_BIN=/usr/local/bin /opt/cloud-images/publish/install-tools
   ```

2. Create the key by hand, once. Keep a copy of it and of its password in a safe place:

   ```sh
   mkdir -p /etc/cloud-images && cd /etc/cloud-images
   cosign generate-key-pair --output-key-prefix private-builder
   chown cloud-images: private-builder.key && chmod 600 private-builder.key
   ```

3. Copy `private/builder.env.example` to `/etc/cloud-images/builder.env`, fill it in, mode 0600. `NOTIFY_CMD` is a program that gets the subject as its argument and the text on standard input.
4. Look at what it would do. Do this as the `cloud-images` user, with the settings loaded:

   ```sh
   private/build-cycle --dry-run
   ```

5. Install and start the timer:

   ```sh
   cp private/systemd/cloud-images-build.* /etc/systemd/system/
   systemctl daemon-reload && systemctl enable --now cloud-images-build.timer
   ```

Finished images are in `STORE_DIR/<build>/`, and `STORE_DIR/current/<image>` points to the newest one. Check them with `publish/verify --key private-builder.pub <dir>`. To withdraw a build, write the reason into a file `WITHDRAWN` in its folder and point `current` to an older one. To pause, create the file `PAUSED` in `WORK_DIR`.

The builder moves to the newest `main` before each round. Whoever can change `main` can therefore change what it builds.

A Windows image is rebuilt when Microsoft's update catalogue lists a newer cumulative update than the image has, and once a month. A new cumulative update counts as critical, and as exploited when CISA listed a Windows hole since the last build.

## Watchdog

Run it on another machine than the builder if you can, so that one failure does not hide the other.

1. Create a GitHub App with only one permission, **Actions: read and write**, and install it on this repository only. Put its private key on the machine. With this permission it can start, stop and disable workflows, but not change code, releases or settings.
2. Create the user `cloud-images-watchdog`, copy `private/watchdog.env.example` to `/etc/cloud-images/watchdog.env` and fill it in, mode 0600. The user must be able to read the App key.
3. Install `private/systemd/cloud-images-watchdog.*` and enable the timer.

| Silence of the hourly check | What happens |
|---|---|
| 3 hours | The watchdog turns the workflow on again and starts it, at most once an hour |
| 6 hours | You get a message, once a day |

It also tells you about new images, images that are no longer offered, urgent images that are late, a pause, and a silent builder. Set `HEARTBEAT_URL` to an outside service that raises an alarm when the watchdog itself stops.
