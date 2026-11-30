#!/bin/sh
# The oracle supplies its workbook through the same candidate artifact paths.
set -eu
cp /solution/reference.xlsx /app/output.xlsx
cp /solution/bindings.json /app/bindings.json
