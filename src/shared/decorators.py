"""
Custom decorators for Optimax system
"""
import functools
import time
import logging
from typing import Callable, Any
from django.http import JsonResponse
from django.core.cache import cache
from django.contrib.auth.decorators import user_passes_test
from django.views.decorators.csrf import csrf_exempt

logger = logging.getLogger(__name__)

def timer_decorator(func: Callable) -> Callable:
    """Decorator to measure function execution time"""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        execution_time = end_time - start_time
        logger.debug(f"Function {func.__name__} executed in {execution_time:.4f} seconds")
        return result
    return wrapper

def cache_result(timeout: int = 300):
    """Decorator to cache function results"""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # Create cache key from function name and arguments
            cache_key = f"{func.__name__}:{str(args)}:{str(kwargs)}"
            result = cache.get(cache_key)
            
            if result is None:
                result = func(*args, **kwargs)
                cache.set(cache_key, result, timeout)
            else:
                logger.debug(f"Cache hit for {cache_key}")
                
            return result
        return wrapper
    return decorator

def require_permission(permission_level: str):
    """Decorator to require specific permission level"""
    def decorator(view_func: Callable) -> Callable:
        @functools.wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return JsonResponse({
                    'error': 'Authentication required',
                    'code': 401
                }, status=401)
            
            # Check user's permission level (simplified - will be enhanced with proper permissions)
            user_level = getattr(request.user, 'permission_level', 'agent')
            permission_hierarchy = ['agent', 'supervisor', 'administrator', 'system_admin']
            
            if permission_hierarchy.index(user_level) < permission_hierarchy.index(permission_level):
                return JsonResponse({
                    'error': 'Insufficient permissions',
                    'code': 403,
                    'required_level': permission_level,
                    'user_level': user_level
                }, status=403)
            
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator

def handle_exceptions(default_response: Any = None):
    """Decorator to handle exceptions gracefully"""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                logger.error(f"Exception in {func.__name__}: {str(e)}", exc_info=True)
                
                if default_response is not None:
                    return default_response
                
                # For views, return JSON error response
                if len(args) > 0 and hasattr(args[0], 'META'):  # It's a request
                    return JsonResponse({
                        'error': 'Internal server error',
                        'code': 500,
                        'message': str(e) if hasattr(e, 'message') else str(e)
                    }, status=500)
                
                raise  # Re-raise if not a view function
        return wrapper
    return decorator

def validate_parameters(required_params: list = None, optional_params: list = None):
    """Decorator to validate function parameters"""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # For class methods, skip self
            actual_args = args[1:] if args and hasattr(args[0], func.__name__) else args
            
            # Check required parameters
            if required_params:
                for param in required_params:
                    if param not in kwargs and param not in actual_args:
                        raise ValueError(f"Required parameter '{param}' is missing")
            
            # Validate parameter types (basic validation)
            for param, value in kwargs.items():
                if param in (optional_params or []) + (required_params or []):
                    if value is None and param in required_params:
                        raise ValueError(f"Required parameter '{param}' cannot be None")
            
            return func(*args, **kwargs)
        return wrapper
    return decorator

def async_timer_decorator(func: Callable) -> Callable:
    """Decorator to measure async function execution time"""
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        start_time = time.time()
        result = await func(*args, **kwargs)
        end_time = time.time()
        execution_time = end_time - start_time
        logger.debug(f"Async function {func.__name__} executed in {execution_time:.4f} seconds")
        return result
    return wrapper

def rate_limit(rate: str = '100/hour', key_func: Callable = None):
    """Simple rate limiting decorator"""
    def decorator(view_func: Callable) -> Callable:
        @functools.wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if key_func:
                cache_key = key_func(request)
            else:
                cache_key = f"rate_limit:{request.META.get('REMOTE_ADDR')}:{view_func.__name__}"
            
            # Parse rate string (e.g., '100/hour')
            try:
                num_requests, period = rate.split('/')
                num_requests = int(num_requests)
                
                if period == 'second':
                    timeout = 1
                elif period == 'minute':
                    timeout = 60
                elif period == 'hour':
                    timeout = 3600
                elif period == 'day':
                    timeout = 86400
                else:
                    timeout = 3600  # Default to hour
            except ValueError:
                num_requests = 100
                timeout = 3600
            
            current = cache.get(cache_key, 0)
            
            if current >= num_requests:
                return JsonResponse({
                    'error': 'Rate limit exceeded',
                    'code': 429,
                    'limit': rate,
                    'retry_after': timeout
                }, status=429)
            
            cache.set(cache_key, current + 1, timeout)
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator

# Common permission decorators
require_agent = require_permission('agent')
require_supervisor = require_permission('supervisor')
require_administrator = require_permission('administrator')
require_system_admin = require_permission('system_admin')