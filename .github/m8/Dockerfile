FROM ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    libasound2t64 libcap2 libssl3t64 libstdc++6 libgcc-s1 libzstd1 libsqlite3-0 libcurl4t64 \
    && dpkg-query -W && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/m8
COPY test codex-app-server SHA256SUMS inside.sh ./
RUN chmod 0555 test codex-app-server inside.sh && sha256sum -c SHA256SUMS \
    && ldd ./test && ldd ./codex-app-server
USER 10001:10001
ENTRYPOINT ["/usr/bin/env","-i","PATH=/usr/bin:/bin","HOME=/tmp/home","TMPDIR=/tmp","LC_ALL=C","/bin/bash","/opt/m8/inside.sh"]
