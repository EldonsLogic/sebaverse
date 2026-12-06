# Parser P2-1 analyst A: maintainer scripts, triggers, commands (2026-12-06)

Authority: AUTH-037. Method: every control tar member read in memory through `work/p2-1-scripts/debread.py` (`python3 -I`, script `work/p2-1-scripts/a/dump.py`, raw dump `work/p2-1/a/raw.json`). Nothing was executed, extracted, installed or fetched. Per-script sha256 and command lists: `parser-p2-1-scripts-2026-12-06.json`.
Labels: **READ** = taken from file text; **INFER** = dpkg/debconf semantics (dpkg is not in the closure and was not read).

## Per-package table
Classes: i = runs closure-shipped code; ii = runs only parent-image tools; iii = touches /etc, dpkg diversion db, triggers, systemd, debconf db (never network, users/groups, alternatives, setuid in this closure); iv = declarative only.

| package | version | maintainer scripts | triggers | conffiles | class |
|---|---|---|---|---|---|
| debconf | 1.5.91 | postinst,config | - | /etc/apt/apt.conf.d/70debconf,/etc/debconf.conf | i,i-weak,ii,iii-debconf-db,iv-effectively |
| gcc-14-base | 14.2.0-19 | none | - | - | iv |
| libbz2-1.0 | 1.0.8-6 | none | activate-noawait ldconfig | - | iv |
| libc6 | 2.41-12+deb13u5 | preinst,postinst,postrm | activate-noawait ldconfig | /etc/ld.so.conf.d/x86_64-linux-gnu.conf | ii,iii-diversions,iii-diversions,/lib64-symlink,iii-dpkg-trigger,systemd-guarded |
| libdb5.3t64 | 5.3.28+dfsg2-9 | none | activate-noawait ldconfig | - | iv |
| libexpat1 | 2.9.0-1~deb13u1 | none | activate-noawait ldconfig | - | iv |
| libffi8 | 3.4.8-2 | none | activate-noawait ldconfig | - | iv |
| libgcc-s1 | 14.2.0-19 | none | activate-noawait ldconfig | - | iv |
| liblzma5 | 5.8.1-1+deb13u2 | none | activate-noawait ldconfig | - | iv |
| libncursesw6 | 6.5+20250216-2 | none | activate-noawait ldconfig | - | iv |
| libpython3.13-minimal | 3.13.5-2+deb13u5 | postinst,prerm,postrm | - | /etc/python3.13/sitecustomize.py | ii,iii-/etc-conffile-purge,iii-removal-only |
| libpython3.13-stdlib | 3.13.5-2+deb13u5 | prerm | - | - | ii,iii-removal-only |
| libreadline8t64 | 8.2-6 | preinst,postrm | activate-noawait ldconfig | - | ii,iii-diversions |
| libsqlite3-0 | 3.46.1-7+deb13u2 | none | activate-noawait ldconfig | - | iv |
| libssl3t64 | 3.5.10-1~deb13u1 | none | activate-noawait ldconfig | - | iv |
| libtinfo6 | 6.5+20250216-2 | none | activate-noawait ldconfig | - | iv |
| libuuid1 | 2.41.5-0+deb13u1 | none | activate-noawait ldconfig | - | iv |
| libzstd1 | 1.5.7+dfsg-1+deb13u1 | none | activate-noawait ldconfig | - | iv |
| media-types | 13.0.0 | none | - | /etc/mime.types | iv |
| netbase | 6.5 | postinst,postrm | - | /etc/ethertypes,/etc/protocols,/etc/rpc,/etc/services | ii,iii-/etc |
| openssl-provider-legacy | 3.5.10-1~deb13u1 | none | - | - | iv |
| python3.13-minimal | 3.13.5-2+deb13u5 | preinst,postinst,prerm,postrm | - | - | i,ii,iii-/usr/local-perms-setgid-conditional,binfmt-conditional,iii-/var/lib,iii-removal-only |
| readline-common | 8.2-6 | postinst,postrm | - | - | ii,iii-/etc |
| tzdata | 2026f-0+deb13u1 | postinst,postrm,config | - | - | i,ii,iii-/etc,iii-/etc/localtime,debconf-db,iii-debconf-db |
| zlib1g | 1.3.dfsg+really1.3.1-1+deb13u1 | none | activate-noawait ldconfig | - | iv |

