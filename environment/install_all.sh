#!/bin/sh
# Public Harbor runtime recipe. No task facts, reference values, or scorer.
set -eu
cd /opt/dcfeval-runtime
/bin/sh base_install.sh
mkdir -p /opt/dcfeval-pydantic
cp -a pydantic/. /opt/dcfeval-pydantic/
/bin/sh /opt/dcfeval-pydantic/install.sh
