# Parser P2-1 analyst B: file lists, links, permissions, ELF (2026-12-06)

Data-only inspection under AUTH-037 of the 25 verified .deb files. Nothing was executed, installed, extracted to disk or loaded; no network; no dpkg/objdump/readelf. ELF parsed with own struct code from in-memory member bytes (all members read fully, under the 64 MB cap). Scripts: `work/p2-1-scripts/b/`; machine-readable data: `parser-p2-1-files-elf-2026-12-06.json`.

## 1. Totals

- Entries 2014: 1636 files, 302 dirs, 76 symlinks, 0 hardlinks, 0 device/fifo/other.
- Total unpacked regular-file size: 51,227,510 bytes (48.9 MiB).
- ELF files: 346 (345 shared objects, 1 executable `/usr/bin/python3.13`; all ELF64 little-endian x86-64).

| Package | Version | Files | Dirs | Symlinks | Unpacked bytes | ELF |
|---|---|---|---|---|---|---|
| debconf | 1.5.91 | 133 | 39 | 1 | 245,929 | 0 |
| gcc-14-base | 14.2.0-19 | 4 | 5 | 0 | 105,545 | 0 |
| libbz2-1.0 | 1.0.8-6 | 4 | 7 | 2 | 84,003 | 1 |
| libc6 | 2.41-12+deb13u5 | 285 | 14 | 1 | 13,000,755 | 273 |
| libdb5.3t64 | 5.3.28+dfsg2-9 | 5 | 9 | 0 | 1,883,174 | 1 |
| libexpat1 | 2.9.0-1~deb13u1 | 6 | 7 | 2 | 414,805 | 2 |
| libffi8 | 3.4.8-2 | 3 | 7 | 1 | 59,485 | 1 |
| libgcc-s1 | 14.2.0-19 | 2 | 8 | 1 | 182,901 | 1 |
| liblzma5 | 5.8.1-1+deb13u2 | 7 | 7 | 1 | 423,777 | 1 |
| libncursesw6 | 6.5+20250216-2 | 4 | 6 | 5 | 382,760 | 4 |
| libpython3.13-minimal | 3.13.5-2+deb13u5 | 293 | 27 | 2 | 5,377,886 | 2 |
| libpython3.13-stdlib | 3.13.5-2+deb13u5 | 367 | 43 | 1 | 8,875,243 | 45 |
| libreadline8t64 | 8.2-6 | 9 | 8 | 2 | 451,775 | 2 |
| libsqlite3-0 | 3.46.1-7+deb13u2 | 6 | 7 | 1 | 1,813,949 | 1 |
| libssl3t64 | 3.5.10-1~deb13u1 | 10 | 10 | 0 | 8,032,593 | 5 |
| libtinfo6 | 6.5+20250216-2 | 5 | 7 | 2 | 551,626 | 2 |
| libuuid1 | 2.41.5-0+deb13u1 | 5 | 7 | 1 | 83,743 | 1 |
| libzstd1 | 1.5.7+dfsg-1+deb13u1 | 4 | 7 | 1 | 854,461 | 1 |
| media-types | 13.0.0 | 4 | 8 | 0 | 87,738 | 0 |
| netbase | 6.5 | 6 | 6 | 0 | 22,616 | 0 |
| openssl-provider-legacy | 3.5.10-1~deb13u1 | 4 | 8 | 0 | 432,456 | 1 |
| python3.13-minimal | 3.13.5-2+deb13u5 | 8 | 13 | 0 | 6,905,127 | 1 |
| readline-common | 8.2-6 | 9 | 12 | 0 | 71,034 | 0 |
| tzdata | 2026f-0+deb13u1 | 449 | 23 | 51 | 724,645 | 0 |
| zlib1g | 1:1.3.dfsg+really1.3.1-1+deb13u1 | 4 | 7 | 1 | 159,484 | 1 |

## 2. Safety findings

