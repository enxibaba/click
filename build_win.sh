#!/bin/bash

docker run -v "$(pwd):/src/" batonogov/pyinstaller-windows:python-3.10
docker run -v "$(pwd):/src/" -e SPECFILE=./plugins_service_app.spec batonogov/pyinstaller-windows:python-3.10

docker run -v "$(pwd):/src/" --entrypoint /bin/sh batonogov/pyinstaller-windows:python-3.10 -c "pip install -r /src/requirements.txt && /entrypoint.sh"