ARG BASE_IMAGE
FROM ${BASE_IMAGE}
COPY . /opt/dcfeval-pydantic/
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    /bin/sh /opt/dcfeval-pydantic/install.sh
ENV PATH="/opt/dcfeval-venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
WORKDIR /app
