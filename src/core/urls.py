"""
URL configuration for Optimax core.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    # Admin
    path('admin/', admin.site.urls),
    
    # Core pages
    path('', views.home, name='home'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('health/', views.health_check, name='health_check'),
    path('system/info/', views.system_info, name='system_info'),
    
    # App includes
    path('agents/', include('agents.urls')),
    path('supervisors/', include('supervisors.urls')),
    path('administrators/', include('administrators.urls')),
    path('api/recordings/', include('recordings.urls')),
    path('api/realtime/', include('realtime.urls')),
    path('api/queue/', include('queue_processor.urls')),
    path('api/ami/', include('ami_client.urls')),
    
    # Redirects
    path('login/', RedirectView.as_view(pattern_name='admin:login'), name='login'),
    path('logout/', RedirectView.as_view(pattern_name='admin:logout'), name='logout'),
]

# Add debug toolbar in development
if settings.DEBUG:
    try:
        import debug_toolbar
        urlpatterns = [
            path('__debug__/', include(debug_toolbar.urls)),
        ] + urlpatterns
    except ImportError:
        pass

# Serve static and media files in development
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Custom error handlers
handler404 = 'core.views.handler404'
handler500 = 'core.views.handler500'