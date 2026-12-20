# AUTH-033 Option C: offline exec-form /sbin/apk bootstrap for 7 verified packages.
# Never invokes /bin/sh; requires host-verified apks/ build context and --network none.
FROM docker.io/library/postgres@sha256:e80acae3f1109e8e4533618b594918936f2858c63afc7204c4773148a673add8
RUN --mount=type=bind,source=apks,target=/tmp/sebaverse-apks,readonly ["/sbin/apk", "add", "--no-network", "--no-scripts", "--no-cache", "--upgrade", "/tmp/sebaverse-apks/libcrypto3-3.5.10-r0.apk", "/tmp/sebaverse-apks/libssl3-3.5.10-r0.apk", "/tmp/sebaverse-apks/busybox-1.37.0-r35.apk", "/tmp/sebaverse-apks/busybox-binsh-1.37.0-r35.apk", "/tmp/sebaverse-apks/ssl_client-1.37.0-r35.apk", "/tmp/sebaverse-apks/libxml2-2.13.9-r5.apk", "/tmp/sebaverse-apks/krb5-libs-1.22.4-r0.apk"]
COPY --chmod=0755 gosu-disabled.sh /usr/local/bin/gosu
USER postgres
