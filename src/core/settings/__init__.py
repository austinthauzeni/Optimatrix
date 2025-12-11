import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Add src to Python path
sys.path.insert(0, str(BASE_DIR))

# Import base settings
from .base import *

# Determine environment and load appropriate settings
DJANGO_ENV = os.getenv('DJANGO_ENV', 'development')

if DJANGO_ENV == 'production':
    from .production import *
elif DJANGO_ENV == 'docker':
    from .docker import *
else:
    from .development import *

# Load any local overrides
try:
    from .local import *
except ImportError:
    pass