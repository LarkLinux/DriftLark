<p align="center">
  <img src="artwork/driftlark.png" width="136" alt="DriftLark">
</p>
<h1 align="center">DriftLark Linux</h1>
<p align="center">A Linux desktop for software development on laptops and workstations</p>
<p align="center">
  <a href="https://github.com/LarkLinux/DriftLark/actions/workflows/checks.yml"><img src="https://github.com/LarkLinux/DriftLark/actions/workflows/checks.yml/badge.svg?branch=main" alt="Source checks on main"></a>
</p>
<p align="center">
  <a href="#release-status"><strong>Pre-Alpha</strong></a> ·
  <a href="#liquid-glass">Screenshots</a> ·
  <a href="#using-driftlark">Desktop tools</a> ·
  <a href="#getting-started">Getting started</a> ·
  <a href="#building-driftlark">Build guide</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="#contributing">Contributing</a>
</p>

DriftLark Linux is a Debian 13 distribution for developers. Its Liquid Glass desktop runs on KDE Plasma and Wayland. From the terminal, you can check how many build jobs your machine can handle under current memory and power conditions, or compare two coding agents in separate copies of the same Git commit.

## Liquid Glass

[![DriftLark desktop with the application dock at the bottom and system controls at the top](docs/screenshots/desktop.png)](docs/screenshots/desktop.png)

Open the [application launcher](docs/screenshots/launcher.png) from the top left. In LarkSettings, you can move the dock to the side, choose an accent color and adjust panel transparency. Select any screenshot for a full-size view.

| LarkFiles · side dock | LarkSettings · appearance |
| :---: | :---: |
| [![LarkFiles showing the home folder with the dock on the left](docs/screenshots/files.png)](docs/screenshots/files.png) | [![Theme, accent color and transparency settings](docs/screenshots/settings.png)](docs/screenshots/settings.png) |
| **Control Center · media playback** | **Notifications · history and search** |
| [![Volume and playback controls for an active audio track](docs/screenshots/controls.png)](docs/screenshots/controls.png) | [![Two notifications, a search field and the Do Not Disturb switch](docs/screenshots/notifications.png)](docs/screenshots/notifications.png) |

These screenshots show the nightly9 desktop packages on a nightly6 installation in VirtualBox. Some interface labels are still untranslated.

## Release status

> [!WARNING]
> **Pre-Alpha · nightly9** is a development snapshot. LarkInstall can erase the selected disk. Test it in a disposable UEFI virtual machine with a dedicated empty disk.

We tested installation, boot from the virtual disk and account login in VirtualBox. We tested the updated desktop separately. A clean installation from an image built from this revision is still pending.

| Platform | Current target |
| --- | --- |
| Architecture and firmware | x86-64 (amd64), UEFI |
| Base system | Debian 13 (Trixie), systemd, APT and dpkg |
| Desktop session | Liquid Glass on KDE Plasma and Wayland |
| Live media and installation | GRUB, live-build, SquashFS and LarkInstall. The [installer profile](installer/profile) selects `native` by default or `fallback` for Calamares. |
| Live image kernel | LarkKernel 6.12.123 with Debian fallback |
| Development kernel | LarkKernel 6.12.123, revision 1, built as separate DEB packages |

The test image starts LarkKernel 6.12.123 by default. Select the Debian recovery kernel in GRUB for troubleshooting. Use a dedicated UEFI test VM with Secure Boot off for this unsigned development kernel. The ISO target requires a verified latest-kernel export from the kernel target.

## Using DriftLark