READ facts: 16 of 25 control tars have no maintainer script at all (gcc-14-base, libbz2-1.0, libdb5.3t64, libexpat1, libffi8, libgcc-s1, liblzma5, libncursesw6, libsqlite3-0, libssl3t64, libtinfo6, libuuid1, libzstd1, media-types, openssl-provider-legacy, zlib1g). Exactly: scripts exist in debconf, libc6, libpython3.13-minimal, libpython3.13-stdlib, libreadline8t64, netbase, python3.13-minimal, readline-common, tzdata (9 packages). No package uses update-alternatives, update-rc.d, deb-systemd-helper, ucf, install-info, py3compile/py3clean, dpkg-maintscript-helper, adduser/useradd, or any network tool (READ; no `#DEBHELPER#` leftovers, only a dh_installdebconf snippet in libc6/tzdata postrm). No setuid/setgid/hardlink/special entry in any data tar (READ via debread entries). No `.pyc` in the libpython3.13-minimal and libpython3.13-stdlib data tars (the only two checked).

## Triggers (READ)
15 packages ship `triggers` containing only `activate-noawait ldconfig` (libbz2-1.0, libc6, libdb5.3t64, libexpat1, libffi8, libgcc-s1, liblzma5, libncursesw6, libreadline8t64, libsqlite3-0, libssl3t64, libtinfo6, libuuid1, libzstd1, zlib1g). No `interest` lines anywhere. libc6 postinst additionally runs `dpkg-trigger --no-await libc-upgrade`. INFER: the ldconfig trigger is consumed by libc-bin (parent image, not in closure), which would run its /sbin/ldconfig (parent version, not the closure libc6 version) once at end. No py3compile/bytecode trigger exists (Debian python3.13 bytecode is done by python3.13/python3 packages, not in closure; the stdlib ships 311 .py with no .pyc).

## Scripts that run closure code at install time (B1a)
1. **python3.13-minimal postinst** (READ): `/usr/bin/python3.13 -E -S /usr/lib/python3.13/py_compile.py $files` over the 288 `.py` files of libpython3.13-minimal (list from `dpkg -L`). Only script that executes the closure interpreter. Output: `__pycache__` .pyc only; failure of python would fail the install (`set -e`). The `-O` pass and `rtinstall` hooks are unreachable (`bc=no` hard-coded; `/etc/python/debian_config` absent).
2. **tzdata postinst** (READ+INFER): sources debconf confmodule and calls `db_get`; INFER the confmodule re-execs `/usr/share/debconf/frontend` (perl script shipped by debconf, in closure) with parent perl. Result: `/etc/localtime -> /usr/share/zoneinfo/Etc/UTC`. `config` scripts of debconf/tzdata only run under apt dpkg-preconfigure (INFER).
3. **libc6 preinst/postinst** (READ): run parent tools only (sh, sed, dpkg-divert, dpkg-trigger, ischroot, perl -e ""). INFER: postinst runs after libc6 is unpacked, so every dynamic binary it spawns already loads the new libc6 (implicit closure code).
4. debconf postinst only sources confmodule, no db call (no perl spawn).

Everything else is class ii/iii: libreadline8t64 preinst (`dpkg-divert --add --no-rename` x4), libc6 preinst (`dpkg-divert --add --no-rename` for `/lib64/ld-linux-x86-64.so.2`; creates `/lib64 -> usr/lib64` only if `/lib` is a symlink and `/lib64` is missing; refuses with exit 1 if `/lib64` is a real directory), netbase postinst (writes /etc/hosts and /etc/networks if missing), readline-common postinst (`cp -p /usr/share/readline/inputrc /etc/inputrc`), python3.13-minimal preinst (`mkdir -p /var/lib/python; touch .../python3.13_installed`) and postinst (/usr/local/lib/python3.13/dist-packages creation, mode 755 root, or 2755 root:staff only if /etc/staff-group-for-usr-local exists; `update-binfmts --import` only if binfmt-support present, which is not in the closure). prerm/postrm scripts (libpython3.13-*, python3.13-minimal, libc6, libreadline8t64, netbase, readline-common, tzdata) act on remove/upgrade/purge only (INFER: not run on fresh install).

