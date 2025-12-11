"""
URL configuration for real-time API
"""
from django.urls import path
from . import api

app_name = 'realtime'

urlpatterns = [
    # Connection management
    path('connections/', api.ConnectionListView.as_view(), name='connection_list'),
    path('connections/<str:connection_id>/', api.ConnectionDetailView.as_view(), name='connection_detail'),
    
    # Statistics
    path('stats/connections/', api.ConnectionStatsView.as_view(), name='connection_stats'),
    path('stats/performance/', api.PerformanceStatsView.as_view(), name='performance_stats'),
    
    # Event management
    path('events/', api.EventListView.as_view(), name='event_list'),
    path('events/broadcast/', api.BroadcastEventView.as_view(), name='broadcast_event'),
    
    # Notification management
    path('notifications/', api.NotificationListView.as_view(), name='notification_list'),
    path('notifications/unread/count/', api.UnreadNotificationCountView.as_view(), name='unread_notification_count'),
    path('notifications/mark-all-read/', api.MarkAllNotificationsReadView.as_view(), name='mark_all_notifications_read'),
    path('notifications/<uuid:notification_id>/read/', api.MarkNotificationReadView.as_view(), name='mark_notification_read'),
    path('notifications/<uuid:notification_id>/dismiss/', api.DismissNotificationView.as_view(), name='dismiss_notification'),
    
    # Dashboard configuration
    path('dashboard/config/', api.DashboardConfigView.as_view(), name='dashboard_config'),
    
    # System status
    path('system/status/', api.SystemStatusView.as_view(), name='system_status'),
    path('system/health/', api.SystemHealthView.as_view(), name='system_health'),
]