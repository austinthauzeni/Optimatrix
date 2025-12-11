"""
URL configuration for agent portal
"""
from django.urls import path
from . import views

app_name = 'agents'

# API URLs
api_urlpatterns = [
    # Dashboard
    path('api/dashboard/', views.AgentDashboardView.as_view(), name='api_dashboard'),
    
    # Status management
    path('api/status/', views.AgentStatusView.as_view(), name='api_status'),
    
    # Queue management
    path('api/queues/', views.AgentQueuesView.as_view(), name='api_queues'),
    
    # Call management
    path('api/calls/', views.AgentCallsView.as_view(), name='api_calls'),
    
    # Break management
    path('api/breaks/', views.AgentBreakView.as_view(), name='api_breaks'),
    
    # Performance
    path('api/performance/', views.AgentPerformanceView.as_view(), name='api_performance'),
    
    # Goals
    path('api/goals/', views.AgentGoalsView.as_view(), name='api_goals'),
    
    # Notes
    path('api/notes/', views.AgentNotesView.as_view(), name='api_notes'),
    
    # Settings
    path('api/settings/', views.AgentSettingsView.as_view(), name='api_settings'),
]

# Template URLs
template_urlpatterns = [
    path('dashboard/', views.agent_dashboard, name='dashboard'),
    path('calls/', views.agent_calls, name='calls'),
    path('performance/', views.agent_performance, name='performance'),
    path('settings/', views.agent_settings, name='settings'),
    path('help/', views.agent_help, name='help'),
]

urlpatterns = api_urlpatterns + template_urlpatterns