## B1a versus B1b
Which scripts matter for correctness (INFER unless stated):
- **ldconfig cache**: not needed for the parser. glibc falls back to default dirs (/lib/x86_64-linux-gnu, /usr/lib/x86_64-linux-gnu) without /etc/ld.so.cache, and the libs are in `/usr/lib/x86_64-linux-gnu` (READ). A cache only speeds lookup and matters for `ctypes.util.find_library` (uses ldconfig/gcc, absent). Loading libpdfium by absolute path or from the wheel directory does not need it. Under B1a the parent's libc-bin would run ldconfig anyway.
- **Python bytecode**: B1a compiles only libpython3.13-minimal (288 files). The 311 stdlib files stay uncompiled even in B1a, since byte-compilation belongs to packages outside the closure. Python works without .pyc (slower startup; writes __pycache__ at runtime if writable, otherwise none). So bytecode is a performance property, not correctness.
- **/etc/ssl, CA certs, alternatives**: no package here ships /etc/ssl, openssl.cnf or CA certificates (READ: libssl3t64 has no /etc entries; ca-certificates and openssl are not in the closure). No script touches them. Both B1a and B1b are identical here; any TLS verification need must be supplied elsewhere (likely irrelevant offline). No alternatives are used; `/usr/bin/python3` is NOT shipped (python3-minimal not in closure): only `/usr/bin/python3.13` exists in either mode.
- **/etc files**: netbase (hosts/networks created by script; conffiles shipped as data), readline-common (`/etc/inputrc` only via script), tzdata (`/etc/localtime` only via script), `/etc/mime.types` (media-types, data file, no script), `/etc/python3.13/sitecustomize.py` (data). Python `zoneinfo` reads /usr/share/zoneinfo directly (data), so /etc/localtime is not required; `mimetypes` uses data /etc/mime.types.
- **dpkg state**: B1b needs a builder-authored status file; the postinst of python3.13-minimal uses `dpkg -L`, which B1b would not run. libc6/libreadline diversions are dpkg-db entries only.
- **Layout (important for B1b)**: libc6 ships `/usr/lib64/ld-linux-x86-64.so.2` (symlink) and the loader at `/usr/lib/x86_64-linux-gnu/` (READ). The ELF interpreter path `/lib64/ld-linux-x86-64.so.2` resolves only if the base provides merged-usr symlinks `/lib -> usr/lib` and `/lib64 -> usr/lib64` (script only creates `/lib64` when `/lib` is already a symlink). B1b on a non-merged base would produce unbootable binaries; the debian:trixie-slim parent has these (INFER).

Would B1b miss anything functionally required to run the parser? INFER: no for python3.13 interpreter (ships binary, stdlib, libpython3.13-minimal), libssl/libcrypto (plain .so in /usr/lib/x86_64-linux-gnu with openssl-provider-legacy modules), and ctypes (stdlib ships `_ctypes.cpython-313-x86_64-linux-gnu.so`, needs libffi8 present in closure) loading libpdfium via absolute path. B1b would miss: pycache for 288 files (performance), `/etc/localtime`,`/etc/hosts`,`/etc/networks`,`/etc/inputrc`, `/var/lib/python`, `/usr/local/lib/python3.13/dist-packages`, dpkg diversion/status bookkeeping, and the ldconfig cache. Python site-packages for Debian layout: `/usr/local/lib/python3.13/dist-packages` absent is harmless (sys.path entries need not exist).
B1a executes closure code at build time in exactly two places: python3.13 (py_compile) and debconf perl frontend (tzdata); plus implicit new-libc6 loading for later scripts, with the extra risk that parent's older libc-bin/ldconfig runs against a newer libc6 (INFER).

## Not determined
- Exact contents of the parent debian:trixie-slim (which of the 25 are already present, libc-bin version, whether ischroot/binfmt exist): not inspected.
- Whether the PyPDFium2 libpdfium .so has DT_NEEDED beyond libc/libm/libdl/libpthread (e.g. libstdc++6 is NOT in the closure): wheel not loaded or read; flag for the wheel analyst.
- Exact dpkg/debconf runtime behaviour (confmodule frontend re-exec, template loading under plain dpkg, trigger processing): inference only.

## Reviewer corrections (independent offline review, 2026-12-06, applied)
- **Corrects the debconf and libc6 rows and the B1a list above.** Debconf's `/usr/share/debconf/confmodule` re-execs the debconf frontend (perl, shipped in `debconf`, in the closure) as soon as it is sourced when `DEBIAN_HAS_FRONTEND` is unset, before any `db_*` call. So debconf postinst, tzdata postinst and (when confmodule is present) libc6 preinst/postinst run closure-shipped perl code. B1a closure-code executions are therefore: python3.13 `py_compile`, the debconf perl frontend (debconf, tzdata, possibly libc6), plus implicit new-libc6 loading. The debconf "no perl spawn" statement is wrong.
- libc6 postinst also contains `invoke-rc.d <svc> status/reload/restart` loops (upgrade from <2.41 only, not in a chroot) and a guarded `systemctl daemon-reexec`. Neither path runs on a fresh install.
