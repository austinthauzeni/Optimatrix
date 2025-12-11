"""
Context processors for Optimax
"""
from django.conf import settings

def optimax_settings(request):
    """
    Add Optimax settings to template context
    """
    return {
        'OPTIMAX_CONFIG': settings.OPTIMAX_CONFIG,
        'SYSTEM_NAME': settings.OPTIMAX_CONFIG.get('SYSTEM_NAME', 'Optimax'),
        'COMPANY_NAME': settings.OPTIMAX_CONFIG.get('COMPANY_NAME', 'Your Company'),
    }