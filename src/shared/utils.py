"""
Utility functions for Optimax system
"""
import os
import logging
import json
import hashlib
import uuid
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
from decimal import Decimal
import phonenumbers
from django.utils import timezone
from django.conf import settings
from django.core.cache import cache
from django.db import models

logger = logging.getLogger(__name__)

class OptimaxUtils:
    """Main utility class for Optimax system"""
    
    @staticmethod
    def get_project_root() -> Path:
        """Get project root in cross-platform way"""
        return Path(__file__).parent.parent.parent
    
    @staticmethod
    def ensure_path(path: str) -> Path:
        """Ensure directory exists (cross-platform)"""
        path_obj = Path(path)
        path_obj.mkdir(parents=True, exist_ok=True)
        return path_obj
    
    @staticmethod
    def setup_logging(name: str, level: str = 'INFO') -> logging.Logger:
        """Setup logging for modules"""
        logger = logging.getLogger(name)
        
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
            logger.setLevel(getattr(logging, level))
            
        return logger
    
    @staticmethod
    def safe_int(value, default=0) -> int:
        """Safely convert to int with default"""
        try:
            return int(value)
        except (ValueError, TypeError):
            return default
    
    @staticmethod
    def safe_float(value, default=0.0) -> float:
        """Safely convert to float with default"""
        try:
            return float(value)
        except (ValueError, TypeError):
            return default
    
    @staticmethod
    def generate_unique_id(prefix: str = '') -> str:
        """Generate unique ID with optional prefix"""
        unique_id = str(uuid.uuid4())[:8]
        return f"{prefix}{unique_id}" if prefix else unique_id
    
    @staticmethod
    def format_phone_number(phone_number: str, country_code: str = 'US') -> str:
        """Format phone number using phonenumbers library"""
        try:
            parsed_number = phonenumbers.parse(phone_number, country_code)
            return phonenumbers.format_number(parsed_number, phonenumbers.PhoneNumberFormat.E164)
        except Exception as e:
            logger.warning(f"Failed to format phone number {phone_number}: {e}")
            return phone_number
    
    @staticmethod
    def validate_phone_number(phone_number: str, country_code: str = 'US') -> bool:
        """Validate phone number"""
        try:
            parsed_number = phonenumbers.parse(phone_number, country_code)
            return phonenumbers.is_valid_number(parsed_number)
        except Exception:
            return False
    
    @staticmethod
    def calculate_call_duration(start_time: datetime, end_time: datetime) -> int:
        """Calculate call duration in seconds"""
        if not start_time or not end_time:
            return 0
        duration = end_time - start_time
        return int(duration.total_seconds())
    
    @staticmethod
    def format_duration(seconds: int) -> str:
        """Format duration in HH:MM:SS format"""
        if not seconds:
            return "00:00:00"
        
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        seconds = seconds % 60
        
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    
    @staticmethod
    def parse_asterisk_timestamp(timestamp_str: str) -> Optional[datetime]:
        """Parse Asterisk timestamp to datetime"""
        try:
            # Asterisk timestamp is seconds since epoch
            timestamp_float = float(timestamp_str)
            return datetime.fromtimestamp(timestamp_float, tz=timezone.utc)
        except (ValueError, TypeError):
            return None
    
    @staticmethod
    def get_file_size(file_path: str) -> int:
        """Get file size in bytes"""
        try:
            return os.path.getsize(file_path)
        except OSError:
            return 0
    
    @staticmethod
    def format_file_size(bytes_size: int) -> str:
        """Format file size in human readable format"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_size < 1024.0:
                return f"{bytes_size:.2f} {unit}"
            bytes_size /= 1024.0
        return f"{bytes_size:.2f} TB"
    
    @staticmethod
    def clean_filename(filename: str) -> str:
        """Clean filename by removing invalid characters"""
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            filename = filename.replace(char, '_')
        return filename
    
    @staticmethod
    def get_cache_key(prefix: str, *args) -> str:
        """Generate cache key with prefix and arguments"""
        key_parts = [prefix] + [str(arg) for arg in args]
        return ':'.join(key_parts)
    
    @staticmethod
    def cache_get_or_set(key: str, default_func, timeout=300):
        """Get from cache or set using default function"""
        value = cache.get(key)
        if value is None:
            value = default_func()
            cache.set(key, value, timeout)
        return value

class JSONEncoder(json.JSONEncoder):
    """Custom JSON encoder for Django models and datetime"""
    
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        elif isinstance(obj, timedelta):
            return str(obj)
        elif isinstance(obj, Decimal):
            return float(obj)
        elif isinstance(obj, models.Model):
            return str(obj)
        elif hasattr(obj, '__dict__'):
            return obj.__dict__
        return super().default(obj)

class PerformanceTimer:
    """Context manager for performance timing"""
    
    def __init__(self, name: str = "Operation"):
        self.name = name
        self.start_time = None
    
    def __enter__(self):
        self.start_time = timezone.now()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        end_time = timezone.now()
        duration = (end_time - self.start_time).total_seconds()
        logger.info(f"{self.name} completed in {duration:.3f} seconds")

class DataValidator:
    """Data validation utilities"""
    
    @staticmethod
    def validate_email(email: str) -> bool:
        """Basic email validation"""
        import re
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return bool(re.match(pattern, email))
    
    @staticmethod
    def validate_queue_name(name: str) -> bool:
        """Validate queue name format"""
        import re
        pattern = r'^[a-zA-Z0-9_-]{1,50}$'
        return bool(re.match(pattern, name))
    
    @staticmethod
    def validate_agent_id(agent_id: str) -> bool:
        """Validate agent ID format"""
        import re
        pattern = r'^[a-zA-Z0-9_-]{1,20}$'
        return bool(re.match(pattern, agent_id))
    
    @staticmethod
    def sanitize_string(value: str) -> str:
        """Sanitize string by removing potentially dangerous characters"""
        import html
        return html.escape(value.strip())

class ConfigHelper:
    """Configuration helper utilities"""
    
    @staticmethod
    def get_asterisk_config() -> Dict[str, Any]:
        """Get Asterisk configuration from settings"""
        return getattr(settings, 'OPTIMAX_CONFIG', {})
    
    @staticmethod
    def is_feature_enabled(feature_name: str) -> bool:
        """Check if a feature is enabled"""
        features = getattr(settings, 'ENABLED_FEATURES', {})
        return features.get(feature_name, False)
    
    @staticmethod
    def get_database_stats() -> Dict[str, Any]:
        """Get database statistics"""
        from django.db import connection
        stats = {}
        
        with connection.cursor() as cursor:
            # Get table sizes
            cursor.execute("""
                SELECT table_name, table_rows, data_length, index_length
                FROM information_schema.tables 
                WHERE table_schema = DATABASE()
            """)
            
            for table_name, rows, data_length, index_length in cursor.fetchall():
                stats[table_name] = {
                    'rows': rows,
                    'data_size': data_length or 0,
                    'index_size': index_length or 0,
                    'total_size': (data_length or 0) + (index_length or 0)
                }
        
        return stats

# Utility functions (module level)
def get_client_ip(request):
    """Get client IP address from request"""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0]
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip

def truncate_string(value: str, max_length: int = 100) -> str:
    """Truncate string to maximum length"""
    if len(value) <= max_length:
        return value
    return value[:max_length-3] + '...'

def convert_seconds_to_hms(seconds: int) -> Dict[str, int]:
    """Convert seconds to hours, minutes, seconds"""
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    seconds = seconds % 60
    return {'hours': hours, 'minutes': minutes, 'seconds': seconds}