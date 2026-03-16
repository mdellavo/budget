#!/bin/bash
./venv/bin/pytest && cd frontend && npm test -- --run && cd .. && pre-commit run --all-files
