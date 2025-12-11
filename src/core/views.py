"""
Core views for Optimax system
"""
import logging
from django.shortcuts import render
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.conf import settings

logger = logging.getLogger(__name__)

def home(request):
    """
    Home page view
    """
    context = {
        'system_name': settings.OPTIMAX_CONFIG.get('SYSTEM_NAME', 'Optimax'),
        'company_name': settings.OPTIMAX_CONFIG.get('COMPANY_NAME', 'Your Company'),
        'current_time': timezone.now(),
        'version': '1.0.0',
    }
    
    return render(request, 'home.html', context)

@csrf_exempt
@require_http_methods(["GET"])
def health_check(request):
    """
    Comprehensive health check endpoint
    """
    from django.db import connection
    from django.core.cache import cache
    import redis
    import psutil
    import os
    
    health_status = {
        'status': 'healthy',
        'timestamp': timezone.now().isoformat(),
        'version': '1.0.0',
        'checks': {}
    }
    
    # Database check
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        health_status['checks']['database'] = {
            'status': 'healthy',
            'response_time': 'ok'
        }
    except Exception as e:
        health_status['checks']['database'] = {
            'status': 'unhealthy',
            'error': str(e)
        }
        health_status['status'] = 'unhealthy'
    
    # Cache check
    try:
        cache.set('health_check', 'ok', 10)
        if cache.get('health_check') == 'ok':
            health_status['checks']['cache'] = {
                'status': 'healthy',
                'response_time': 'ok'
            }
        else:
            health_status['checks']['cache'] = {
                'status': 'unhealthy',
                'error': 'Cache set/get failed'
            }
            health_status['status'] = 'unhealthy'
    except Exception as e:
        health_status['checks']['cache'] = {
            'status': 'unhealthy',
            'error': str(e)
        }
        health_status['status'] = 'unhealthy'
    
    # Redis check
    try:
        r = redis.Redis(
            host=settings.CELERY_BROKER_URL.split('://')[1].split(':')[0],
            port=6379,
            socket_connect_timeout=1
        )
        r.ping()
        health_status['checks']['redis'] = {
            'status': 'healthy',
            'response_time': 'ok'
        }
    except Exception as e:
        health_status['checks']['redis'] = {
            'status': 'unhealthy',
            'error': str(e)
        }
        health_status['status'] = 'unhealthy'
    
    # System resources
    try:
        disk_usage = psutil.disk_usage('/')
        memory = psutil.virtual_memory()
        cpu_percent = psutil.cpu_percent(interval=0.1)
        
        health_status['system'] = {
            'disk_usage_percent': disk_usage.percent,
            'memory_usage_percent': memory.percent,
            'cpu_usage_percent': cpu_percent,
            'total_memory_gb': round(memory.total / (1024 ** 3), 2),
            'available_memory_gb': round(memory.available / (1024 ** 3), 2),
        }
        
        # Check if resources are within limits
        if disk_usage.percent > 90:
            health_status['checks']['disk'] = {
                'status': 'warning',
                'message': f'Disk usage is {disk_usage.percent}%'
            }
        else:
            health_status['checks']['disk'] = {
                'status': 'healthy',
                'usage_percent': disk_usage.percent
            }
            
    except Exception as e:
        health_status['checks']['system'] = {
            'status': 'unhealthy',
            'error': str(e)
        }
        health_status['status'] = 'unhealthy'
    
    return JsonResponse(health_status)

@login_required
def dashboard(request):
    """
    Main dashboard view
    """
    context = {
        'system_name': settings.OPTIMAX_CONFIG.get('SYSTEM_NAME', 'Optimax'),
        'user': request.user,
        'current_time': timezone.now(),
    }
    
    return render(request, 'dashboard.html', context)

@require_http_methods(["GET"])
def system_info(request):
    """
    System information endpoint
    """
    from django.db import connection
    
    info = {
        'system': {
            'name': settings.OPTIMAX_CONFIG.get('SYSTEM_NAME', 'Optimax'),
            'company': settings.OPTIMAX_CONFIG.get('COMPANY_NAME', 'Your Company'),
            'version': '1.0.0',
            'environment': settings.DJANGO_SETTINGS_MODULE.split('.')[-1],
            'debug': settings.DEBUG,
            'timezone': str(settings.TIME_ZONE),
        },
        'database': {
            'engine': settings.DATABASES['default']['ENGINE'],
            'name': settings.DATABASES['default']['NAME'],
            'host': settings.DATABASES['default'].get('HOST', 'localhost'),
        },
        'features': {
            'realtime_enabled': True,
            'recording_management': True,
            'ai_integration': True,
            'multi_tenant': False,
        },
        'limits': {
            'max_concurrent_calls': settings.OPTIMAX_CONFIG.get('MAX_CONCURRENT_CALLS', 100),
            'call_history_retention_days': settings.OPTIMAX_CONFIG.get('CALL_HISTORY_RETENTION_DAYS', 365),
            'recording_retention_days': settings.OPTIMAX_CONFIG.get('RECORDING_RETENTION_DAYS', 90),
        }
    }
    
    return JsonResponse(info)

def handler404(request, exception):
    """
    404 error handler
    """
    context = {
        'error_code': 404,
        'error_message': 'Page not found',
        'system_name': settings.OPTIMAX_CONFIG.get('SYSTEM_NAME', 'Optimax'),
    }
    return render(request, 'errors/404.html', context, status=404)

def handler500(request):
    """
    500 error handler
    """
    context = {
        'error_code': 500,
        'error_message': 'Internal server error',
        'system_name': settings.OPTIMAX_CONFIG.get('SYSTEM_NAME', 'Optimax'),
    }
    return render(request, 'errors/500.html', context, status=500)