"""Run the server: python3 -m radiator"""
from werkzeug.serving import run_simple

from .app import create_app
from .config import Config

cfg = Config.from_env()
run_simple(cfg.host, cfg.port, create_app(cfg), threaded=True)
