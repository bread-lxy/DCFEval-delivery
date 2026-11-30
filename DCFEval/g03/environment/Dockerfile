FROM docker.io/library/ubuntu@sha256:9a04f13b3f80ef056361e30868593b1cfd2279fe19e4081cb93a90bf56819d6a
COPY runtime/ /opt/dcfeval-runtime/
WORKDIR /opt/dcfeval-runtime
RUN ["/bin/sh", "/opt/dcfeval-runtime/install_all.sh"]
WORKDIR /app
COPY public/ /app/
