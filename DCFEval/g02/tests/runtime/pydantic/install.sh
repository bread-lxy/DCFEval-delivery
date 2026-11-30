#!/bin/sh
# Versioned public Python dependencies; every wheel is local and hash-locked.
set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=2 -o Acquire::https::Timeout=30 update
apt-get -o Acquire::Retries=2 -o Acquire::https::Timeout=30 install -y --no-install-recommends python3-venv
/usr/bin/python3 -m venv --system-site-packages /opt/dcfeval-venv
/opt/dcfeval-venv/bin/python -m pip install --no-index --no-deps --require-hashes \
  --find-links=/opt/dcfeval-pydantic/wheels -r /opt/dcfeval-pydantic/requirements.lock
/opt/dcfeval-venv/bin/python -m pip check
/opt/dcfeval-venv/bin/python -c 'import json,pydantic,jsonschema,uno,openpyxl; from decimal import Decimal; from importlib.metadata import version; from pydantic import TypeAdapter; assert pydantic.__version__=="2.12.5"; assert version("jsonschema")=="4.23.0"; assert TypeAdapter(int).validate_json("2",strict=True)==2; jsonschema.Draft202012Validator({"type":"number"}).validate(Decimal("1.1234567890123456789")); print(json.dumps({"pydantic":pydantic.__version__,"jsonschema":version("jsonschema"),"uno_import":True,"openpyxl":openpyxl.__version__,"decimal_jsonschema_check":True}))' > /opt/dcfeval-pydantic/installed_modules.json
dpkg-query -W -f='${binary:Package}\t${Version}\t${Architecture}\n' > /opt/dcfeval-pydantic/dpkg-packages.tsv
apt-get clean
rm -rf /var/lib/apt/lists/*