| Check | Result |
|---|---|
| Absolute or `..` member paths | none (all paths are `./`-relative) |
| Device / fifo / other entries | none |
| Hardlinks | none |
| setuid / setgid / sticky bits | **none** (0 files) |
| World-writable entries (non-symlink) | none |
| Non-root uid/gid | none (all 0/0) |
| Member paths traversing a symlink created by the closure | none |
| Entries outside usual FHS roots | none (the 32 hits are only `.` root-dir entries, ignored) |
| Symlinks | 76: 20 under /usr/lib, 1 under /usr/lib64, 55 under /usr/share |

### Symlinks needing attention (all others are relative, same-directory or same-tree and stay inside the package tree)

| Package | Link | Target | Note |
|---|---|---|---|
| libgcc-s1 | /usr/share/doc/libgcc-s1 | gcc-14-base | relative, points into package `gcc-14-base` doc dir (present in closure; dangling if that package is omitted) |
| libncursesw6 | /usr/share/doc/libncursesw6 | libtinfo6 | relative, points into package `libtinfo6` doc dir (present in closure; dangling if that package is omitted) |
| libpython3.13-minimal | /usr/lib/python3.13/sitecustomize.py | /etc/python3.13/sitecustomize.py | absolute target; safe to apply only as a literal symlink (never followed). Target provided by the package (conffile-style) so resolves after extraction. |
| libpython3.13-stdlib | /usr/share/doc/libpython3.13-stdlib | libpython3.13-minimal | relative, points into package `libpython3.13-minimal` doc dir (present in closure; dangling if that package is omitted) |
| tzdata | /usr/share/zoneinfo/localtime | /etc/localtime | absolute target; safe to apply only as a literal symlink (never followed). Dangling after pure extraction: `/etc/localtime` is created by tzdata postinst, no package provides it. |

No symlink target escapes its root via `..` beyond the tree. Zoneinfo links (about 55) are relative within /usr/share/zoneinfo (some via `../Europe/...`), staying inside the tree. `/usr/lib64/ld-linux-x86-64.so.2 -> ../lib/x86_64-linux-gnu/ld-linux-x86-64.so.2` is relative and safe. Unsafe-to-apply flag count (absolute targets): 2 (the two absolute links above); apply them as literal links with extraction root never followed, or recreate as relative.

## 3. FHS, /etc, executables

- /etc files (conffiles): /etc/apt/apt.conf.d/70debconf, /etc/debconf.conf, /etc/ld.so.conf.d/x86_64-linux-gnu.conf, /etc/python3.13/sitecustomize.py, /etc/mime.types, /etc/ethertypes, /etc/protocols, /etc/rpc, /etc/services.
- /usr/bin and /usr/sbin entries: /usr/bin/debconf (debconf), /usr/bin/debconf-apt-progress (debconf), /usr/bin/debconf-communicate (debconf), /usr/bin/debconf-copydb (debconf), /usr/bin/debconf-escape (debconf), /usr/bin/debconf-set-selections (debconf), /usr/bin/debconf-show (debconf), /usr/sbin/dpkg-preconfigure (debconf), /usr/sbin/dpkg-reconfigure (debconf), /usr/bin/python3.13 (python3.13-minimal).
- Files with an executable bit under /usr/lib (18): /usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2, /usr/lib/x86_64-linux-gnu/libc.so.6, /usr/lib/python3.13/base64.py, /usr/lib/python3.13/encodings/rot_13.py, /usr/lib/python3.13/platform.py, /usr/lib/python3.13/quopri.py, /usr/lib/python3.13/cProfile.py, /usr/lib/python3.13/pdb.py, /usr/lib/python3.13/profile.py, /usr/lib/python3.13/pydoc.py, /usr/lib/python3.13/smtplib.py, /usr/lib/python3.13/tabnanny.py, /usr/lib/python3.13/tarfile.py, /usr/lib/python3.13/test/regrtest.py, /usr/lib/python3.13/test/support/smtpd.py, /usr/lib/python3.13/timeit.py, /usr/lib/python3.13/trace.py, /usr/lib/python3.13/webbrowser.py.
- Maintainer scripts exist and would NOT run on pure extraction: debconf: ./config,./postinst; libc6: ./postinst,./postrm,./preinst,./triggers; libpython3.13-minimal: ./postinst,./postrm,./prerm; libpython3.13-stdlib: ./prerm; libreadline8t64: ./postrm,./preinst,./triggers; netbase: ./postinst,./postrm; python3.13-minimal: ./postinst,./postrm,./preinst,./prerm; readline-common: ./postinst,./postrm; tzdata: ./config,./postinst,./postrm (plus ldconfig `triggers` files in 15 lib packages).

