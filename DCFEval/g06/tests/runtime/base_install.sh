#!/bin/sh
# Public dependency build only. No task data, answers, or finance solver.
set -eu
cd /opt/dcfeval-runtime
printf '%s  %s\n' '641de77d8f142cfd62a1a6f964ba67b20754d3337c480efb529d086075a06c9a' 'vendor/ca-certificates_20240203_all.deb' | sha256sum -c -
# Ubuntu's minimal image has no CA bundle. Extract this public, pinned package
# with dpkg to let apt authenticate HTTPS. apt then installs ca-certificates
# and its dependencies normally from the signed, fixed archive snapshot.
mkdir -p /tmp/dcfeval-ca-bootstrap /etc/ssl/certs
dpkg-deb -x vendor/ca-certificates_20240203_all.deb /tmp/dcfeval-ca-bootstrap
cat /tmp/dcfeval-ca-bootstrap/usr/share/ca-certificates/mozilla/*.crt > /etc/ssl/certs/ca-certificates.crt
cp ubuntu.sources /etc/apt/sources.list.d/ubuntu.sources
export DEBIAN_FRONTEND=noninteractive
rm -f /etc/apt/apt.conf.d/docker-clean
apt-get -o Acquire::Retries=2 -o Acquire::https::Timeout=30 update
apt-get -o Acquire::Retries=2 -o Acquire::https::Timeout=30 install -y --no-install-recommends \
  ca-certificates curl fonts-dejavu-core libreoffice-calc \
  poppler-utils python3 python3-openpyxl python3-uno unzip zip
mkdir -p /opt/dcfeval-runtime/build-record
dpkg-query -W -f='${binary:Package}\t${Version}\t${Architecture}\n' > /opt/dcfeval-runtime/build-record/dpkg-packages.tsv
python3 --version > /opt/dcfeval-runtime/build-record/python-version.txt
libreoffice --version > /opt/dcfeval-runtime/build-record/libreoffice-version.txt
python3 -c 'import json,sys,uno,openpyxl; print(json.dumps({"python":sys.version,"openpyxl":openpyxl.__version__,"uno_import":True}))' > /opt/dcfeval-runtime/build-record/python-modules.json
sha256sum /usr/bin/python3.12 /usr/lib/libreoffice/program/soffice.bin > /opt/dcfeval-runtime/build-record/executables.sha256
apt-get clean
rm -rf /tmp/dcfeval-ca-bootstrap /var/lib/apt/lists/*
