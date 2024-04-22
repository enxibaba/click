#!/bin/bash

docker run -v "$(pwd):/src/" batonogov/pyinstaller-linux:python-3.10
