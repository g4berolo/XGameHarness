#!/bin/bash
# Compatibility entry point for older Claude hook registrations.
dir="$(cd "$(dirname "$0")" && pwd)"
exec bash "$dir/run-python.sh" "$dir/dispatch.py" git
