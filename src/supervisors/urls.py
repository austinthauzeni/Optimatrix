"""
URL configuration for supervisor portal
"""
from django.urls import path
from . import views

app_name = 'supervisors'

api_urlpatterns = [
# Dashboard
path('api/dashboard/', views.SupervisorDashboardView.as_view(), name='api_dashboard'),

# Team management
path('api/teams/', views.TeamManagementView.as_view(), name='api_teams'),

# Agent monitoring
path('api/agents/monitoring/', views.AgentMonitoringView.as_view(), name='api_agent_monitoring'),

# Call monitoring
path('api/calls/monitoring/', views.CallMonitoringView.as_view(), name='api_call_monitoring'),

# Alert management
path('api/alerts/', views.AlertManagementView.as_view(), name='api_alerts'),

# Queue management
path('api/queues/', views.QueueManagementView.as_view(), name='api_queues'),

# Performance analytics
path('api/analytics/performance/', views.PerformanceAnalyticsView.as_view(), name='api_performance_analytics'),

# Report management
path('api/reports/', views.ReportManagementView.as_view(), name='api_reports'),
]

template_urlpatterns = [
path('dashboard/', views.supervisor_dashboard, name='dashboard'),
path('teams/', views.team_management, name='team_management'),
path('agents/', views.agent_monitoring, name='agent_monitoring'),
path('calls/', views.call_monitoring, name='call_monitoring'),
path('alerts/', views.alert_management, name='alert_management'),
path('analytics/', views.performance_analytics, name='performance_analytics'),
path('reports/', views.report_management, name='report_management'),
]

urlpatterns = api_urlpatterns + template_urlpatterns