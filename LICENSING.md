# DriftLark Linux licensing

This policy applies to the original DriftLark contributions in this source tree. Copyright remains with the respective authors. Existing file notices and third-party terms take precedence. The root [LICENSE](LICENSE) contains the GNU GPL version 3. The grant below specifies the option to use later versions.

## Software

DriftLark contributors grant permission to redistribute and modify the original software under the **GNU General Public License, version 3 or (at your option) any later version** (`GPL-3.0-or-later`). The software is provided without warranty, including any implied warranty of merchantability or fitness for a particular purpose. See [the full license](LICENSE).

This covers the original system tools, desktop shell, applications, installer additions, configuration, packaging, tests, build and release scripts, and original theme assets other than the brand graphics listed in [BRAND.md](BRAND.md). It includes LarkBuild, LarkCore, LarkBoot, LarkRamfs, LarkPkg, LarkUpdate and LarkRepo. Original standalone code examples in the guides use the same software license.

## Kernel

LarkKernel builds Linux, which as a whole is licensed under [GNU GPL version 2 only](LICENSES/GPL-2.0-only.txt) (`GPL-2.0-only`). Original DriftLark kernel patches in `kernel/patches/` and the original kernel configuration fragment in `kernel/config.fragment` use GPL-2.0-only. Preserve upstream file licenses and exceptions, including the Linux syscall exception where applicable. See the [Linux licensing rules](https://docs.kernel.org/process/license-rules.html).

The kernel source is fetched separately. Its own COPYING and LICENSES files govern that source. The standalone build and configuration-checking tools use the software license above.

## Documentation

Original prose in `README.md`, `docs/*.md`, `dev/README.md` and `qa/*.md` is licensed under [Creative Commons Attribution-ShareAlike 4.0 International](LICENSES/CC-BY-SA-4.0.txt) (`CC-BY-SA-4.0`). Preserve supplied credits and notices, identify changes, link to the source and license, and share adaptations under the same or a compatible license as described in the legal code.

For example, if you update a build command, you can credit the original guide as follows.

> Adapted from [DriftLark Linux documentation](https://github.com/LarkLinux/DriftLark) by the DriftLark contributors, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Changes include an updated build example.

The documentation grant excludes code, third-party material, logos and the legal texts themselves.

## Brand and upstream components

[Brand guidelines](BRAND.md) cover the project name and bird graphics. For the bundled GRUB fonts, retain the [font notices](artwork/font-license.txt). Debian packages, KDE software, Calamares and other upstream components retain their own licenses. Distributing them together in an image does not give them a single common license.

## Redistributing builds

Keep the applicable notices and license texts with each component. When distributing GPL binaries, meet the corresponding source requirements of the applicable GPL version. Keep the exact sources, patches, configuration and build scripts for each published build, including upstream inputs fetched outside this repository. A link to the latest branch alone may not provide the matching sources. Check the separate redistribution terms of firmware and other third-party files before publishing an image.