## 4. ELF inventory

Full list with sha256, SONAME, DT_NEEDED, RUNPATH, interpreter: JSON key `elfs` (346 records). Per-package counts are in the table above (libc6 273, libpython3.13-stdlib 45, libssl3t64 5, others 1-4).

- Interpreters: only `/usr/bin/python3.13` and `/usr/lib/x86_64-linux-gnu/libc.so.6` carry PT_INTERP, both `/lib64/ld-linux-x86-64.so.2`.
- RPATH: none. RUNPATH `$ORIGIN`: 14 gconv modules in libc6. No other RPATH/RUNPATH.
- Dynamic loader in closure: `/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2` (libc6) plus `/usr/lib64/ld-linux-x86-64.so.2` symlink. The interpreter path `/lib64/...` requires the usrmerge symlinks `/lib -> usr/lib` and `/lib64 -> usr/lib64`, which NO package in the closure provides (base-files does).
- ldconfig: **absent** (it is in libc-bin, not in this closure). Also absent: `/etc/ld.so.cache`, `/etc/ld.so.conf` (libc6 ships only `/etc/ld.so.conf.d/x86_64-linux-gnu.conf`).

Key libraries:

| Path | Package | Size | SONAME | DT_NEEDED | Embedded version | sha256 |
|---|---|---|---|---|---|---|
| /usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2 | libc6 | 225,672 | ld-linux-x86-64.so.2 |  |  | 8642358c60bdf4579911381070c69cc7b1a447809b73d483ce799c4421609d21 |
| /usr/lib/x86_64-linux-gnu/libc.so.6 | libc6 | 1,995,216 | libc.so.6 | ld-linux-x86-64.so.2 | GNU C Library (Debian GLIBC 2.41-12+deb13u5) stable release version 2.41. | cc7377e8816cefadbb4ee083f5387f67a4a883d90bc273160842a6ac075af662 |
| /usr/lib/x86_64-linux-gnu/libcrypto.so.3 | libssl3t64 | 6,529,600 | libcrypto.so.3 | libz.so.1, libzstd.so.1, libc.so.6 | ['OpenSSL 3.5.10 1 Dec 2026'] | 95b6c56e628dbd98abd9b4a3c1b1e9784352d9209a05d29eb31e11aeb20178ab |
| /usr/lib/x86_64-linux-gnu/libssl.so.3 | libssl3t64 | 1,109,952 | libssl.so.3 | libcrypto.so.3, libc.so.6 |  | 3a1d053113aa86882196c6d649222261e2e12cb5bc279a434952124cc4fcff20 |
| /usr/bin/python3.13 | python3.13-minimal | 6,832,784 | None | libm.so.6, libz.so.1, libexpat.so.1, libc.so.6 |  | 889c603f0d17cb54060951bcf4c4f9b8c9ebd9e52b392c70209bbb9755d797d9 |

Control versions: libc6 2.41-12+deb13u5; libssl3t64 3.5.10-1~deb13u1. libc.so.6 embeds "GNU C Library (Debian GLIBC 2.41-12+deb13u5) stable release version 2.41."; libcrypto.so.3 embeds "OpenSSL 3.5.10 1 Dec 2026". Control `shlibs` map libc, libm, ld-linux-x86-64 to libc6 (>= 2.41) and libssl/libcrypto 3 to libssl3t64 (>= 3.5.10).

### DT_NEEDED closure

