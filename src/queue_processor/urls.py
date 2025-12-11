"""
URL configuration for queue processor
"""
from django.urls import path
from . import views

app_name = 'queue_processor'

urlpatterns = [
    # Real-time statistics
    path('stats/realtime/', views.QueueRealtimeStatsView.as_view(), name='realtime_stats'),
    path('stats/realtime/<str:queue_name>/', views.QueueRealtimeStatsView.as_view(), name='queue_realtime_stats'),
    
    # Active calls
    path('calls/active/', views.ActiveCallsView.as_view(), name='active_calls'),
    path('calls/active/<str:queue_name>/', views.ActiveCallsView.as_view(), name='queue_active_calls'),
    
    # Call history
    path('calls/recent/', views.RecentCallsView.as_view(), name='recent_calls'),
    path('calls/<str:call_id>/', views.CallDetailView.as_view(), name='call_detail'),
    
    # Agent status
    path('agents/status/', views.AgentStatusView.as_view(), name='agent_status'),
    path('agents/<str:agent_id>/performance/', views.AgentPerformanceView.as_view(), name='agent_performance'),
    
    # Queue statistics
    path('queues/stats/daily/', views.QueueDailyStatsView.as_view(), name='queue_daily_stats'),
    path('queues/stats/daily/<str:queue_name>/', views.QueueDailyStatsView.as_view(), name='queue_daily_stats_detail'),
    
    # System overview
    path('system/overview/', views.SystemOverviewView.as_view(), name='system_overview'),
    path('system/trends/', views.PerformanceTrendsView.as_view(), name='performance_trends'),
    
    # Processor control
    path('processor/status/', views.ProcessorStatusView.as_view(), name='processor_status'),
    path('processor/control/start/', views.StartProcessorView.as_view(), name='start_processor'),
    path('processor/control/stop/', views.StopProcessorView.as_view(), name='stop_processor'),
]