<p align="center">
  <img src="docs/assets/driftlark.png" width="144" alt="DriftLark">
</p>
<h1 align="center">DriftLark Linux</h1>
<p align="center">A Linux distribution for developers working on desktops and laptops</p>
<p align="center">
  <a href="https://github.com/LarkLinux/DriftLark/actions/workflows/checks.yml"><img src="https://github.com/LarkLinux/DriftLark/actions/workflows/checks.yml/badge.svg" alt="Checks"></a>
  <img src="https://img.shields.io/badge/nightly-9-445CFF" alt="nightly9">
  <img src="https://img.shields.io/badge/amd64-UEFI-00BFD7" alt="amd64 UEFI">
</p>
<p align="center">
  <a href="README.uk.md">Українською</a> ·
  <a href="#compare-two-agent-runs">Agent workspaces</a> ·
  <a href="#check-the-source-tree">Quick start</a> ·
  <a href="docs/virtualbox.md">Build guide</a> ·
  <a href="https://github.com/LarkLinux/DriftLark/issues">Report a bug</a>
</p>

DriftLark runs on Debian 13 with KDE Plasma and Wayland. Open a project and run `lark dev` to identify the toolchain, check for missing tools, and see how many jobs to run in parallel. The recommendation accounts for available CPU cores, memory pressure, and whether your laptop is on battery power.

> **nightly9 is a development snapshot.** This repository contains source code. ISO images, prebuilt DEBs, and signing keys are excluded. Boot and installation tests for this snapshot are still pending.

## Compare two agent runs

Try two approaches to the same task without changing your working tree. On a DriftLark installation with the nightly9 tools, open a Git repository and create two workspaces from the same commit.

```bash
lark dev doctor
lark agent start first
lark agent start second
```

The example below assumes your repository includes a local `agent.py` script that accepts a `--strategy` option. Replace the commands after `--` with your own offline tools.

```bash
lark agent run first -- python3 agent.py --strategy small
lark agent run second -- python3 agent.py --strategy fast
lark agent compare first second
lark agent diff first
```

Each workspace starts from Git HEAD and excludes uncommitted edits. Bubblewrap isolates the command from the network. Check the commit for secrets before starting a session. You supply the agent, model, and SDK.

[Workspace limits and how to apply a patch](docs/workstation.md) · [Linux smoke test](qa/check-workstation.sh)

## Check the source tree

On Linux with Git, Bash, and Python 3.12 or later, run the offline checks without starting a VM, compiling the kernel, or building an ISO.

```bash
git clone https://github.com/LarkLinux/DriftLark.git
cd DriftLark
python3 -B qa/offline.py
bash qa/identity.sh
python3 -B build/vbox_kit.py pack
```

The last command writes a source archive and checksums to `out/virtualbox/`. For a full build, follow the [Debian 13 amd64 VirtualBox guide](docs/virtualbox.md) or the [Live ISO instructions](docs/live-build.md) for a dedicated Debian host. Detailed guides are currently in Ukrainian or Russian.

## System components

| Component | What it does |
| --- | --- |
| [LarkBuild](build/larkbuild.py) | Compares build inputs and reuses cached outputs for unchanged components. |
| [LarkBoot and LarkRamfs](docs/larkboot.md) | Verify the initramfs and stage a trial boot while keeping a fallback kernel available. |
| [LarkPkg and LarkUpdate](docs/larkpkg.md) | Preview package changes and manage updates from signed APT channels. |
| [LarkRepo](docs/local-repo.md) | Sets up a local testing channel on the build machine. |
| [LarkDoctor and LarkRecovery](docs/system.md) | Collect diagnostics and check system state before recovery. |
| [Calamares integration](installer/) | Handles disk selection and configures the installed system. |

## Contributing

When reporting a bug, include the commit, hardware or VM configuration, steps to reproduce, and what happened. Remove tokens, personal data, and keys from logs before sharing them.

For system changes, add a regression test in [qa/](qa/). For bootloader or installer changes, list the [VM scenarios](qa/README.md) you tested against the [acceptance matrix](qa/matrix.md). The [desktop integration guide](docs/gui-contract.md) covers how the shell talks to system components.
