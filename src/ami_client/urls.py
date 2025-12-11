"""
URL configuration for AMI client
"""
from django.urls import path
from . import views

app_name = 'ami_client'

urlpatterns = [
    # Connection management
    path('connections/', views.AMIConnectionListView.as_view(), name='connection_list'),
    path('connections/<str:connection_name>/', views.AMIConnectionDetailView.as_view(), name='connection_detail'),
    path('connections/<str:connection_name>/start/', views.StartConnectionView.as_view(), name='start_connection'),
    path('connections/<str:connection_name>/stop/', views.StopConnectionView.as_view(), name='stop_connection'),
    path('connections/<str:connection_name>/status/', views.ConnectionStatusView.as_view(), name='connection_status'),
    
    # Actions
    path('actions/', views.AMIActionListView.as_view(), name='action_list'),
    path('actions/execute/', views.ExecuteActionView.as_view(), name='execute_action'),
    path('actions/<str:action_id>/', views.AMIActionDetailView.as_view(), name='action_detail'),
    
    # Events
    path('events/recent/', views.RecentEventsView.as_view(), name='recent_events'),
    path('events/stats/', views.EventStatsView.as_view(), name='event_stats'),
    
    # Channels
    path('channels/active/', views.ActiveChannelsView.as_view(), name='active_channels'),
    path('channels/stats/', views.ChannelStatsView.as_view(), name='channel_stats'),
    
    # Peers
    path('peers/', views.PeerListView.as_view(), name='peer_list'),
    path('peers/stats/', views.PeerStatsView.as_view(), name='peer_stats'),
    
    # Statistics
    path('stats/realtime/', views.AMIRealtimeStatsView.as_view(), name='realtime_stats'),
    path('stats/system-health/', views.SystemHealthView.as_view(), name='system_health'),
    
    # Monitoring
    path('monitoring/cleanup/', views.DataCleanupView.as_view(), name='data_cleanup'),
]