All 25 distinct DT_NEEDED names are satisfied inside the 25 packages (by SONAME or file/symlink name in lib dirs). **Unmet: none** (0). Needed names: ld-linux-x86-64.so.2, libCNS.so, libGB.so, libISOIR165.so, libJIS.so, libJISX0213.so, libKSC.so, libbz2.so.1.0, libc.so.6, libcrypto.so.3, libdb-5.3.so, libexpat.so.1, libffi.so.8, liblzma.so.5, libm.so.6, libncursesw.so.6, libpanelw.so.6, libreadline.so.8, libresolv.so.2, libsqlite3.so.0, libssl.so.3, libtinfo.so.6, libuuid.so.1, libz.so.1, libzstd.so.1. Not checked: GLIBC symbol-version requirements (not parsed) and dlopen-time dependencies. Satisfaction presumes the loader can find them: with no ld.so.cache, lookup falls back to default dirs /lib, /usr/lib (x86_64 multiarch dir `/usr/lib/x86_64-linux-gnu` is searched by Debian glibc builds default path, but this relies on /lib symlinks again).

## 5. Would pure file extraction give a working python3.13?

Interpreter file: only `/usr/bin/python3.13` (6,832,784 bytes, 0755, ELF PIE executable, DT_NEEDED libm.so.6, libz.so.1, libexpat.so.1, libc.so.6; libpython is statically linked, there is no libpython3.13.so in any package). No `/usr/bin/python3` symlink (comes from python3-minimal), no other /usr/bin entries or symlinks from python3.13-minimal.

stdlib: `/usr/lib/python3.13` provided by libpython3.13-minimal (288 files: os.py, site.py, encodings, ssl.py, zipimport, `_sysconfigdata` etc.) and libpython3.13-stdlib (366 files). No .pyc files are shipped (compiled in postinst; not required to run).

lib-dynload: libpython3.13-minimal provides `_hashlib`, `_ssl`; libpython3.13-stdlib provides 50 modules (_ctypes, _sqlite3, _decimal, _lzma, _bz2, readline, _curses, _uuid, ...). `/etc/python3.13/sitecustomize.py` is provided and `/usr/lib/python3.13/sitecustomize.py` links to it.

**Conclusion:** the file tree contains the interpreter, stdlib, lib-dynload and every DT_NEEDED library, so the interpreter can find its stdlib (landmark `/usr/lib/python3.13/os.py` and `lib-dynload`) PROVIDED the root also has the following, which no closure package supplies:

1. `/lib` and `/lib64` usrmerge symlinks (needed for PT_INTERP `/lib64/ld-linux-x86-64.so.2`); from base-files/base image.
2. `/usr/bin/python3` symlink (python3-minimal), if callers use that name.
3. `/etc/ld.so.cache` and ldconfig (libc-bin) are absent; the loader falls back to default dirs, which works only if `/usr/lib/x86_64-linux-gnu` is a default dir for this glibc build (Debian glibc normally has it compiled in; run-time, not verified here).
4. `/etc/localtime` (target of the `tzdata` `/usr/share/zoneinfo/localtime` link; dangling), `/etc/ssl/openssl.cnf` and CA certificates (openssl, ca-certificates), `/usr/lib/python3/dist-packages` (python3-minimal), `/etc/passwd`, `/etc/nsswitch.conf` and `/dev`, `/proc`, `/tmp` (base).
5. All maintainer-script effects (listed in section 3): pyc compilation, alternatives, ldconfig triggers, debconf/tzdata configuration, dpkg status database. None is needed for a bare interpreter start but a dpkg-managed state would not exist.

Missing from the closure: libc-bin (ldconfig, ld.so.cache generation, iconv, locale tools) and base-files (usrmerge symlinks).

## Limits

Only static inspection was done. Nothing was run, so the claim "python starts" is NOT tested; runtime behaviour, symbol-version compatibility and loader search path are unverified. Metadata comes from the package archives as supplied; hashes of the .deb files are in the P2-1 manifest, not re-verified here.

## Reviewer corrections (independent offline review, 2026-12-06, applied)
- Section 5 item 5: remove "alternatives". No script uses update-alternatives.
- Section 4: `/lib64 -> usr/lib64` alone satisfies PT_INTERP (`/usr/lib64/ld-linux-x86-64.so.2` is a relative link into `../lib/x86_64-linux-gnu/`); `/lib -> usr/lib` is needed only for library search-path fallbacks (inference).
- Recomputed independently: all totals (2014 entries, 346 ELF, 0 setuid/setgid/hardlinks/devices, 2 absolute symlinks) and 0 unmet DT_NEEDED across all 346 ELF files plus `libpdfium.so`.