The examples in this section run **inside DriftLark with the nightly9 packages installed**. If you’re working from a Git checkout on another distribution, start with the [source checks](#getting-started).

### Work on a project

Open [LarkTerminal](docs/larkterminal.md) from a folder in LarkFiles. Press **Ctrl+Shift+T** to open another tab and **Ctrl+PageUp** or **Ctrl+PageDown** to switch tabs.

[![LarkTerminal with two tabs and a LarkFetch system report](docs/screenshots/terminal.png)](docs/screenshots/terminal.png)

*LarkFetch shows the Debian kernel running in this test VM. The screenshot predates the switch to LarkKernel.*

Run these commands from the project directory to see which build tools DriftLark found and how much work the machine can run in parallel.

```bash
lark dev
lark dev doctor
```

DriftLark recognizes CMake, Cargo, Python, Node.js, Go, and Make projects by their files. It checks the available tools and suggests a test command. For a trusted Rust project, run `lark dev test --tool cargo`. For a custom test runner, pass the command explicitly, for example `lark dev run -- python3 -m unittest discover`.

These commands run in your working directory with your permissions. Resource limits depend on the active systemd user session and available cgroup controllers.

### Compare local coding agents

A workspace starts with an export of the current Git commit. Your uncommitted edits stay in your working tree. Review the commit for secrets first, since an agent can read files included in the export.

The following example assumes your repository contains an offline `agent.py` script with two strategies. Replace each command after `--` with the tool you use.

```bash
lark agent start first
lark agent start second
lark agent run first -- python3 agent.py --strategy small
lark agent run second -- python3 agent.py --strategy fast
lark agent compare first second
lark agent diff first
```

The comparison distinguishes identical edits, changes unique to one workspace, and files that need a closer look. It leaves both versions intact. To check whether the first patch applies cleanly, return to the original repository root. You need a clean working tree at the same commit. Run `lark agent apply first`. Add `--confirm` after reviewing the patch.

**Execution environment.** Bubblewrap gives each command a writable workspace, read-only access to `/usr`, and an isolated network. If isolation is unavailable, the command stops. Cloud APIs are unreachable in this mode. Bring your own local tools and model files. See the [workspace guide](docs/workstation.md) for export limits and patch handling.

### Inspect hardware and resource use

| Command | What to look for |
| --- | --- |
| `lark drivers` | Graphics, audio, and network devices, their active drivers, and possible firmware gaps |
| `lark power` | CPU energy preferences supported by the current hardware |
| `lark memory` | Available memory, swap, ZRAM, and the current workload budget |

Driver suggestions are diagnostic. A matching kernel module is a candidate, and the command leaves driver installation to you.

### Manage packages and recover changes

LarkPkg uses the system’s configured APT sources. Start by checking the package details and reviewing the proposed transaction.

```bash
lark search firefox
lark show firefox-esr
lark install firefox-esr
```

To proceed after reviewing the plan, run `sudo lark install firefox-esr --confirm`. Use `lark history` to inspect recorded transactions.

Choose the recovery mechanism that matches what changed.

- **Package version.** `lark rollback PACKAGE` previews a downgrade. The previous version must still be available through APT. Application data stays as it is.
- **System configuration.** `sudo lark recovery list` shows checkpoints. Use `sudo lark recovery diff ID` to review changes before restoring a supported configuration file. Keep separate backups of personal files.
- **Kernel.** LarkBoot can schedule a one-time GRUB entry while retaining a known-good kernel. A stalled boot may require a manual restart. Read the [boot and recovery procedure](docs/larkboot.md) before testing a kernel.

## Getting started

To inspect the source and run the same offline checks as the project’s [GitHub Actions workflow](.github/workflows/checks.yml), use a Linux environment with Git, Bash, and Python 3.12 or later.

```bash
git clone https://github.com/LarkLinux/DriftLark.git
cd DriftLark
python3 -B qa/offline.py
bash qa/identity.sh
python3 -B build/vbox_kit.py pack
```

The offline suite and identity checks exercise system logic and package identity scripts. The final command validates the build inputs and writes a source archive and checksums to `out/virtualbox/`. These checks need no VM, kernel compilation, or ISO build.

## Building DriftLark

Use a dedicated **Debian 13 amd64** guest with network access and a regular user who can run `sudo`. Keep the checkout and `~/larkbuild/out/` on the guest’s ext4 filesystem. Choose a checkout path without spaces. VirtualBox shared folders cannot host the live-build mount tree.

The [VirtualBox guide](docs/virtualbox.md) suggests a dynamically allocated 120 GiB disk, 8 GiB of RAM, and six virtual CPUs on a 16 GiB host. These are builder settings. Minimum desktop requirements have yet to be measured.

### Prepare the guest

From the repository root inside the guest, run the preparation step as your regular user. It configures Debian source packages, installs build dependencies, and retrieves the kernel signing public key. It also runs the builder checks.

```bash
bash build/vbox.sh prepare
```

On subsequent visits, use `bash build/vbox.sh check` to check the existing environment. The [builder script](build/vbox.sh) records logs in `~/larkbuild/out/logs/`.

### Select a build target

Run only the target you need. The free-space checks below apply to the build filesystem before that target starts.

| Command | Export | Free space check |
| --- | --- | ---: |
| `bash build/vbox.sh packages` | System packages and selected installer | 8 GiB |
| `bash build/vbox.sh kernel` | LarkKernel DEBs | 25 GiB |
| `bash build/vbox.sh iso` | Live ISO and system packages | 40 GiB |
| `bash build/vbox.sh full` | Dual-kernel Live ISO and package exports | 60 GiB |

LarkBuild tracks inputs for each component and reuses matching cached outputs. Keep the builder’s output directory between runs. For a change to a system utility, start with the package target and test the resulting DEB before rebuilding the Live image.

### Verify the result

After a successful build, `~/larkbuild/out/latest-<target>` points to the verified export. For example, after building the ISO, check the exported files against their manifest.

```bash
cd "$HOME/larkbuild/out/latest-iso"
sha256sum --check --strict SHA256SUMS
```

After transferring the export, repeat the check on the destination with the manifest and all listed files together. A checksum confirms that the files match the manifest. For publication, review the [release verification scripts](release/) and keep private signing keys outside the checkout.

## Testing a Live image

Use a separate UEFI test VM so the installer has no access to the builder’s disk. Record the Git commit, ISO SHA-256, firmware settings, and virtual hardware before testing.

1. Boot **Try Driftlark Linux** and check the Liquid Glass session, display scaling, input devices, networking, and audio.
2. Reboot from the ISO and choose **Install Driftlark Linux** with an empty virtual disk. Confirm the target disk before accepting partition changes.
3. Eject the ISO after installation and boot from the virtual disk. Check the new user account and verify that the installed system starts without the Live medium.
4. Record failures against the [acceptance matrix](qa/matrix.md). Follow the [VM test guide](qa/README.md) for additional disk and boot scenarios.

Passing the source checks alone does not establish that the image boots, installs, or recovers from a failed update.

## Documentation

The detailed engineering guides currently use Ukrainian or Russian. The source directories below link directly to the corresponding implementations.

| Area | Guides | Source |
| --- | --- | --- |
| System services and administration | [System overview](docs/system.md) · [Platform](docs/lark-platform.md) | [system/](system/) |
| Desktop and installer | [Desktop integration](docs/gui-contract.md) · [Installer UI](docs/installer-ui.md) | [apps/](apps/) · [desktop/](desktop/) · [installer/](installer/) |
| Builds and packaging | [VirtualBox](docs/virtualbox.md) · [Live ISO](docs/live-build.md) | [build/](build/) · [packaging/](packaging/) |
| Kernel and early boot | [LarkBoot and LarkRamfs](docs/larkboot.md) | [Kernel configuration](kernel/) · [GRUB menu](build/grub.cfg) |
| Updates and repositories | [LarkPkg and LarkUpdate](docs/larkpkg.md) · [Local LarkRepo](docs/local-repo.md) | [release/](release/) |
| Development tools | [Agent workspaces and resource controls](docs/workstation.md) | [LarkDev](system/larkdev.py) · [Linux smoke test](qa/check-workstation.sh) |

## Contributing

[Open an issue](https://github.com/LarkLinux/DriftLark/issues/new) with a short description of what you expected and what happened. Include the commit or image checksum, exact steps to reproduce, and relevant hardware details. Remove secrets and personal data from logs before posting. Avoid publishing credentials or sensitive vulnerability details in a public issue.

For a pull request, keep the change focused, add a regression test under [qa/](qa/) where appropriate, and describe what you tested. For boot, installer, or recovery changes, include the VM configuration and identify any scenarios you could not run.

## Licensing and acknowledgements

| Material | Terms |
| --- | --- |
| Original DriftLark software, desktop, and tools | [GNU GPL v3 or later](LICENSE) |
| LarkKernel and original kernel patches | [GNU GPL v2 only](LICENSES/GPL-2.0-only.txt) |
| Original documentation | [CC BY-SA 4.0](LICENSES/CC-BY-SA-4.0.txt) |
| DriftLark name and bird logos | [Brand guidelines](BRAND.md) |

See [Licensing](LICENSING.md) for scope, exceptions, and source distribution requirements. DriftLark builds on Debian, Linux, KDE Plasma, GRUB, Calamares, and other upstream projects. Their code and the [bundled fonts](artwork/font-license.txt) retain their own terms.
