# `python -m uabs_toolbox` runs the same stdio MCP server as the uabs-toolbox command.
import sys

from .server import main

sys.exit(main())
