"""V4 Team Coordination API."""

from .main import app
from .models import *
from .endpoints import *

__all__ = ["app"]